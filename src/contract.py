"""Shared JSON contract between the agents, the critic, the aggregator and the app (decision 16).

Every agent returns an AgentOutput: claims (short sentences) plus the sources they cite.
The critic returns one Verdict per claim. The aggregator returns a Decision.
Pydantic checks the shape: a claim without a source, or an action other than BUY, SELL or HOLD, is an error.
"""
from typing import Literal, Optional

from pydantic import BaseModel, Field

AgentName = Literal["market", "news", "report"]


class Source(BaseModel):
    source_id: str                 # "market:signal", "news:3", "report:<chunk_id>"
    agent: AgentName
    title: str                     # "Market model", a headline, "10-K FY2026 Item 7"
    text: str                      # what the critic reads to check a claim
    date: str                      # close date, publish time or filing date
    url: Optional[str] = None


class Claim(BaseModel):
    claim_id: str                  # "M1", "N2", "R1"
    agent: AgentName
    text: str
    source_ids: list[str] = Field(min_length=1)
    stance: Literal["positive", "negative", "neutral"] = "neutral"


class AgentOutput(BaseModel):
    agent: AgentName
    ticker: str
    as_of: str
    claims: list[Claim] = []
    sources: list[Source] = []
    data: dict = {}                # the agent's raw numbers (prob_up, sentiment summary, search route ...)
    seconds: float = 0.0
    error: Optional[str] = None


class Verdict(BaseModel):
    claim_id: str
    supported: bool
    reason: str


class CriticOutput(BaseModel):
    verdicts: list[Verdict] = []
    all_supported: bool = False
    error: Optional[str] = None


class Decision(BaseModel):
    ticker: str
    as_of: str
    action: Literal["BUY", "SELL", "HOLD"]
    reasons: list[str]             # why, in plain words ("HOLD: direction model unsure")
    checks: dict                   # the four decision 28 conditions and their values
    explanation: str = ""          # short text written by the LLM, citing claim ids like [M1]
    cited_claims: list[str] = []   # only claims the critic supported
    timings: dict = {}             # seconds per step (decision 17)
