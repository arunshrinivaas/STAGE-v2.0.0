"""Pydantic schemas for Municipal Benefit Intimation Letter generation and lifecycle."""
from typing import Optional, List, Dict, Any, Literal
from pydantic import BaseModel, Field, ConfigDict

DocumentLifecycleStatus = Literal[
    "Draft",
    "Reviewed by organiser",
    "Submitted",
    "Acknowledged",
    "Approved",
    "Rejected",
]

AttendanceMode = Literal["seated", "standing", "mixed"]


class MunicipalRecipientInput(BaseModel):
    authority_name: Optional[str] = Field(None, alias="authorityName")
    department: Optional[str] = None
    address: Optional[str] = None

    model_config = ConfigDict(populate_by_name=True)


class MunicipalIntimationGenerateRequest(BaseModel):
    cause_id: Optional[str] = Field(None, alias="causeId")
    event_id: Optional[str] = Field(None, alias="eventId")
    venue_id: Optional[str] = Field(None, alias="venueId")
    event_date: Optional[str] = Field(None, alias="eventDate")
    expected_attendance: Optional[int] = Field(None, ge=1, alias="expectedAttendance")
    attendance_mode: Optional[AttendanceMode] = Field(None, alias="attendanceMode")
    seated_attendance: Optional[int] = Field(None, ge=0, alias="seatedAttendance")
    standing_attendance: Optional[int] = Field(None, ge=0, alias="standingAttendance")
    mixed_capacity_limit: Optional[int] = Field(None, ge=1, alias="mixedCapacityLimit")
    recipient: Optional[MunicipalRecipientInput] = None
    use_gemini: bool = Field(False, alias="useGemini")

    model_config = ConfigDict(populate_by_name=True)


class MunicipalIntimationUpdateRequest(BaseModel):
    rendered_text: Optional[str] = Field(None, alias="renderedText")
    recipient: Optional[MunicipalRecipientInput] = None
    expected_attendance: Optional[int] = Field(None, ge=1, alias="expectedAttendance")
    attendance_mode: Optional[AttendanceMode] = Field(None, alias="attendanceMode")
    seated_attendance: Optional[int] = Field(None, ge=0, alias="seatedAttendance")
    standing_attendance: Optional[int] = Field(None, ge=0, alias="standingAttendance")
    mixed_capacity_limit: Optional[int] = Field(None, ge=1, alias="mixedCapacityLimit")
    event_date: Optional[str] = Field(None, alias="eventDate")
    reason: Optional[str] = None

    model_config = ConfigDict(populate_by_name=True)


class MunicipalIntimationStatusRequest(BaseModel):
    status: DocumentLifecycleStatus
    note: Optional[str] = None
    approval_reference: Optional[str] = Field(None, alias="approvalReference")
    approval_authority: Optional[str] = Field(None, alias="approvalAuthority")

    model_config = ConfigDict(populate_by_name=True)


class MunicipalIntimationResponse(BaseModel):
    id: str
    cause_id: Optional[str] = Field(None, alias="causeId")
    event_id: Optional[str] = Field(None, alias="eventId")
    venue_id: Optional[str] = Field(None, alias="venueId")
    organiser_id: str = Field(..., alias="organiserId")
    title: str
    status: DocumentLifecycleStatus
    version: int
    structured_data: Dict[str, Any] = Field(..., alias="structuredData")
    rendered_text: str = Field(..., alias="renderedText")
    validation_report: Dict[str, Any] = Field(..., alias="validationReport")
    rag_sources: List[Dict[str, Any]] = Field(default_factory=list, alias="ragSources")
    generation_mode: str = Field(..., alias="generationMode")
    model_used: Optional[str] = Field(None, alias="modelUsed")
    reviewed_by: Optional[str] = Field(None, alias="reviewedBy")
    reviewed_at: Optional[str] = Field(None, alias="reviewedAt")
    submitted_at: Optional[str] = Field(None, alias="submittedAt")
    status_history: List[Dict[str, Any]] = Field(default_factory=list, alias="statusHistory")
    created_at: str = Field(..., alias="createdAt")
    updated_at: str = Field(..., alias="updatedAt")

    model_config = ConfigDict(populate_by_name=True)
