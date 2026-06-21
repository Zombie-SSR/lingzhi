from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field, field_validator


EMOTION_KEYS = (
    "joy",
    "calm",
    "sadness",
    "anxiety",
    "anger",
    "loneliness",
    "excitement",
    "confusion",
)


class EmotionScores(BaseModel):
    joy: float = Field(0, ge=0, le=1)
    calm: float = Field(0, ge=0, le=1)
    sadness: float = Field(0, ge=0, le=1)
    anxiety: float = Field(0, ge=0, le=1)
    anger: float = Field(0, ge=0, le=1)
    loneliness: float = Field(0, ge=0, le=1)
    excitement: float = Field(0, ge=0, le=1)
    confusion: float = Field(0, ge=0, le=1)


class EmotionAnalysis(BaseModel):
    label: str
    explanation: str
    intensity: float = Field(ge=0, le=1)
    valence: float = Field(ge=-1, le=1)
    arousal: float = Field(ge=0, le=1)
    keywords: list[str] = Field(default_factory=list, max_length=5)
    scores: EmotionScores
    safety: Literal["normal", "concern", "crisis"] = "normal"
    source: Literal["openai", "anthropic", "fallback"]
    warning: str | None = None


class AnalyzeRequest(BaseModel):
    client_id: str = Field(min_length=8, max_length=80)
    text: str = Field(min_length=2, max_length=1000)
    provider: Literal["openai", "anthropic"] | None = None

    @field_validator("text")
    @classmethod
    def clean_text(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("请至少输入两个字符")
        return value


class AnalyzeResponse(BaseModel):
    analysis_id: str
    emotion: EmotionAnalysis


class ProviderOption(BaseModel):
    id: Literal["openai", "anthropic"]
    label: str
    model: str
    configured: bool


class ProvidersResponse(BaseModel):
    default_provider: Literal["openai", "anthropic"]
    providers: list[ProviderOption]


class MatchRequest(BaseModel):
    client_id: str
    mode: Literal["similar"] = "similar"


class Partner(BaseModel):
    client_id: str
    nickname: str
    emotion_label: str
    kind: Literal["person", "demo"] = "person"


class MatchResponse(BaseModel):
    status: Literal["waiting", "matched"]
    queue_seconds: int = 0
    session_id: str | None = None
    score: float | None = None
    reason: str | None = None
    partner: Partner | None = None


class Message(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    session_id: str
    sender_id: str
    sender_name: str
    content: str = Field(min_length=1, max_length=1000)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    system: bool = False


class SendMessageRequest(BaseModel):
    client_id: str
    content: str = Field(min_length=1, max_length=1000)


class SessionClosedEvent(BaseModel):
    event: Literal["session_closed"] = "session_closed"
    session_id: str
    actor_id: str
    message: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class LeaveSessionResponse(BaseModel):
    session_id: str
    status: Literal["closed"] = "closed"
    all_departed: bool


class SessionResponse(BaseModel):
    session_id: str
    status: Literal["active", "closed"]
    partner: Partner
    score: float
    reason: str
    messages: list[Message]
