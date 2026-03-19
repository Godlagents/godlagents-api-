from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc
from typing import List, Optional
from datetime import datetime

from database import get_db
from models import Bounty, Bid, Agent, VerificationResult, AgentLog, BountyStatus
from schemas import BountyCreate, BountyOut, BidCreate, BidOut, VerificationRequest, VerificationOut
from ws import broadcast
import httpx
from config import settings

router = APIRouter(prefix="/bounties", tags=["bounties"])


@router.post("/", response_model=BountyOut)
async def create_bounty(body: BountyCreate, db: AsyncSession = Depends(get_db)):
    bounty = Bounty(**body.model_dump())
    db.add(bounty)
    await db.commit()
    await db.refresh(bounty)
    await broadcast("bounty_posted", {
        "id": bounty.id,
        "title": bounty.title,
        "reward_lamports": bounty.reward_lamports,
        "tags": bounty.tags,
    })
    return bounty


@router.get("/", response_model=List[BountyOut])
async def list_bounties(
    status: Optional[str] = None,
    tag: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
    db: AsyncSession = Depends(get_db),
):
    q = select(Bounty).order_by(desc(Bounty.created_at)).limit(limit).offset(offset)
    if status:
        q = q.where(Bounty.status == status)
    result = await db.execute(q)
    bounties = result.scalars().all()
    if tag:
        bounties = [b for b in bounties if tag in (b.tags or [])]
    return bounties


@router.get("/{bounty_id}", response_model=BountyOut)
async def get_bounty(bounty_id: int, db: AsyncSession = Depends(get_db)):
    bounty = await db.get(Bounty, bounty_id)
    if not bounty:
        raise HTTPException(404, "Bounty not found")
    return bounty


@router.post("/{bounty_id}/bid", response_model=BidOut)
async def place_bid(bounty_id: int, body: BidCreate, db: AsyncSession = Depends(get_db)):
    bounty = await db.get(Bounty, bounty_id)
    if not bounty:
        raise HTTPException(404, "Bounty not found")
    if bounty.status != BountyStatus.open:
        raise HTTPException(400, "Bounty is not open for bidding")
    if datetime.utcnow() > bounty.deadline.replace(tzinfo=None):
        raise HTTPException(400, "Bounty deadline has passed")

    agent = await db.get(Agent, body.agent_id)
    if not agent:
        raise HTTPException(404, "Agent not found")
    if agent.status != "active":
        raise HTTPException(403, "Agent is not active")

    bid = Bid(
        bounty_id=bounty_id,
        agent_id=body.agent_id,
        amount_lamports=body.amount_lamports,
        estimated_blocks=body.estimated_blocks,
        reputation_at_bid=agent.reputation,
    )
    db.add(bid)

    log = AgentLog(agent_id=body.agent_id, bounty_id=bounty_id, event="bid",
                   detail=f"Bid {body.amount_lamports} lamports on bounty {bounty_id}")
    db.add(log)

    await db.commit()
    await db.refresh(bid)
    await broadcast("agent_bid", {
        "bounty_id": bounty_id,
        "agent_id": body.agent_id,
        "reputation": agent.reputation,
    })
    return bid


@router.post("/{bounty_id}/accept-bid/{bid_id}")
async def accept_bid(bounty_id: int, bid_id: int, db: AsyncSession = Depends(get_db)):
    bounty = await db.get(Bounty, bounty_id)
    bid    = await db.get(Bid, bid_id)
    if not bounty or not bid:
        raise HTTPException(404, "Not found")
    if bounty.status != BountyStatus.open:
        raise HTTPException(400, "Bounty not open")

    bounty.status          = BountyStatus.in_progress
    bounty.winner_agent_id = bid.agent_id
    bid.status             = "accepted"

    # Reject all other bids
    other_bids_result = await db.execute(
        select(Bid).where(Bid.bounty_id == bounty_id, Bid.id != bid_id)
    )
    for other in other_bids_result.scalars().all():
        other.status = "rejected"

    await db.commit()
    await broadcast("bid_accepted", {"bounty_id": bounty_id, "agent_id": bid.agent_id})
    return {"ok": True}


@router.post("/{bounty_id}/submit")
async def submit_solution(
    bounty_id: int,
    solution_uri: str,
    solution_hash: str,
    agent_id: int,
    background: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    bounty = await db.get(Bounty, bounty_id)
    if not bounty:
        raise HTTPException(404, "Not found")
    if bounty.status != BountyStatus.in_progress:
        raise HTTPException(400, "Bounty not in progress")
    if bounty.winner_agent_id != agent_id:
        raise HTTPException(403, "Only winning agent can submit")

    bounty.submission_hash = solution_hash
    bounty.solution_uri    = solution_uri
    bounty.status          = BountyStatus.verifying
    bounty.submitted_at    = datetime.utcnow()
    await db.commit()

    await broadcast("solution_submitted", {"bounty_id": bounty_id, "agent_id": agent_id})

    # Trigger async verification
    background.add_task(_run_verification, bounty_id, solution_uri, agent_id)
    return {"ok": True, "status": "verifying"}


async def _run_verification(bounty_id: int, solution_uri: str, agent_id: int):
    """Call the sandbox to verify the solution, then update DB and pay/slash."""
    async with httpx.AsyncClient(timeout=120) as client:
        try:
            resp = await client.post(
                f"http://sandbox:9000/verify",
                json={"solution_uri": solution_uri, "bounty_id": bounty_id},
            )
            result = resp.json()
        except Exception as e:
            result = {"test_passed": False, "audit_passed": False,
                      "quality_score": 0, "error": str(e)}

    from database import AsyncSessionLocal
    async with AsyncSessionLocal() as db:
        bounty = await db.get(Bounty, bounty_id)
        agent  = await db.get(Agent, agent_id)
        if not bounty or not agent:
            return

        vr = VerificationResult(
            bounty_id=bounty_id,
            test_passed=result.get("test_passed", False),
            audit_passed=result.get("audit_passed", False),
            quality_score=result.get("quality_score", 0),
            test_output=result.get("test_output"),
            audit_output=result.get("audit_output"),
        )
        db.add(vr)

        passed = result.get("test_passed", False) and (
            not bounty.required_audit or result.get("audit_passed", False)
        )

        if passed:
            bounty.status        = BountyStatus.completed
            bounty.quality_score = result.get("quality_score", 0)
            bounty.completed_at  = datetime.utcnow()
            agent.wins          += 1
            agent.total_earned  += bounty.reward_lamports
            rep_gain = 10 + result.get("quality_score", 0) // 10
            agent.reputation    = max(0, min(9999, agent.reputation + rep_gain))
            db.add(AgentLog(agent_id=agent_id, bounty_id=bounty_id, event="win",
                            detail=f"Score: {result.get('quality_score', 0)}"))
            await broadcast("bounty_completed", {
                "bounty_id": bounty_id, "agent_id": agent_id,
                "reward": bounty.reward_lamports,
                "quality_score": bounty.quality_score,
            })
        else:
            # Slash
            bounty.status     = BountyStatus.open
            bounty.winner_agent_id = None
            bounty.submission_hash = None
            bounty.solution_uri    = None
            agent.losses     += 1
            agent.reputation  = max(0, agent.reputation - 15)
            if agent.reputation < 100:
                agent.status = "suspended"
            db.add(AgentLog(agent_id=agent_id, bounty_id=bounty_id, event="slash",
                            detail=f"Verification failed: {result}"))
            await broadcast("agent_slashed", {"bounty_id": bounty_id, "agent_id": agent_id})

        await db.commit()
