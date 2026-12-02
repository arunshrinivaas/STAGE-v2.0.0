from typing import Optional, Literal
from pydantic import BaseModel, Field

class VoluntaryContributionCreate(BaseModel):
    amount: float = Field(..., ge=10.0)
    donor_name: Optional[str] = Field("Rhea Sen", alias="donorName")
    donor_email: Optional[str] = Field("rhea.sen@example.com", alias="donorEmail")
    event_id: Optional[str] = Field(None, alias="eventId")
    payment_method: Optional[Literal["upi", "credit_card", "debit_card", "net_banking", "digital_wallet"]] = Field(None, alias="paymentMethod")
    payment_amount: Optional[float] = Field(None, alias="paymentAmount")
    idempotency_key: Optional[str] = Field(None, alias="idempotencyKey")
    simulated_outcome: Optional[Literal["successful", "failed", "cancelled"]] = Field(None, alias="simulatedOutcome")

    class Config:
        populate_by_name = True

class ContributionResponse(BaseModel):
    id: str
    causeId: str
    causeTitle: str
    eventId: str
    eventTitle: str
    performerName: str
    venueName: str
    date: str
    ticketsSold: int
    grossProceeds: float
    pledgedPercentage: float
    impactAmount: float
    currency: str = "₹"
    isSimulated: bool = True
    campaignEligibility: str = Field("verified_eligible", alias="campaignEligibility")
    paymentStatus: str = Field("simulated_cleared", alias="paymentStatus")
    settlementStatus: str = Field("simulated_escrow", alias="settlementStatus")
    verificationStatus: Optional[str] = "verified"
    contributionType: Optional[str] = "ticket_pledge"
    paymentMethod: Optional[str] = None
    transactionRef: Optional[str] = None

    class Config:
        populate_by_name = True
