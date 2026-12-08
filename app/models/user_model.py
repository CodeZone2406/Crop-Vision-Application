from datetime import datetime, timezone
from pydantic import BaseModel, Field


class UserRecord(BaseModel):
    user_id: str
    username: str
    email: str | None = None
    display_name: str | None = None
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )