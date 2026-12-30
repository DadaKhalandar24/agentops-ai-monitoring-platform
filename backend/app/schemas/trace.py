from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field

class TraceCreate(BaseModel):
    id: str | None = Field(default=None, min_length=1, max_length=64)
    trace_id: str = Field(min_length=1, max_length=64)
    agent_name: str = Field(min_length=1, max_length=120)
    status: str = Field(default="completed", pattern="^(completed|failed|running)$")
    input_data: dict = Field(default_factory=dict)
    output_data: dict = Field(default_factory=dict)
    metadata: dict = Field(default_factory=dict)
    duration_ms: float = Field(default=0, ge=0, le=86_400_000)
    tokens_in: int = Field(default=0, ge=0, le=100_000_000)
    tokens_out: int = Field(default=0, ge=0, le=100_000_000)
    cost_usd: float = Field(default=0, ge=0, le=1_000_000)
    error: str | None = Field(default=None, max_length=10_000)

class TraceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    trace_id: str
    agent_name: str
    status: str
    input_data: dict
    output_data: dict
    metadata: dict = Field(default_factory=dict)
    duration_ms: float
    tokens_in: int
    tokens_out: int
    cost_usd: float
    error: str | None
    created_at: datetime

class EvaluationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    trace_id: str
    evaluator: str
    score: float
    passed: bool
    explanation: str
    created_at: datetime
