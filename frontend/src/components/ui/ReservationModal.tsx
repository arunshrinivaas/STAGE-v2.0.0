"use client";

import React, { useState, useEffect, useRef } from "react";
import {
  XIcon,
  CheckIcon,
  CalendarIcon,
  MapPinIcon,
  TicketIcon,
  BuildingIcon,
  HeartIcon,
  AlertCircleIcon,
} from "./Icons";
import { Badge } from "./Badge";
import { PerformanceEvent, StageVenue, SocialCause } from "@/types";
import { useStageStore } from "@/context/StageStoreContext";
import {
  AttendeeDraft,
  BookingStep,
  PAYMENT_METHODS,
  PaymentMethod,
  PaymentState,
  applySameAsPurchaser,
  createInitialAttendees,
  resizeAttendees,
  shouldShowSameAsPurchaser,
  syncPurchaserNameToAttendees,
  validateBookingForm,
} from "@/lib/bookingAttendees";

export type ModalPayload =
  | { type: "event"; data: PerformanceEvent }
  | { type: "venue"; data: StageVenue }
  | { type: "cause"; data: SocialCause }
  | null;

interface ReservationModalProps {
  payload: ModalPayload;
  onClose: () => void;
}

interface ResultData {
  title: string;
  subtitle: string;
  badge: string;
  badgeVariant?: "terracotta" | "status" | "outline" | "default";
  details: { label: string; value: string }[];
  note: string;
}

export function ReservationModal({ payload, onClose }: ReservationModalProps) {
  const {
    bookEvent,
    makeVoluntaryContribution,
    createPerformanceRequest,
    currentUser,
    demoLogin,
  } = useStageStore();

  const [ticketCount, setTicketCount] = useState(1);
  const [contributionAmount, setContributionAmount] = useState(500);
  const [voluntaryDonation, setVoluntaryDonation] = useState(0);
  const [purchaserName, setPurchaserName] = useState("Pooja Sen");
  const [purchaserPhone, setPurchaserPhone] = useState("+91 98765 43210");
  const [purchaserEmail, setPurchaserEmail] = useState("pooja.sen@example.com");
  const [attendees, setAttendees] = useState<AttendeeDraft[]>(() =>
    createInitialAttendees(1)
  );
  const [sameAsPurchaser, setSameAsPurchaser] = useState(false);
  const [requestedDate, setRequestedDate] = useState("2026-12-12");
  const [performerGenre, setPerformerGenre] = useState("Acoustic / Indie");
  const [riderNote, setRiderNote] = useState("2 vocal mics, DI box for acoustic cello, warm spotlight.");

  const [isSubmitting, setIsSubmitting] = useState(false);
  const isSubmittingRef = useRef(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [resultData, setResultData] = useState<ResultData | null>(null);

  const [bookingStep, setBookingStep] = useState<BookingStep>("attendees");
  const [paymentState, setPaymentState] = useState<PaymentState>("pending");
  const [paymentMethod, setPaymentMethod] = useState<PaymentMethod>("upi");
  const [simulatedOutcome, setSimulatedOutcome] = useState<"successful" | "failed">("successful");
  const [idempotencyKey, setIdempotencyKey] = useState<string>("");
  const [model3AdmissionBooking, setModel3AdmissionBooking] = useState<{ bookingCode: string; attendeesCount: number } | null>(null);
  const [authErrorPrompt, setAuthErrorPrompt] = useState<string | null>(null);

  const payloadId = payload?.data ? (payload.data as { id?: string }).id : undefined;
  const payloadType = payload?.type;

  useEffect(() => {
    setTicketCount(1);
    setSameAsPurchaser(false);
    setAttendees(createInitialAttendees(1));
    setSubmitError(null);
    setResultData(null);
    setVoluntaryDonation(0);
    setBookingStep("attendees");
    setPaymentState("pending");
    setPaymentMethod("upi");
    setSimulatedOutcome("successful");
    setIdempotencyKey(`idem-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`);
    setModel3AdmissionBooking(null);
    setAuthErrorPrompt(null);
  }, [payloadType, payloadId]);

  const handleTicketCountChange = (nextCount: number) => {
    setTicketCount(nextCount);
    setSameAsPurchaser(false);
    setAttendees((prev) => resizeAttendees(prev, nextCount));
  };

  const handlePurchaserNameChange = (nextName: string) => {
    setPurchaserName(nextName);
    setAttendees((prev) =>
      syncPurchaserNameToAttendees(prev, nextName, sameAsPurchaser, ticketCount)
    );
  };

  const handleSameAsPurchaserChange = (checked: boolean) => {
    setSameAsPurchaser(checked);
    setAttendees((prev) => applySameAsPurchaser(prev, purchaserName, checked));
  };

  const handleAttendeeChange = (
    index: number,
    field: "fullName" | "age",
    value: string
  ) => {
    setAttendees((prev) =>
      prev.map((att, idx) => (idx === index ? { ...att, [field]: value } : att))
    );
  };

  if (!payload) return null;

  const executeEventBooking = async (
    stepAction: "attendees_next" | "confirm_payment" | "cancel_payment"
  ) => {
    if (!payload || payload.type !== "event") return;
    if (isSubmittingRef.current) return;
    setSubmitError(null);

    const validation = validateBookingForm({
      ticketCount,
      purchaserName,
      purchaserPhone,
      purchaserEmail,
      attendees,
    });
    if (!validation.valid) {
      setSubmitError(validation.error);
      return;
    }

    const ev = payload.data;
    if (ev.status === "cancelled" || ev.seatStatus === "cancelled" || (ev as any).seat_status === "cancelled") {
      setSubmitError("This performance showcase has been cancelled by the organiser and is no longer accepting reservations.");
      return;
    }
    const model = ev.eventModel || ev.event_model || "legacy_unclassified";
    const ticketing = ev.ticketingType || ev.ticketing_type || "paid_pass";
    const isFree =
      model === "model_2_open_talent" ||
      ticketing === "free_rsvp" ||
      ticketing === "open_walkin" ||
      model === "model_3_cause_driven";
    const unitPrice = isFree
      ? 0
      : ev.seats?.priceLabel
      ? parseInt(ev.seats.priceLabel.replace(/\D/g, "") || "450", 10)
      : 450;
    const grossPayable = ticketCount * unitPrice;

    // Handle Model 1 multi-step progression
    if (!isFree && stepAction === "attendees_next") {
      if (ev.allocationComplete === false || model !== "model_1_commercial") {
        setSubmitError(
          "Paid booking unavailable: this event's financial allocation is incomplete. The organiser must configure and validate the full allocation before ticket sales can proceed."
        );
        return;
      }
      setBookingStep("summary");
      return;
    }

    if (stepAction === "cancel_payment") {
      setPaymentState("cancelled");
      setBookingStep("result");
      setResultData(
        model === "model_3_cause_driven" && model3AdmissionBooking
          ? {
              title: "Community Pass Reserved (Donation Cancelled)",
              subtitle: `Your free entry pass for "${ev.title}" is confirmed. The optional donation was cancelled.`,
              badge: "Model 3: Free Entry Only",
              badgeVariant: "status",
              details: [
                { label: "Pass Code", value: model3AdmissionBooking.bookingCode },
                { label: "Pass Fee", value: "₹0.00 (Community Free Entry)" },
                { label: "Donation Status", value: "Cancelled (₹0 charged)" },
              ],
              note: "No donation payment was processed. Your free admission pass remains valid.",
            }
          : {
              title: "Payment Cancelled — No Pass Issued",
              subtitle: `Your order for "${ev.title}" was cancelled before payment confirmation.`,
              badge: "Payment Cancelled",
              badgeVariant: "outline",
              details: [
                { label: "Payment State", value: "cancelled" },
                { label: "Amount Charged", value: "₹0.00" },
                { label: "Digital Pass", value: "Not Issued" },
              ],
              note: "Simulated payment was cancelled. No pass was issued and no financial settlement was recorded.",
            }
      );
      return;
    }

    // Model 3 with voluntary donation > 0: first reserve free admission pass, then show separate donation payment confirmation
    if (model === "model_3_cause_driven" && voluntaryDonation > 0 && stepAction === "attendees_next") {
      isSubmittingRef.current = true;
      setIsSubmitting(true);
      try {
        const freeBooking = await bookEvent(
          ev.id,
          ticketCount,
          purchaserName.trim(),
          purchaserEmail.trim(),
          purchaserPhone.trim(),
          validation.attendeesPayload
        );
        setModel3AdmissionBooking({
          bookingCode: freeBooking.bookingCode || "STG-COMM-PASS",
          attendeesCount: validation.attendeesPayload.length,
        });
        setPaymentState("pending");
        setBookingStep("payment");
      } catch (err: any) {
        setSubmitError(err.message || "Unable to reserve community pass.");
      } finally {
        isSubmittingRef.current = false;
        setIsSubmitting(false);
      }
      return;
    }

    // Model 3 separate donation payment confirmation
    if (model === "model_3_cause_driven" && voluntaryDonation > 0 && stepAction === "confirm_payment") {
      isSubmittingRef.current = true;
      setIsSubmitting(true);
      setPaymentState("processing");
      setBookingStep("processing");
      try {
        if (!ev.linkedCause?.id) {
          throw new Error("No verified campaign is linked for voluntary contribution.");
        }
        const entry = await makeVoluntaryContribution(
          ev.linkedCause.id,
          voluntaryDonation,
          purchaserName.trim(),
          purchaserEmail.trim(),
          ev.id,
          {
            paymentMethod,
            paymentAmount: voluntaryDonation,
            idempotencyKey,
            simulatedOutcome,
          }
        );
        setPaymentState("successful");
        setBookingStep("result");
        setResultData({
          title: "Community Pass & Voluntary Donation Confirmed",
          subtitle: `Your free pass for "${ev.title}" and voluntary endowment contribution are confirmed.`,
          badge: "Model 3: Cause-Driven Art",
          badgeVariant: "status",
          details: [
            { label: "Pass Code", value: model3AdmissionBooking?.bookingCode || "STG-COMM-PASS" },
            { label: "Pass Fee", value: "₹0.00 (Community Free Entry)" },
            { label: "Voluntary Donation", value: `₹${voluntaryDonation}` },
            { label: "Donation Payment Method", value: PAYMENT_METHODS.find((m) => m.id === paymentMethod)?.label || paymentMethod },
            { label: "Transaction Ref", value: entry.transactionRef || "SIM-DON-OK" },
            { label: "Cause Allocation", value: "100% to Cause Endowment (Zero Deductions)" },
          ],
          note: "Simulated Payment — No Real Funds Transferred. 100% of the voluntary donation was credited to the verified cause endowment.",
        });
      } catch (err: any) {
        setPaymentState("failed");
        setBookingStep("result");
        setResultData({
          title: "Donation Payment Failed",
          subtitle: `Your free admission pass (${model3AdmissionBooking?.bookingCode || "confirmed"}) remains valid, but the voluntary donation did not complete.`,
          badge: "Donation Failed",
          badgeVariant: "outline",
          details: [
            { label: "Pass Code", value: model3AdmissionBooking?.bookingCode || "STG-COMM-PASS" },
            { label: "Payment State", value: "failed" },
            { label: "Reason", value: err.message || "Simulated payment failed" },
          ],
          note: "No donation funds were credited. You may retry with another method or close.",
        });
      } finally {
        isSubmittingRef.current = false;
        setIsSubmitting(false);
      }
      return;
    }

    // Direct free booking (Model 2 or Model 3 with ₹0 donation) OR Model 1 confirm_payment
    isSubmittingRef.current = true;
    setIsSubmitting(true);
    if (!isFree) {
      setPaymentState("processing");
      setBookingStep("processing");
    }

    try {
      const booking = await bookEvent(
        ev.id,
        ticketCount,
        purchaserName.trim(),
        purchaserEmail.trim(),
        purchaserPhone.trim(),
        validation.attendeesPayload,
        isFree
          ? undefined
          : {
              paymentMethod,
              paymentStatus: "successful",
              paymentAmount: grossPayable,
              idempotencyKey,
              simulatedOutcome,
            }
      );

      if (model === "model_2_open_talent" || ticketing === "free_rsvp" || isFree) {
        setBookingStep("result");
        setResultData({
          title: model === "model_3_cause_driven" ? "Community Pass Reserved" : "Free RSVP Pass Confirmed",
          subtitle: `Your entry reservation for "${ev.title}" is confirmed.`,
          badge: model === "model_3_cause_driven" ? "Model 3: Cause-Driven Art" : "Model 2: Open Talent",
          badgeVariant: model === "model_3_cause_driven" ? "status" : "outline",
          details: [
            { label: "Pass Code", value: booking.bookingCode || "STG-RSVP-FREE" },
            { label: "Seats Reserved", value: `${ticketCount} ${ticketCount === 1 ? "seat" : "seats"}` },
            { label: "Total Payable", value: "₹0.00 (Free Entry)" },
            { label: "Financial Settlement", value: "None (Zero-Dollar Reservation)" },
            { label: "Purchaser", value: `${purchaserName.trim()} (${purchaserEmail.trim()})` },
            { label: "Attendees Registered", value: `${validation.attendeesPayload.length}` },
          ],
          note: "No payment was charged or simulated. Capacity is registered for live door check-in.",
        });
      } else {
        setPaymentState("successful");
        setBookingStep("result");
        const totalPaid = booking.totalPaid || grossPayable;
        const allocSummary = ev.allocationSummary || ev.allocation_summary || "";
        const allUnset = ev.causePercentage == null && ev.performerPercentage == null && ev.venuePercentage == null;
        const hasValidCompleteSplit =
          ev.causePercentage != null &&
          ev.performerPercentage != null &&
          ev.venuePercentage != null &&
          Math.round((ev.causePercentage + ev.performerPercentage + ev.venuePercentage) * 100) === 10000;
        const causePct = allUnset ? 70 : ev.causePercentage;
        const perfPct = allUnset ? 15 : ev.performerPercentage;
        const venuePct = allUnset ? 15 : ev.venuePercentage;

        setResultData({
          title: "Payment Confirmed & Digital Pass Issued",
          subtitle: `Your booking for "${ev.title}" is confirmed.`,
          badge: "Model 1: Fundraising Concert",
          badgeVariant: "terracotta",
          details: [
            { label: "Booking Code", value: booking.bookingCode || "STG-PAID-PASS" },
            { label: "Payment Status", value: booking.paymentStatus || "successful" },
            { label: "Payment Method", value: PAYMENT_METHODS.find((m) => m.id === (booking.paymentMethod || paymentMethod))?.label || paymentMethod },
            { label: "Transaction Ref", value: booking.transactionRef || "SIM-TXN-OK" },
            { label: "Seats Reserved", value: `${ticketCount} ${ticketCount === 1 ? "seat" : "seats"}` },
            { label: "Net Distributable Proceeds", value: `₹${totalPaid}` },
            { label: "Allocation Matrix", value: allocSummary },
            ...(hasValidCompleteSplit || allUnset
              ? [
                  { label: `Cause Endowment (${causePct}%)`, value: `₹${Math.round(totalPaid * ((causePct || 0) / 100))}` },
                  { label: `Performer (${perfPct}%)`, value: `₹${Math.round(totalPaid * ((perfPct || 0) / 100))}` },
                  { label: `Venue Provider (${venuePct}%)`, value: `₹${Math.round(totalPaid * ((venuePct || 0) / 100))}` },
                ]
              : []),
          ],
          note: "Simulated Payment — No Real Funds Transferred. Calculated on authoritative net distributable revenue (after applicable refunds and approved deductions) with zero hidden platform deductions.",
        });
      }
    } catch (err: any) {
      const status = typeof err?.status === "number" ? err.status : undefined;
      if (status === 401 || status === 403) {
        // Distinguish authentication/authorization errors from simulated payment failures
        setPaymentState("pending");
        setBookingStep(isFree ? "attendees" : "payment");
        setAuthErrorPrompt(
          err.message || "Authentication required. Please sign in as an Audience member to continue."
        );
      } else if (!isFree) {
        setPaymentState("failed");
        setBookingStep("result");
        setResultData({
          title: "Simulated Payment Failed — No Pass Issued",
          subtitle: `Payment for "${ev.title}" did not complete.`,
          badge: "Payment Failed",
          badgeVariant: "outline",
          details: [
            { label: "Payment State", value: "failed" },
            { label: "Selected Method", value: PAYMENT_METHODS.find((m) => m.id === paymentMethod)?.label || paymentMethod },
            { label: "Digital Pass", value: "Not Issued" },
            { label: "Reason", value: err.message || "Simulated payment failed" },
          ],
          note: "Simulated Payment — No Real Funds Transferred. No pass was issued and no financial settlement was recorded.",
        });
      } else {
        setSubmitError(err.message || "Unable to complete booking.");
      }
    } finally {
      isSubmittingRef.current = false;
      setIsSubmitting(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (isSubmittingRef.current) return;
    setSubmitError(null);

    if (payload.type === "event") {
      await executeEventBooking("attendees_next");
      return;
    }

    isSubmittingRef.current = true;
    setIsSubmitting(true);
    try {
          if (payload.type === "cause") {
            const cause = payload.data;
            await makeVoluntaryContribution(
              cause.id,
              contributionAmount,
              purchaserName,
              purchaserEmail
            );

            setResultData({
              title: "Endowment Contribution Recorded",
              subtitle: `Your contribution to "${cause.title}" was recorded.`,
              badge: "100% Cause Endowment",
              badgeVariant: "status",
              details: [
                { label: "Amount Contributed", value: `₹${contributionAmount}` },
                { label: "Beneficiary / Campaign", value: cause.title },
                { label: "Campaign Eligibility", value: "Platform-Vetted Organiser" },
                { label: "Payment Mode", value: "Simulated Sandbox (No Real Funds)" },
                { label: "Platform Commission", value: "₹0.00 (Zero Deductions)" },
                { label: "Contributor", value: purchaserName },
              ],
              note: "100% of this contribution is credited to the cause endowment ledger. Verification denotes platform organizer identity vetting, not statutory tax-exemption audit. No live bank rail deduction has occurred.",
            });
          } else if (payload.type === "venue") {
            const venue = payload.data;
            await createPerformanceRequest({
              performerId: currentUser?.id || "perf-mehta",
              performerName: currentUser?.name || "Aarav Mehta & Clara Dubois",
              performerHandle: currentUser?.handle || "@mehta.dubois",
              title: `${performerGenre} Showcase`,
              artForm: "Music",
              preferredLocation:
                venue.location?.neighborhood || venue.location?.city || "Local Venue",
              venueId: venue.id,
              venueName: venue.name,
              date: requestedDate,
              time: "7:00 PM",
              expectedAudienceSize: Math.min(venue.capacity?.seated || 80, 80),
              budget: 0,
              currency: "₹",
              description: riderNote,
              technicalRider: riderNote,
            });

            setResultData({
              title: "Stage Pitch Submitted",
              subtitle: `Your proposal has been delivered to ${venue.name}.`,
              badge: "Model 2: Open Talent Pipeline",
              badgeVariant: "outline",
              details: [
                { label: "Venue", value: venue.name },
                { label: "Art Form / Set", value: performerGenre },
                { label: "Requested Date", value: requestedDate },
                { label: "Status", value: "Pending Host Review" },
              ],
              note: "When the venue provider reviews and approves your pitch, a Model 2 Open Talent event will be automatically published on STAGE.",
            });
          }
        } catch (err: any) {
          console.error("Reservation/Action error:", err);
          setSubmitError(
            err.message || "An unexpected error occurred while processing your request."
          );
        } finally {
          isSubmittingRef.current = false;
          setIsSubmitting(false);
        }
  };

  const isModel2 =
    payload.type === "event" &&
    (payload.data.eventModel === "model_2_open_talent" ||
      payload.data.event_model === "model_2_open_talent" ||
      payload.data.ticketingType === "free_rsvp" ||
      payload.data.ticketing_type === "free_rsvp" ||
      payload.data.seats?.priceLabel === "Free RSVP");

  const isModel3 =
    payload.type === "event" &&
    (payload.data.eventModel === "model_3_cause_driven" ||
      payload.data.event_model === "model_3_cause_driven");

  const isModel1 =
    payload.type === "event" &&
    (payload.data.eventModel === "model_1_commercial" ||
      payload.data.event_model === "model_1_commercial");

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 sm:p-6 overflow-y-auto">
      {/* Backdrop */}
      <div
        className="fixed inset-0 bg-[#191817]/60 backdrop-blur-sm transition-opacity"
        onClick={onClose}
      />

      {/* Modal Dialog */}
      <div className="relative w-full max-w-lg bg-[#FAFAF7] rounded-3xl border border-[#E8E5DC] shadow-2xl p-6 sm:p-8 z-10 transition-all my-8 text-[#191817]">
        {/* Close Button */}
        <button
          onClick={onClose}
          className="absolute top-5 right-5 p-2 rounded-full text-[#6B665E] hover:text-[#191817] hover:bg-[#F4F2EC] transition-colors"
          aria-label="Close dialog"
        >
          <XIcon size={20} />
        </button>

        {resultData ? (
          <div className="text-center py-4">
            <div className="w-14 h-14 mx-auto rounded-full bg-[#EDF5ED] text-[#2D6638] flex items-center justify-center mb-4 border border-[#CFE4CF]">
              <CheckIcon size={28} />
            </div>
            <div className="mb-2">
              <Badge variant={resultData.badgeVariant || "status"} size="sm">
                {resultData.badge}
              </Badge>
            </div>
            <h3 className="font-editorial text-2xl font-bold text-[#191817] mb-1">
              {resultData.title}
            </h3>
            <p className="text-sm text-[#6B665E] mb-5 max-w-sm mx-auto">
              {resultData.subtitle}
            </p>

            <div className="bg-white p-4 rounded-2xl border border-[#E8E5DC] text-left text-xs space-y-2 mb-5">
              {resultData.details.map((d, i) => (
                <div key={i} className="flex justify-between items-center py-1 border-b border-[#F4F2EC] last:border-0">
                  <span className="text-[#8E897F] font-medium">{d.label}</span>
                  <span className="font-semibold text-[#191817] font-mono">{d.value}</span>
                </div>
              ))}
            </div>

            <div className="p-3 bg-[#FAF4EB] border border-[#ECD9BA] rounded-xl text-xs text-[#A66E2E] mb-6 leading-relaxed text-left">
              <strong>Notice:</strong> {resultData.note}
            </div>

            <button
              onClick={onClose}
              className="w-full py-3 px-5 rounded-full bg-[#191817] text-[#FAFAF7] hover:bg-[#2D2A26] font-medium text-sm transition-all"
            >
              Done
            </button>
          </div>
        ) : (
          <div>
            <div className="flex items-center gap-2 mb-3">
              {payload.type === "event" && (
                <>
                  {isModel2 ? (
                    <Badge variant="outline">Model 2: Open Talent (Free)</Badge>
                  ) : isModel3 ? (
                    <Badge variant="status">Model 3: Cause-Driven Art</Badge>
                  ) : isModel1 ? (
                    <Badge variant="terracotta">Model 1: Fundraising Concert</Badge>
                  ) : (
                    <Badge variant="outline">Legacy Unclassified</Badge>
                  )}
                </>
              )}
              {payload.type === "venue" && <Badge variant="default">Stage Rider Pitch</Badge>}
              {payload.type === "cause" && <Badge variant="terracotta">Direct Cause Endowment</Badge>}
            </div>

            {authErrorPrompt && (
              <div className="p-3.5 mb-4 rounded-xl bg-[#FAF4EB] border border-[#ECD9BA] text-[#A66E2E] text-xs space-y-2">
                <div>
                  <strong className="block mb-0.5">Audience Authentication Required:</strong>
                  {authErrorPrompt}
                </div>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    disabled={isSubmitting}
                    onClick={async () => {
                      setAuthErrorPrompt(null);
                      try {
                        await demoLogin("audience");
                        await executeEventBooking(
                          bookingStep === "payment" ? "confirm_payment" : "attendees_next"
                        );
                      } catch (e: any) {
                        setSubmitError(e?.message || "Demo sign-in failed.");
                      }
                    }}
                    className="px-3 py-1.5 rounded-full bg-[#191817] text-white text-[11px] font-medium hover:bg-[#C85A32] transition-colors"
                  >
                    Sign in as Demo Audience & Retry
                  </button>
                  <a
                    href="/login"
                    className="px-3 py-1.5 rounded-full bg-white border border-[#ECD9BA] text-[#191817] text-[11px] font-medium hover:bg-[#F4F2EC]"
                  >
                    Go to Login
                  </a>
                </div>
              </div>
            )}

            {submitError && (
              <div className="p-3.5 mb-4 rounded-xl bg-[#FDF2F2] border border-[#F8D7DA] text-[#A82A2A] text-xs flex items-start gap-2">
                <AlertCircleIcon size={16} className="shrink-0 mt-0.5" />
                <div className="flex-1">
                  <strong className="block mb-0.5">Operation Rejected:</strong>
                  {submitError}
                </div>
              </div>
            )}

            {payload.type === "event" && (
              <>
                <h3 className="font-editorial text-2xl font-bold text-[#191817] mb-1">
                  {payload.data.title}
                </h3>
                <p className="text-sm text-[#6B665E] mb-4">
                  By <span className="text-[#191817] font-medium">{payload.data.performer.name}</span>
                </p>

                {/* Event Highlights */}
                <div className="bg-[#F4F2EC] p-3.5 rounded-2xl border border-[#E8E5DC] text-xs text-[#5A554D] space-y-1.5 mb-5">
                  <div className="flex items-center gap-2">
                    <CalendarIcon size={14} className="text-[#C85A32]" />
                    <span>{payload.data.date} · {payload.data.time}</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <MapPinIcon size={14} className="text-[#C85A32]" />
                    <span>{payload.data.location?.venueName}, {payload.data.location?.city}</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <TicketIcon size={14} className="text-[#C85A32]" />
                    <span>
                      {payload.data.seats?.available} seats left ·{" "}
                      <strong className="text-[#191817]">
                        {isModel2
                          ? "Free RSVP (₹0)"
                          : isModel3
                          ? "Free Entry (Voluntary Donation)"
                          : payload.data.seats?.priceLabel}
                      </strong>
                    </span>
                  </div>
                </div>

                {/* Model-specific guidance */}
                {isModel2 ? (
                  <div className="p-3 bg-[#F4F6F8] border border-[#D5DCE2] rounded-xl text-xs text-[#425466] mb-4">
                    <strong>Model 2 Open Talent:</strong> Admission is free. RSVP registers your seat for capacity management without any financial transaction.
                  </div>
                ) : isModel3 ? (
                  <div className="p-3 bg-[#FAF4EB] border border-[#ECD9BA] rounded-xl text-xs text-[#A66E2E] mb-4">
                    <strong>Model 3 Community Performance:</strong> Free entry for the public. Optional voluntary donations support verified NGO endowment with zero deductions.
                  </div>
                ) : isModel1 ? (
                  <div className="p-3 bg-[#FBF0EB] border border-[#F5DACD] rounded-xl text-xs text-[#C85A32] mb-4">
                    <strong>Model 1 Transparent Economics:</strong>{" "}
                    {payload.data.allocationSummary || "Allocation: Incomplete — settlement breakdown unavailable"}
                    {payload.data.allocationComplete ? " (calculated on net distributable revenue; no hidden platform deductions)." : "."}
                  </div>
                ) : (
                  <div className="p-3 bg-[#F4F2EC] border border-[#D5D1C6] rounded-xl text-xs text-[#5A554D] mb-4">
                    <strong>Legacy Unclassified Event:</strong>{" "}
                    {payload.data.allocationSummary || "Allocation: Incomplete — settlement breakdown unavailable"}
                  </div>
                )}

                {bookingStep === "attendees" && (
                <form onSubmit={handleSubmit} className="space-y-4">
                  <div>
                    <label className="block text-xs font-medium text-[#191817] mb-1.5">
                      Number of Passes
                    </label>
                    <div className="flex items-center gap-2">
                      {[1, 2, 4, 6].map((num) => (
                        <button
                          key={num}
                          type="button"
                          onClick={() => handleTicketCountChange(num)}
                          className={`flex-1 py-2 text-xs rounded-xl font-medium border transition-all ${
                            ticketCount === num
                              ? "bg-[#C85A32] text-white border-[#C85A32]"
                              : "bg-white text-[#191817] border-[#E8E5DC] hover:border-[#D5D1C6]"
                          }`}
                        >
                          {num} {num === 1 ? "Pass" : "Passes"}
                        </button>
                      ))}
                    </div>
                  </div>

                  {/* Purchaser Information (collected once per booking) */}
                  <div className="p-3.5 bg-white border border-[#E8E5DC] rounded-2xl space-y-3">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-semibold text-[#191817]">
                        Purchaser Information
                      </span>
                      <span className="text-[10px] text-[#8E897F]">Once per booking</span>
                    </div>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      <div>
                        <label className="block text-[11px] font-medium text-[#191817] mb-1">
                          Purchaser Name
                        </label>
                        <input
                          type="text"
                          required
                          aria-label="Purchaser Name"
                          value={purchaserName}
                          onChange={(e) => handlePurchaserNameChange(e.target.value)}
                          className="w-full px-3 py-2 text-xs rounded-xl bg-[#FAFAF7] border border-[#E8E5DC] focus:outline-none focus:border-[#C85A32] text-[#191817]"
                        />
                      </div>
                      <div>
                        <label className="block text-[11px] font-medium text-[#191817] mb-1">
                          Phone Number
                        </label>
                        <input
                          type="tel"
                          required
                          aria-label="Purchaser Phone Number"
                          value={purchaserPhone}
                          onChange={(e) => setPurchaserPhone(e.target.value)}
                          className="w-full px-3 py-2 text-xs rounded-xl bg-[#FAFAF7] border border-[#E8E5DC] focus:outline-none focus:border-[#C85A32] text-[#191817]"
                        />
                      </div>
                    </div>
                    <div>
                      <label className="block text-[11px] font-medium text-[#191817] mb-1">
                        Email Address
                      </label>
                      <input
                        type="email"
                        required
                        aria-label="Purchaser Email Address"
                        value={purchaserEmail}
                        onChange={(e) => setPurchaserEmail(e.target.value)}
                        className="w-full px-3 py-2 text-xs rounded-xl bg-[#FAFAF7] border border-[#E8E5DC] focus:outline-none focus:border-[#C85A32] text-[#191817]"
                      />
                    </div>
                  </div>

                  {/* Dynamic Attendee Details (1..N matching selected pass quantity) */}
                  <div className="space-y-2.5 max-h-64 overflow-y-auto pr-1">
                    <div className="flex items-center justify-between text-xs font-semibold text-[#191817]">
                      <span>Attendee Details ({attendees.length} {attendees.length === 1 ? "Pass" : "Passes"})</span>
                      <span className="text-[10px] font-normal text-[#8E897F]">Name & Age per pass</span>
                    </div>
                    {attendees.slice(0, ticketCount).map((att, idx) => {
                      const showSameCheckbox = idx === 0 && shouldShowSameAsPurchaser(ticketCount);
                      const isLinkedToPurchaser = showSameCheckbox && sameAsPurchaser;
                      return (
                      <div
                        key={att.key}
                        data-testid={`attendee-section-${idx}`}
                        className="p-3 bg-white border border-[#E8E5DC] rounded-xl space-y-2"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-[11px] font-semibold text-[#6B665E]">
                            Attendee {idx + 1}
                          </span>
                          {showSameCheckbox && (
                            <label className="inline-flex items-center gap-1.5 text-[11px] font-medium text-[#191817] cursor-pointer select-none">
                              <input
                                type="checkbox"
                                checked={sameAsPurchaser}
                                onChange={(e) => handleSameAsPurchaserChange(e.target.checked)}
                                aria-label="Same as purchaser"
                                className="rounded border-[#D5D1C6] text-[#C85A32] focus:ring-[#C85A32]"
                              />
                              <span>Same as purchaser</span>
                            </label>
                          )}
                        </div>
                        <div className="grid grid-cols-3 gap-2.5">
                          <div className="col-span-2">
                            <div className="flex items-center justify-between mb-1">
                              <label className="block text-[11px] font-medium text-[#191817]">
                                Full Name
                              </label>
                              {isLinkedToPurchaser && (
                                <span className="text-[10px] text-[#C85A32] font-medium">
                                  Linked to purchaser
                                </span>
                              )}
                            </div>
                            <input
                              type="text"
                              required
                              readOnly={isLinkedToPurchaser}
                              placeholder={`Attendee ${idx + 1} full name`}
                              aria-label={`Attendee ${idx + 1} Full Name`}
                              value={att.fullName}
                              onChange={(e) =>
                                handleAttendeeChange(idx, "fullName", e.target.value)
                              }
                              className={`w-full px-3 py-2 text-xs rounded-xl border focus:outline-none text-[#191817] ${
                                isLinkedToPurchaser
                                  ? "bg-[#F4F2EC] border-[#D5D1C6] text-[#5A554D] cursor-not-allowed"
                                  : "bg-[#FAFAF7] border-[#E8E5DC] focus:border-[#C85A32]"
                              }`}
                            />
                          </div>
                          <div>
                            <label className="block text-[11px] font-medium text-[#191817] mb-1">
                              Age
                            </label>
                            <input
                              type="number"
                              required
                              min={1}
                              max={120}
                              placeholder="Age"
                              aria-label={`Attendee ${idx + 1} Age`}
                              value={att.age}
                              onChange={(e) =>
                                handleAttendeeChange(idx, "age", e.target.value)
                              }
                              className="w-full px-3 py-2 text-xs rounded-xl bg-[#FAFAF7] border border-[#E8E5DC] focus:outline-none focus:border-[#C85A32] text-[#191817]"
                            />
                          </div>
                        </div>
                      </div>
                      );
                    })}
                  </div>

                  {isModel3 && (
                    <div className="p-3 bg-white border border-[#E8E5DC] rounded-xl space-y-2">
                      <div className="flex justify-between items-center text-xs">
                        <span className="font-medium text-[#191817] flex items-center gap-1.5">
                          <HeartIcon size={14} className="text-[#C85A32]" />
                          Optional Voluntary Contribution
                        </span>
                        <span className="text-[#8E897F]">Zero deductions</span>
                      </div>
                      <div className="flex items-center gap-2">
                        {[0, 250, 500, 1000].map((amt) => (
                          <button
                            key={amt}
                            type="button"
                            onClick={() => setVoluntaryDonation(amt)}
                            className={`flex-1 py-1.5 text-xs rounded-lg font-mono font-medium border transition-all ${
                              voluntaryDonation === amt
                                ? "bg-[#2D6638] text-white border-[#2D6638]"
                                : "bg-[#F4F2EC] text-[#191817] border-[#E8E5DC]"
                            }`}
                          >
                            {amt === 0 ? "₹0" : `₹${amt}`}
                          </button>
                        ))}
                      </div>
                    </div>
                  )}

                  <button
                    type="submit"
                    disabled={isSubmitting}
                    className={`w-full py-3 px-5 rounded-full font-medium text-sm transition-all shadow-sm ${
                      isModel2
                        ? "bg-[#191817] text-white hover:bg-[#2D2A26]"
                        : isModel3
                        ? "bg-[#2D6638] text-white hover:bg-[#23522C]"
                        : "bg-[#C85A32] text-white hover:bg-[#B54D27]"
                    } disabled:opacity-50`}
                  >
                    {isSubmitting
                      ? "Processing..."
                      : isModel2
                      ? "Confirm Free RSVP Pass (₹0)"
                      : isModel3
                      ? voluntaryDonation > 0
                        ? `Reserve Free Pass & Continue to ₹${voluntaryDonation} Donation →`
                        : "Confirm Community Entry (Free)"
                      : `Continue to Order Summary · ₹${
                          ticketCount *
                          parseInt(
                            payload.data.seats?.priceLabel?.replace(/\D/g, "") || "450",
                            10
                          )
                        } →`}
                  </button>
                </form>
                )}

                {bookingStep === "summary" && isModel1 && (
                  <div className="space-y-4 mt-2">
                    <div className="p-4 bg-white border border-[#E8E5DC] rounded-2xl space-y-2.5 text-xs">
                      <div className="flex items-center justify-between border-b border-[#F4F2EC] pb-2">
                        <span className="font-semibold text-[#191817]">Step 2 · Order Summary</span>
                        <span className="text-[10px] font-mono text-[#8E897F]">Gross Revenue Base</span>
                      </div>
                      {(() => {
                        const unitPrice = parseInt(
                          payload.data.seats?.priceLabel?.replace(/\D/g, "") || "450",
                          10
                        );
                        const grossTotal = ticketCount * unitPrice;
                        const causePct = payload.data.causePercentage ?? 70;
                        const causeShare = Math.round(grossTotal * (causePct / 100));
                        return (
                          <div className="space-y-1.5">
                            <div className="flex justify-between">
                              <span className="text-[#6B665E]">Event</span>
                              <span className="font-medium text-[#191817]">{payload.data.title}</span>
                            </div>
                            <div className="flex justify-between">
                              <span className="text-[#6B665E]">Date & Venue</span>
                              <span className="text-[#191817]">
                                {payload.data.date} · {payload.data.location?.venueName}
                              </span>
                            </div>
                            <div className="flex justify-between">
                              <span className="text-[#6B665E]">Pass Quantity</span>
                              <span className="font-mono text-[#191817]">{ticketCount}</span>
                            </div>
                            <div className="flex justify-between">
                              <span className="text-[#6B665E]">Individual Pass Price</span>
                              <span className="font-mono text-[#191817]">₹{unitPrice}</span>
                            </div>
                            <div className="flex justify-between">
                              <span className="text-[#6B665E]">Gross Ticket Amount</span>
                              <span className="font-mono text-[#191817]">₹{grossTotal}</span>
                            </div>
                            <div className="flex justify-between">
                              <span className="text-[#6B665E]">Cause Contribution ({causePct}%)</span>
                              <span className="font-mono text-[#2D6638]">₹{causeShare}</span>
                            </div>
                            <div className="flex justify-between pt-2 border-t border-[#F4F2EC] text-sm font-semibold">
                              <span>Total Payable</span>
                              <span className="font-mono text-[#C85A32]">₹{grossTotal}</span>
                            </div>
                            <div className="flex justify-between text-[11px] text-[#8E897F]">
                              <span>Selected Payment Method</span>
                              <span>
                                {PAYMENT_METHODS.find((m) => m.id === paymentMethod)?.label || "Select on next step"}
                              </span>
                            </div>
                          </div>
                        );
                      })()}
                    </div>

                    <div className="flex gap-2">
                      <button
                        type="button"
                        onClick={() => setBookingStep("attendees")}
                        className="px-4 py-2.5 rounded-full border border-[#E8E5DC] text-xs font-medium text-[#6B665E] hover:bg-[#F4F2EC]"
                      >
                        ← Back to Attendee Details
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setPaymentState("pending");
                          setBookingStep("payment");
                        }}
                        className="flex-1 py-2.5 px-5 rounded-full bg-[#C85A32] text-white hover:bg-[#B54D27] font-medium text-xs transition-all"
                      >
                        Proceed to Payment Method →
                      </button>
                    </div>
                  </div>
                )}

                {bookingStep === "payment" && (
                  <div className="space-y-4 mt-2">
                    <div className="p-3 bg-[#FAF4EB] border border-[#ECD9BA] rounded-xl text-[11px] text-[#A66E2E]">
                      <strong>Simulated Payment — No Real Funds Transferred:</strong> Select a simulated payment method below. Do not enter real card numbers, CVVs, or UPI PINs.
                    </div>

                    <div className="p-3.5 bg-white border border-[#E8E5DC] rounded-2xl space-y-2 text-xs">
                      <div className="flex justify-between">
                        <span className="text-[#6B665E]">Event</span>
                        <span className="font-medium text-[#191817]">{payload.data.title}</span>
                      </div>
                      <div className="flex justify-between font-semibold">
                        <span>{isModel3 ? "Voluntary Donation Amount" : "Order Amount"}</span>
                        <span className="font-mono text-[#C85A32]">
                          ₹
                          {isModel3
                            ? voluntaryDonation
                            : ticketCount *
                              parseInt(
                                payload.data.seats?.priceLabel?.replace(/\D/g, "") || "450",
                                10
                              )}
                        </span>
                      </div>
                    </div>

                    <div className="space-y-2">
                      <label className="block text-xs font-semibold text-[#191817]">
                        Select Simulated Payment Method
                      </label>
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                        {PAYMENT_METHODS.map((m) => (
                          <button
                            key={m.id}
                            type="button"
                            onClick={() => setPaymentMethod(m.id)}
                            className={`p-2.5 rounded-xl border text-left transition-all ${
                              paymentMethod === m.id
                                ? "bg-[#FBF0EB] border-[#C85A32] text-[#191817]"
                                : "bg-white border-[#E8E5DC] text-[#5A554D] hover:border-[#D5D1C6]"
                            }`}
                          >
                            <div className="text-xs font-semibold">{m.label}</div>
                            <div className="text-[10px] text-[#8E897F]">{m.hint}</div>
                          </button>
                        ))}
                      </div>
                    </div>

                    <div className="flex items-center justify-between p-2.5 bg-[#F4F2EC] rounded-xl text-[11px]">
                      <span className="text-[#5A554D] font-medium">Simulated Outcome (Test Control):</span>
                      <div className="flex gap-1.5">
                        <button
                          type="button"
                          onClick={() => setSimulatedOutcome("successful")}
                          className={`px-2.5 py-1 rounded-lg font-medium ${
                            simulatedOutcome === "successful"
                              ? "bg-[#2D6638] text-white"
                              : "bg-white text-[#5A554D] border border-[#E8E5DC]"
                          }`}
                        >
                          Success
                        </button>
                        <button
                          type="button"
                          onClick={() => setSimulatedOutcome("failed")}
                          className={`px-2.5 py-1 rounded-lg font-medium ${
                            simulatedOutcome === "failed"
                              ? "bg-[#A82A2A] text-white"
                              : "bg-white text-[#5A554D] border border-[#E8E5DC]"
                          }`}
                        >
                          Fail
                        </button>
                      </div>
                    </div>

                    <div className="flex flex-wrap gap-2">
                      {!isModel3 && (
                        <button
                          type="button"
                          onClick={() => setBookingStep("summary")}
                          className="px-3.5 py-2.5 rounded-full border border-[#E8E5DC] text-xs font-medium text-[#6B665E] hover:bg-[#F4F2EC]"
                        >
                          ← Back
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => executeEventBooking("cancel_payment")}
                        className="px-3.5 py-2.5 rounded-full border border-[#E8E5DC] text-xs font-medium text-[#A82A2A] hover:bg-[#FDF2F2]"
                      >
                        Cancel Payment
                      </button>
                      <button
                        type="button"
                        disabled={isSubmitting}
                        onClick={() => executeEventBooking("confirm_payment")}
                        className="flex-1 py-2.5 px-5 rounded-full bg-[#191817] text-white hover:bg-[#C85A32] font-medium text-xs transition-all disabled:opacity-50"
                      >
                        Confirm Payment · ₹
                        {isModel3
                          ? voluntaryDonation
                          : ticketCount *
                            parseInt(
                              payload.data.seats?.priceLabel?.replace(/\D/g, "") || "450",
                              10
                            )}
                      </button>
                    </div>
                  </div>
                )}

                {bookingStep === "processing" && (
                  <div className="py-8 text-center space-y-2">
                    <div className="text-sm font-semibold text-[#191817]">
                      Processing Simulated Payment ({paymentState})...
                    </div>
                    <p className="text-xs text-[#6B665E]">
                      Verifying transaction with backend before issuing digital pass.
                    </p>
                  </div>
                )}
              </>
            )}

            {payload.type === "venue" && (
              <>
                <h3 className="font-editorial text-2xl font-bold text-[#191817] mb-1">
                  Request {payload.data.name}
                </h3>
                <p className="text-sm text-[#6B665E] mb-4">
                  {payload.data.venueType} · {payload.data.location?.neighborhood},{" "}
                  {payload.data.location?.city}
                </p>

                <div className="bg-[#F4F2EC] p-3.5 rounded-2xl border border-[#E8E5DC] text-xs text-[#5A554D] space-y-1.5 mb-5">
                  <div className="flex items-center gap-2">
                    <BuildingIcon size={14} className="text-[#C85A32]" />
                    <span>Capacity: {payload.data.capacity?.formatted || "80 guests"}</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="font-medium text-[#191817]">Host Policy:</span>
                    <span>{payload.data.host?.policy || "Standard cultural booking"}</span>
                  </div>
                </div>

                {bookingStep === "attendees" && (
                <form onSubmit={handleSubmit} className="space-y-4">
                  <div>
                    <label className="block text-xs font-medium text-[#191817] mb-1.5">
                      Performance Art Form / Set Type
                    </label>
                    <input
                      type="text"
                      value={performerGenre}
                      onChange={(e) => setPerformerGenre(e.target.value)}
                      className="w-full px-3 py-2 text-xs rounded-xl bg-white border border-[#E8E5DC] focus:outline-none focus:border-[#C85A32] text-[#191817]"
                    />
                  </div>

                  <div>
                    <label className="block text-xs font-medium text-[#191817] mb-1.5">
                      Proposed Date
                    </label>
                    <input
                      type="date"
                      value={requestedDate}
                      onChange={(e) => setRequestedDate(e.target.value)}
                      className="w-full px-3 py-2 text-xs rounded-xl bg-white border border-[#E8E5DC] focus:outline-none focus:border-[#C85A32] text-[#191817]"
                    />
                  </div>

                  <div>
                    <label className="block text-xs font-medium text-[#191817] mb-1.5">
                      Rider Notes & Technical Requirements
                    </label>
                    <textarea
                      rows={2}
                      value={riderNote}
                      onChange={(e) => setRiderNote(e.target.value)}
                      className="w-full px-3 py-2 text-xs rounded-xl bg-white border border-[#E8E5DC] focus:outline-none focus:border-[#C85A32] text-[#191817]"
                    />
                  </div>

                  <button
                    type="submit"
                    disabled={isSubmitting}
                    className="w-full py-3 px-5 rounded-full bg-[#191817] text-white hover:bg-[#2D2A26] font-medium text-sm transition-all disabled:opacity-50"
                  >
                    {isSubmitting ? "Submitting Pitch..." : "Submit Stage Pitch →"}
                  </button>
                </form>
                )}
              </>
            )}

            {payload.type === "cause" && (
              <>
                <h3 className="font-editorial text-2xl font-bold text-[#191817] mb-1">
                  Support {payload.data.title}
                </h3>
                <p className="text-sm text-[#6B665E] mb-4">
                  Organized by <span className="text-[#191817] font-medium">{payload.data.organizer?.name}</span>
                </p>

                <div className="bg-[#F4F2EC] p-3.5 rounded-2xl border border-[#E8E5DC] text-xs text-[#5A554D] space-y-1.5 mb-5">
                  <div className="flex justify-between items-center text-xs">
                    <span>Current Impact Pool</span>
                    <span className="font-semibold text-[#191817]">
                      {payload.data.currency || "₹"}
                      {payload.data.currentAmount?.toLocaleString()} / {payload.data.currency || "₹"}
                      {payload.data.targetAmount?.toLocaleString()}
                    </span>
                  </div>
                  <div className="w-full bg-[#E8E5DC] rounded-full h-1.5 overflow-hidden">
                    <div
                      className="bg-[#C85A32] h-full rounded-full"
                      style={{
                        width: `${Math.min(
                          100,
                          ((payload.data.currentAmount || 0) / (payload.data.targetAmount || 1)) * 100
                        )}%`,
                      }}
                    />
                  </div>
                </div>

                {bookingStep === "attendees" && (
                <form onSubmit={handleSubmit} className="space-y-4">
                  <div>
                    <label className="block text-xs font-medium text-[#191817] mb-1.5">
                      Select Contribution Amount
                    </label>
                    <div className="grid grid-cols-3 gap-2">
                      {[250, 500, 1000, 2500, 5000].map((amt) => (
                        <button
                          key={amt}
                          type="button"
                          onClick={() => setContributionAmount(amt)}
                          className={`py-2 text-xs rounded-xl font-mono font-medium border transition-all ${
                            contributionAmount === amt
                              ? "bg-[#C85A32] text-white border-[#C85A32]"
                              : "bg-white text-[#191817] border-[#E8E5DC] hover:border-[#D5D1C6]"
                          }`}
                        >
                          ₹{amt}
                        </button>
                      ))}
                    </div>
                  </div>

                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <label className="block text-xs font-medium text-[#191817] mb-1.5">
                        Contributor Name
                      </label>
                      <input
                        type="text"
                        required
                        value={purchaserName}
                        onChange={(e) => setPurchaserName(e.target.value)}
                        className="w-full px-3 py-2 text-xs rounded-xl bg-white border border-[#E8E5DC] focus:outline-none focus:border-[#C85A32] text-[#191817]"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-medium text-[#191817] mb-1.5">
                        Email Address
                      </label>
                      <input
                        type="email"
                        required
                        value={purchaserEmail}
                        onChange={(e) => setPurchaserEmail(e.target.value)}
                        className="w-full px-3 py-2 text-xs rounded-xl bg-white border border-[#E8E5DC] focus:outline-none focus:border-[#C85A32] text-[#191817]"
                      />
                    </div>
                  </div>

                  <button
                    type="submit"
                    disabled={isSubmitting}
                    className="w-full py-3 px-5 rounded-full bg-[#2D6638] text-white hover:bg-[#23522C] font-medium text-sm transition-all shadow-sm disabled:opacity-50"
                  >
                    {isSubmitting
                      ? "Recording Contribution..."
                      : `Confirm Direct Contribution of ₹${contributionAmount}`}
                  </button>
                </form>
                )}
              </>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
