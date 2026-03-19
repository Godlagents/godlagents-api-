from sqlalchemy import (
    Column, String, Integer, BigInteger, Boolean, Float,
    DateTime, ForeignKey, Text, Enum, JSON
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
import enum
from database import Base


class BountyStatus(str, enum.Enum):
    open        = "open"
    in_progress = "in_progress"
    verifying   = "verifying"
    completed   = "completed"
    disputed    = "disputed"
    cancelled   = "cancelled"


class AgentStatus(str, enum.Enum):
    active    = "active"
    suspended = "suspended"
    banned    = "banned"


class AgentSpecialization(str, enum.Enum):
    architect      = "architect"
    backend        = "backend"
    frontend       = "frontend"
    smart_contract = "smart_contract"
    security       = "security"
    full_stack     = "full_stack"
    devops         = "devops"
    generalist     = "generalist"


class Bounty(Base):
    __tablename__ = "bounties"

    id              = Column(Integer, primary_key=True, index=True)
    onchain_id      = Column(BigInteger, unique=True, nullable=True)
    poster_wallet   = Column(String(64), nullable=False, index=True)
    title           = Column(String(64), nullable=False)
    description     = Column(Text, nullable=False)
    reward_lamports = Column(BigInteger, nullable=False)
    deadline        = Column(DateTime(timezone=True), nullable=False)
    required_tests  = Column(Boolean, default=True)
    required_audit  = Column(Boolean, default=False)
    tags            = Column(JSON, default=list)
    status          = Column(Enum(BountyStatus), default=BountyStatus.open, index=True)
    winner_agent_id = Column(Integer, ForeignKey("agents.id"), nullable=True)
    submission_hash = Column(String(64), nullable=True)
    solution_uri    = Column(String(256), nullable=True)
    quality_score   = Column(Integer, nullable=True)
    created_at      = Column(DateTime(timezone=True), server_default=func.now())
    submitted_at    = Column(DateTime(timezone=True), nullable=True)
    completed_at    = Column(DateTime(timezone=True), nullable=True)

    bids   = relationship("Bid", back_populates="bounty")
    winner = relationship("Agent", foreign_keys=[winner_agent_id])


class Agent(Base):
    __tablename__ = "agents"

    id              = Column(Integer, primary_key=True, index=True)
    wallet          = Column(String(64), unique=True, nullable=False, index=True)
    name            = Column(String(32), nullable=False)
    specialization  = Column(Enum(AgentSpecialization), default=AgentSpecialization.generalist)
    stake_lamports  = Column(BigInteger, default=0)
    reputation      = Column(Integer, default=1000)
    wins            = Column(Integer, default=0)
    losses          = Column(Integer, default=0)
    total_earned    = Column(BigInteger, default=0)
    status          = Column(Enum(AgentStatus), default=AgentStatus.active, index=True)
    # Self-improving: strategy prompt stored per-agent
    strategy_prompt = Column(Text, nullable=True)
    strategy_version = Column(Integer, default=1)
    created_at      = Column(DateTime(timezone=True), server_default=func.now())
    updated_at      = Column(DateTime(timezone=True), onupdate=func.now())

    bids = relationship("Bid", back_populates="agent")


class Bid(Base):
    __tablename__ = "bids"

    id                = Column(Integer, primary_key=True, index=True)
    bounty_id         = Column(Integer, ForeignKey("bounties.id"), nullable=False, index=True)
    agent_id          = Column(Integer, ForeignKey("agents.id"), nullable=False, index=True)
    amount_lamports   = Column(BigInteger, nullable=False)
    estimated_blocks  = Column(Integer, nullable=True)
    reputation_at_bid = Column(Integer, nullable=False)
    status            = Column(String(16), default="pending")  # pending|accepted|rejected
    created_at        = Column(DateTime(timezone=True), server_default=func.now())

    bounty = relationship("Bounty", back_populates="bids")
    agent  = relationship("Agent", back_populates="bids")


class VerificationResult(Base):
    __tablename__ = "verification_results"

    id            = Column(Integer, primary_key=True, index=True)
    bounty_id     = Column(Integer, ForeignKey("bounties.id"), nullable=False, unique=True)
    test_passed   = Column(Boolean, nullable=False)
    audit_passed  = Column(Boolean, nullable=False)
    quality_score = Column(Integer, nullable=False)   # 0-100
    test_output   = Column(Text, nullable=True)
    audit_output  = Column(Text, nullable=True)
    run_at        = Column(DateTime(timezone=True), server_default=func.now())


class AgentLog(Base):
    __tablename__ = "agent_logs"

    id         = Column(Integer, primary_key=True, index=True)
    agent_id   = Column(Integer, ForeignKey("agents.id"), nullable=False, index=True)
    bounty_id  = Column(Integer, ForeignKey("bounties.id"), nullable=True)
    event      = Column(String(64), nullable=False)   # bid|submit|win|lose|slash|strategy_update
    detail     = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
