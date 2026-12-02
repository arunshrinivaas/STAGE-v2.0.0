from typing import Optional, List, Literal
from pydantic import BaseModel, Field

PaymentMethodType = Literal["upi", "credit_card", "debit_card", "net_banking", "digital_wallet"]
PaymentStatusType = Literal["pending", "processing", "successful", "failed", "cancelled"]
SimulatedOutcomeType = Literal["successful", "failed", "cancelled"]

class AttendeeInfo(BaseModel):
    fullName: str = Field(..., min_length=1, alias="fullName")
    age: int = Field(..., ge=1, le=120, alias="age")

    class Config:
        populate_by_name = True

class BookingCreate(BaseModel):
    eventId: str = Field(..., alias="eventId")
    ticketCount: int = Field(1, ge=1, le=10, alias="ticketCount")
    attendeeName: str = Field(..., alias="attendeeName")
    attendeeEmail: str = Field(..., alias="attendeeEmail")
    purchaserPhone: Optional[str] = Field(None, alias="purchaserPhone")
    attendees: Optional[List[AttendeeInfo]] = Field(None, alias="attendees")
    paymentMethod: Optional[PaymentMethodType] = Field(None, alias="paymentMethod")
    paymentStatus: Optional[PaymentStatusType] = Field(None, alias="paymentStatus")
    paymentAmount: Optional[float] = Field(None, alias="paymentAmount")
    idempotencyKey: Optional[str] = Field(None, alias="idempotencyKey")
    simulatedOutcome: Optional[SimulatedOutcomeType] = Field(None, alias="simulatedOutcome")

    class Config:
        populate_by_name = True

class BookingCancelRequest(BaseModel):
    reason: Optional[str] = Field(None, max_length=500, description="Optional cancellation reason")

class BookingResponse(BaseModel):
    id: str
    bookingCode: str
    eventId: str
    eventTitle: str
    eventArtForm: str
    eventDate: str
    eventTime: str
    venueName: str
    city: str
    ticketCount: int
    totalPaid: float
    currency: str = "₹"
    attendeeName: str
    attendeeEmail: str
    userId: Optional[str] = None
    purchaserPhone: Optional[str] = None
    attendees: Optional[List[AttendeeInfo]] = None
    linkedCauseName: Optional[str] = None
    causeContributionAmount: Optional[float] = 0.0
    bookedAt: str
    qrCodePlaceholder: str
    status: str = "confirmed"
    isSimulated: bool = True
    bookingType: Optional[str] = "paid_pass"
    paymentStatus: Optional[str] = None
    paymentMethod: Optional[str] = None
    transactionRef: Optional[str] = None
    cancelledAt: Optional[str] = None
    cancellationReason: Optional[str] = None
    refundStatus: Optional[str] = "none"
    refundAmount: Optional[float] = 0.0

    class Config:
        populate_by_name = True
