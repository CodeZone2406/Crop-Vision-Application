from datetime import datetime, timezone
from pydantic import BaseModel, Field


class ImageRecord(BaseModel):
    image_id: str
    user_id: str
    batch_id: str | None
    filename: str
    stored_filename: str
    content_type: str
    file_path: str
    file_size_bytes: int
    width: int
    height: int
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )