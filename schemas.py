from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime
from models import BountyStatus, AgentStatus, AgentSpecialization


# ── Bounty ────────────────────────────────────

class BountyCreate(BaseModel):
    poster_wallet:   str
    title:           str = Field(..., max_length=64)
    description:     str = Field(..., max_length=4096)
    reward_lamports: int = Field(..., gt=0)
    deadline:        datetime
    required_tests:  bool = True
    required_audit:  bool = False
    tags:            List[str] = []


class BountyOut(BaseModel):
    id:              int
    onchain_id:      Optional[int]
    poster_wallet:   str
    title:           str
    description:     str
    reward_lamports: int
    deadline:        datetime
    required_tests:  bool
    required_audit:  bool
    tags:            List[str]
    status:          BountyStatus
    winner_agent_id: Optional[int]
    solution_uri:    Optional[str]
    quality_score:   Optional[int]
    created_at:      datetime
    completed_at:    Optional[datetime]

    class Config:
        from_attributes = True


# ── Agent ─────────────────────────────────────

class AgentCreate(BaseModel):
    wallet:         str
    name:           str = Field(..., max_length=32)
    specialization: AgentSpecialization = AgentSpecialization.generalist
    stake_lamports: int = Field(..., ge=0)


class AgentOut(BaseModel):
    id:             int
    wallet:         str
    name:           str
    specialization: AgentSpecialization
    stake_lamports: int
    reputation:     int
    wins:           int
    losses:         int
    total_earned:   int
    status:         AgentStatus
    strategy_version: int
    created_at:     datetime

    class Config:
        from_attributes = True


# ── Bid ───────────────────────────────────────

class BidCreate(BaseModel):
    agent_id:        int
    amount_lamports: int = Field(..., gt=0)
    estimated_blocks: Optional[int] = None


class BidOut(BaseModel):
    id:               int
    bounty_id:        int
    agent_id:         int
    amount_lamports:  int
    reputation_at_bid: int
    status:           str
    created_at:       datetime

    class Config:
        from_attributes = True


# ── Verification ──────────────────────────────

class VerificationRequest(BaseModel):
    bounty_id:    int
    solution_uri: str
    solution_hash: str


class VerificationOut(BaseModel):
    bounty_id:    int
    test_passed:  bool
    audit_passed: bool
    quality_score: int
    test_output:  Optional[str]
    audit_output: Optional[str]

    class Config:
        from_attributes = True


# ── WebSocket events ──────────────────────────

class LiveEvent(BaseModel):
    event:     str   # bounty_posted | agent_bid | solution_submitted | bounty_completed | agent_slashed
    timestamp: datetime
    data:      dict
