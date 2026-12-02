from typing import Optional, Literal, Tuple, Any, List, Dict
from pydantic import BaseModel, Field, ConfigDict, model_serializer

# Canonical Product Matrix:
# Model 1 (Commercial) -> paid_pass
# Model 2 (Open Talent) -> free_rsvp, open_walkin
# Model 3 (Cause-Driven) -> free_rsvp, open_walkin, paid_pass
CANONICAL_EVENT_MATRIX = {
    "model_1_commercial": {"paid_pass"},
    "model_2_open_talent": {"free_rsvp", "open_walkin"},
    "model_3_cause_driven": {"free_rsvp", "open_walkin", "paid_pass"},
}

VALID_EVENT_MODELS = tuple(CANONICAL_EVENT_MATRIX.keys())
VALID_TICKETING_TYPES = ("paid_pass", "free_rsvp", "open_walkin")

def validate_event_discriminators(
    event_model: Optional[str],
    ticketing_type: Optional[str],
) -> Tuple[bool, Optional[str]]:
    """
    Validates (event_model, ticketing_type) against the approved canonical matrix:
      - model_1_commercial -> paid_pass
      - model_2_open_talent -> free_rsvp, open_walkin
      - model_3_cause_driven -> free_rsvp, open_walkin, paid_pass

    Returns:
      (is_valid: bool, error_message: Optional[str])
    """
    if not event_model or not ticketing_type:
        return False, "event_model and ticketing_type must both be explicitly specified (non-null)."
    if event_model not in CANONICAL_EVENT_MATRIX:
        return False, f"Invalid event_model '{event_model}'. Must be one of: {sorted(list(CANONICAL_EVENT_MATRIX.keys()))}."
    allowed_ticketing = CANONICAL_EVENT_MATRIX[event_model]
    if ticketing_type not in allowed_ticketing:
        return False, (
            f"Invalid combination: event_model '{event_model}' does not permit ticketing_type '{ticketing_type}'. "
            f"Permitted ticketing types for {event_model}: {sorted(list(allowed_ticketing))}."
        )
    return True, None

def assert_valid_event_discriminators(
    event_model: Optional[str],
    ticketing_type: Optional[str],
) -> None:
    """
    Raises ValueError if (event_model, ticketing_type) violates the canonical matrix.
    """
    is_valid, error = validate_event_discriminators(event_model, ticketing_type)
    if not is_valid:
        raise ValueError(error)

class EventPerformer(BaseModel):
    name: str
    handle: str
    avatarUrl: str
    bio: str

class EventLocation(BaseModel):
    venueName: str
    neighborhood: str
    city: str
    isIndoor: bool

class EventSeats(BaseModel):
    total: int
    available: int
    priceLabel: str
    status: str

class EventLinkedCause(BaseModel):
    id: str
    name: str
    percentageContribution: float

class EventResponse(BaseModel):
    id: str
    title: str
    performer: EventPerformer
    artForm: str
    subGenre: str
    date: str
    time: str
    dateTimeISO: str
    location: EventLocation
    seats: EventSeats
    imageUrl: str
    description: str
    linkedCause: Optional[EventLinkedCause] = None
    isDemonstration: bool = True
    featured: Optional[bool] = False
    event_model: Optional[str] = Field(None, alias="eventModel")
    ticketing_type: Optional[str] = Field(None, alias="ticketingType")
    allocation_summary: Optional[str] = Field(None, alias="allocationSummary")
    verification_tier: Optional[str] = Field(None, alias="verificationTier")
    allocation_complete: Optional[bool] = Field(None, alias="allocationComplete")
    cause_percentage: Optional[float] = Field(None, alias="causePercentage")
    performer_percentage: Optional[float] = Field(None, alias="performerPercentage")
    venue_percentage: Optional[float] = Field(None, alias="venuePercentage")
    revenue_base: Optional[str] = Field("net_distributable_revenue", alias="revenueBase")
    allocation_source: Optional[str] = Field(None, alias="allocationSource")
    is_legacy_allocation: Optional[bool] = Field(None, alias="isLegacyAllocation")
    attendance_mode: Optional[Literal["seated", "standing", "mixed"]] = Field(None, alias="attendanceMode")
    seated_attendance: Optional[int] = Field(None, alias="seatedAttendance")
    standing_attendance: Optional[int] = Field(None, alias="standingAttendance")
    mixed_capacity_limit: Optional[int] = Field(None, alias="mixedCapacityLimit")
    organiser_id: Optional[str] = Field(None, alias="organiserId")
    status: Optional[str] = Field("scheduled", alias="status")

    model_config = ConfigDict(populate_by_name=True)


class EventUpdate(BaseModel):
    title: Optional[str] = None
    art_form: Optional[str] = Field(None, alias="artForm")
    sub_genre: Optional[str] = Field(None, alias="subGenre")
    date: Optional[str] = None
    time: Optional[str] = None
    venue_id: Optional[str] = Field(None, alias="venueId")
    venue_name: Optional[str] = Field(None, alias="venueName")
    city: Optional[str] = None
    total_seats: Optional[int] = Field(None, alias="totalSeats")
    price_label: Optional[str] = Field(None, alias="priceLabel")
    description: Optional[str] = None
    image_url: Optional[str] = Field(None, alias="imageUrl")
    event_model: Optional[str] = Field(None, alias="eventModel")
    ticketing_type: Optional[str] = Field(None, alias="ticketingType")
    cause_percentage: Optional[float] = Field(None, alias="causePercentage")
    performer_percentage: Optional[float] = Field(None, alias="performerPercentage")
    venue_percentage: Optional[float] = Field(None, alias="venuePercentage")
    reason: Optional[str] = None

    model_config = ConfigDict(populate_by_name=True)


class EventChangeHistoryResponse(BaseModel):
    id: str
    event_id: str = Field(..., alias="eventId")
    actor_id: str = Field(..., alias="actorId")
    actor_name: Optional[str] = Field(None, alias="actorName")
    actor_role: str = Field(..., alias="actorRole")
    change_type: str = Field(..., alias="changeType")
    changed_fields: list[str] = Field(default_factory=list, alias="changedFields")
    previous_values: dict[str, Any] = Field(default_factory=dict, alias="previousValues")
    new_values: dict[str, Any] = Field(default_factory=dict, alias="newValues")
    reason: Optional[str] = None
    created_at: str = Field(..., alias="createdAt")

    model_config = ConfigDict(populate_by_name=True)


class EventCancelRequest(BaseModel):
    reason: Optional[str] = Field(None, max_length=500, description="Formal event cancellation reason")

    model_config = ConfigDict(populate_by_name=True)



    @property
    def eventModel(self) -> Optional[str]:
        return self.event_model

    @property
    def ticketingType(self) -> Optional[str]:
        return self.ticketing_type

    @property
    def allocationSummary(self) -> Optional[str]:
        return self.allocation_summary

    @property
    def verificationTier(self) -> Optional[str]:
        return self.verification_tier

    @property
    def allocationComplete(self) -> Optional[bool]:
        return self.allocation_complete

    @property
    def causePercentage(self) -> Optional[float]:
        return self.cause_percentage

    @property
    def performerPercentage(self) -> Optional[float]:
        return self.performer_percentage

    @property
    def venuePercentage(self) -> Optional[float]:
        return self.venue_percentage

    @property
    def revenueBase(self) -> Optional[str]:
        return self.revenue_base


class EventCreate(BaseModel):
    title: str
    art_form: str = Field(..., alias="artForm")
    sub_genre: Optional[str] = Field("", alias="subGenre")
    date: str
    time: str
    venue_id: Optional[str] = Field(None, alias="venueId")
    venue_name: Optional[str] = Field(None, alias="venueName")
    city: str = "Kolkata"
    total_seats: int = Field(100, alias="totalSeats")
    price_label: Optional[str] = Field(None, alias="priceLabel")
    description: Optional[str] = Field("", alias="description")
    image_url: Optional[str] = Field(None, alias="imageUrl")
    event_model: str = Field("model_1_commercial", alias="eventModel")
    ticketing_type: str = Field("paid_pass", alias="ticketingType")

    # Model 1 fields:
    performer_id: Optional[str] = Field(None, alias="performerId")
    performer_name: Optional[str] = Field(None, alias="performerName")
    performer_handle: Optional[str] = Field(None, alias="performerHandle")
    ticket_price: Optional[float] = Field(None, alias="ticketPrice")
    cause_id: Optional[str] = Field(None, alias="causeId")
    cause_name: Optional[str] = Field(None, alias="causeName")
    cause_percentage: Optional[float] = Field(70.0, alias="causePercentage")
    performer_percentage: Optional[float] = Field(15.0, alias="performerPercentage")
    venue_percentage: Optional[float] = Field(15.0, alias="venuePercentage")

    # Model 3 fields:
    beneficiary_name: Optional[str] = Field(None, alias="beneficiaryName")
    verification_tier: Optional[str] = Field("verified_ngo_led", alias="verificationTier")

    # Explicit attendance configuration (optional; never inferred from isIndoor):
    attendance_mode: Optional[Literal["seated", "standing", "mixed"]] = Field(None, alias="attendanceMode")
    seated_attendance: Optional[int] = Field(None, ge=0, alias="seatedAttendance")
    standing_attendance: Optional[int] = Field(None, ge=0, alias="standingAttendance")
    mixed_capacity_limit: Optional[int] = Field(None, ge=1, alias="mixedCapacityLimit")

    model_config = ConfigDict(populate_by_name=True)


class EventUpdate(BaseModel):
    title: Optional[str] = None
    art_form: Optional[str] = Field(None, alias="artForm")
    sub_genre: Optional[str] = Field(None, alias="subGenre")
    date: Optional[str] = None
    time: Optional[str] = None
    venue_id: Optional[str] = Field(None, alias="venueId")
    venue_name: Optional[str] = Field(None, alias="venueName")
    city: Optional[str] = None
    total_seats: Optional[int] = Field(None, alias="totalSeats")
    price_label: Optional[str] = Field(None, alias="priceLabel")
    description: Optional[str] = None
    image_url: Optional[str] = Field(None, alias="imageUrl")
    event_model: Optional[str] = Field(None, alias="eventModel")
    ticketing_type: Optional[str] = Field(None, alias="ticketingType")
    cause_percentage: Optional[float] = Field(None, alias="causePercentage")
    performer_percentage: Optional[float] = Field(None, alias="performerPercentage")
    venue_percentage: Optional[float] = Field(None, alias="venuePercentage")
    attendance_mode: Optional[Literal["seated", "standing", "mixed"]] = Field(None, alias="attendanceMode")
    seated_attendance: Optional[int] = Field(None, ge=0, alias="seatedAttendance")
    standing_attendance: Optional[int] = Field(None, ge=0, alias="standingAttendance")
    mixed_capacity_limit: Optional[int] = Field(None, ge=1, alias="mixedCapacityLimit")
    status: Optional[Literal["scheduled", "unpublished", "draft", "closed"]] = None
    reason: Optional[str] = None

    model_config = ConfigDict(populate_by_name=True)


class EventChangeHistoryResponse(BaseModel):
    id: str
    event_id: str = Field(..., alias="eventId")
    actor_id: str = Field(..., alias="actorId")
    actor_name: Optional[str] = Field(None, alias="actorName")
    actor_role: str = Field(..., alias="actorRole")
    change_type: str = Field(..., alias="changeType")
    changed_fields: list[str] = Field(default_factory=list, alias="changedFields")
    previous_values: dict[str, Any] = Field(default_factory=dict, alias="previousValues")
    new_values: dict[str, Any] = Field(default_factory=dict, alias="newValues")
    reason: Optional[str] = None
    created_at: str = Field(..., alias="createdAt")

    model_config = ConfigDict(populate_by_name=True)


class EventCancelRequest(BaseModel):
    reason: Optional[str] = Field(None, max_length=500, description="Formal event cancellation reason")

    model_config = ConfigDict(populate_by_name=True)
