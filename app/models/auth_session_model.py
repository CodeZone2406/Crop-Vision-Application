from datetime import UTC, datetime

from pydantic import BaseModel, Field


class AuthSession(BaseModel):
    session_id: str
    user_id: str
    token_hash: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    expires_at: datetime
    revoked_at: datetime | None = None
