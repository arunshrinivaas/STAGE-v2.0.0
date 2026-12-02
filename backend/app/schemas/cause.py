from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field

class CauseOrganizer(BaseModel):
    name: str
    type: str
    verified: bool = True

class CauseCreate(BaseModel):
    title: str = Field(..., min_length=2)
    tagline: str
    description: str
    targetAmount: float = Field(..., alias="targetAmount")
    currency: Optional[str] = "₹"
    focusArea: str = Field(..., alias="focusArea")
    organizer: Optional[CauseOrganizer] = None
    imageUrl: Optional[str] = Field(
        "https://images.unsplash.com/photo-1509062522246-3755977927d7?w=900&auto=format&fit=crop&q=85",
        alias="imageUrl"
    )

    class Config:
        populate_by_name = True

class CauseUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=2)
    tagline: Optional[str] = None
    description: Optional[str] = None
    targetAmount: Optional[float] = Field(None, alias="targetAmount")
    focusArea: Optional[str] = Field(None, alias="focusArea")
    imageUrl: Optional[str] = Field(None, alias="imageUrl")
    organizer: Optional[CauseOrganizer] = None
    reason: Optional[str] = None

    class Config:
        populate_by_name = True

class CauseActionRequest(BaseModel):
    reason: Optional[str] = None

class CauseResponse(BaseModel):
    id: str
    title: str
    tagline: str
    description: str
    targetAmount: float
    currentAmount: float
    currency: str = "₹"
    linkedPerformancesCount: int
    organizer: CauseOrganizer
    focusArea: str
    imageUrl: str
    isDemonstration: bool = True
    organizer_id: Optional[str] = Field(None, alias="organizerId")
    status: Optional[str] = "active"
    updatedAt: Optional[str] = Field(None, alias="updatedAt")
    pausedAt: Optional[str] = Field(None, alias="pausedAt")
    withdrawnAt: Optional[str] = Field(None, alias="withdrawnAt")
    statusReason: Optional[str] = Field(None, alias="statusReason")

    class Config:
        populate_by_name = True

class CauseChangeHistoryResponse(BaseModel):
    id: str
    causeId: str
    actorId: str
    actorName: Optional[str] = None
    actorRole: str
    changeType: str
    changedFields: List[str]
    previousValues: Dict[str, Any]
    newValues: Dict[str, Any]
    reason: Optional[str] = None
    createdAt: str

    class Config:
        populate_by_name = True
