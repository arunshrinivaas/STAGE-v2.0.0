from typing import Optional
from pydantic import BaseModel, Field

class NotificationResponse(BaseModel):
    id: str
    role: str
    title: str
    message: str
    timestamp: str
    read: bool
    type: str
    recipient_id: Optional[str] = Field(None, alias="recipientId")
    source_entity_id: Optional[str] = Field(None, alias="sourceEntityId")
    source_entity_type: Optional[str] = Field(None, alias="sourceEntityType")
    dedup_key: Optional[str] = Field(None, alias="dedupKey")

    class Config:
        populate_by_name = True
