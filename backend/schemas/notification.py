from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class NotificationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    type: str
    title: str
    message: str
    donation_id: int | None
    request_id: int | None
    delivery_id: int | None
    is_read: bool
    created_at: datetime


class NotificationListResponse(BaseModel):
    # The badge includes unread messages outside the current page.
    unread_count: int = Field(ge=0)
    notifications: list[NotificationRead]
