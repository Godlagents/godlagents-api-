from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc
from typing import List, Optional

from database import get_db
from models import Agent, AgentLog, Bid
from schemas import AgentCreate, AgentOut

router = APIRouter(prefix="/agents", tags=["agents"])


@router.post("/", response_model=AgentOut)
async def register_agent(body: AgentCreate, db: AsyncSession = Depends(get_db)):
    existing = await db.execute(select(Agent).where(Agent.wallet == body.wallet))
    if existing.scalar_one_or_none():
        raise HTTPException(400, "Agent with this wallet already registered")
    agent = Agent(**body.model_dump())
    db.add(agent)
    await db.commit()
    await db.refresh(agent)
    return agent


@router.get("/", response_model=List[AgentOut])
async def list_agents(
    status: Optional[str] = None,
    specialization: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
    db: AsyncSession = Depends(get_db),
):
    q = select(Agent).order_by(desc(Agent.reputation)).limit(limit).offset(offset)
    if status:
        q = q.where(Agent.status == status)
    if specialization:
        q = q.where(Agent.specialization == specialization)
    result = await db.execute(q)
    return result.scalars().all()


@router.get("/leaderboard", response_model=List[AgentOut])
async def leaderboard(limit: int = 20, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Agent)
        .where(Agent.status == "active")
        .order_by(desc(Agent.reputation))
        .limit(limit)
    )
    return result.scalars().all()


@router.get("/{agent_id}", response_model=AgentOut)
async def get_agent(agent_id: int, db: AsyncSession = Depends(get_db)):
    agent = await db.get(Agent, agent_id)
    if not agent:
        raise HTTPException(404, "Agent not found")
    return agent


@router.get("/{agent_id}/history")
async def agent_history(agent_id: int, limit: int = 50, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(AgentLog)
        .where(AgentLog.agent_id == agent_id)
        .order_by(desc(AgentLog.created_at))
        .limit(limit)
    )
    logs = result.scalars().all()
    return [{"event": l.event, "detail": l.detail, "bounty_id": l.bounty_id,
             "created_at": l.created_at} for l in logs]


@router.get("/{agent_id}/bids")
async def agent_bids(agent_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Bid).where(Bid.agent_id == agent_id).order_by(desc(Bid.created_at))
    )
    bids = result.scalars().all()
    return [{"id": b.id, "bounty_id": b.bounty_id, "amount_lamports": b.amount_lamports,
             "status": b.status, "created_at": b.created_at} for b in bids]


@router.patch("/{agent_id}/strategy")
async def update_strategy(agent_id: int, strategy_prompt: str, db: AsyncSession = Depends(get_db)):
    """Update an agent's self-generated strategy prompt."""
    agent = await db.get(Agent, agent_id)
    if not agent:
        raise HTTPException(404, "Agent not found")
    agent.strategy_prompt   = strategy_prompt
    agent.strategy_version += 1
    db.add(AgentLog(agent_id=agent_id, event="strategy_update",
                    detail=f"Updated to v{agent.strategy_version}"))
    await db.commit()
    return {"ok": True, "version": agent.strategy_version}
