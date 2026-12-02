"use client";

import React, { useState, useEffect } from "react";
import {
  XIcon,
  CheckIcon,
  AlertCircleIcon,
  CalendarIcon,
  MapPinIcon,
  UsersIcon,
  TicketIcon,
  HeartIcon,
  ShieldCheckIcon,
} from "@/components/ui/Icons";
import { Badge } from "@/components/ui/Badge";
import { AudienceBooking } from "@/types";
import { useStageStore } from "@/context/StageStoreContext";

interface CancelBookingModalProps {
  booking: AudienceBooking | null;
  isOpen: boolean;
  onClose: () => void;
  onCancelled?: (updatedBooking: AudienceBooking) => void;
}

const REASON_PRESETS = [
  "Schedule conflict / Change of plans",
  "Health / Personal emergency",
  "Booked incorrect date or event by mistake",
  "Transportation / Travel issues",
  "Other reason",
];

export function CancelBookingModal({
  booking,
  isOpen,
  onClose,
  onCancelled,
}: CancelBookingModalProps) {
  const { cancelBooking } = useStageStore();

  const [selectedPreset, setSelectedPreset] = useState(REASON_PRESETS[0]);
  const [customReason, setCustomReason] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [cancelledResult, setCancelledResult] = useState<AudienceBooking | null>(null);

  useEffect(() => {
    if (isOpen) {
      setSelectedPreset(REASON_PRESETS[0]);
      setCustomReason("");
      setErrorMsg(null);
      setCancelledResult(null);
      setIsSubmitting(false);
    }
  }, [isOpen, booking?.id]);

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !isSubmitting) onClose();
    };
    if (isOpen) {
      window.addEventListener("keydown", handleKeyDown);
    }
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, isSubmitting, onClose]);

  if (!isOpen || !booking) return null;

  const isPaid = booking.totalPaid > 0;
  const isModel3 =
    booking.bookingType === "free_rsvp" &&
    booking.causeContributionAmount != null &&
    booking.causeContributionAmount > 0;

  const finalReason =
    selectedPreset === "Other reason" && customReason.trim()
      ? customReason.trim()
      : selectedPreset;

  const handleConfirmCancel = async () => {
    if (isSubmitting) return;
    setIsSubmitting(true);
    setErrorMsg(null);

    try {
      const result = await cancelBooking(booking.id, finalReason);
      setCancelledResult(result);
      onCancelled?.(result);
    } catch (err: any) {
      let message = "Unable to process booking cancellation. Please try again.";
      if (err?.status === 401) {
        message = "Your session has expired. Please sign in again to cancel this booking.";
      } else if (err?.status === 403) {
        message = "Unauthorized: You do not have permission to cancel this booking order.";
      } else if (err?.status === 404) {
        message = "Booking not found or already deleted on the server.";
      } else if (err?.status === 409 || err?.status === 400) {
        message = err?.message || "Cannot cancel this booking due to an active lifecycle conflict.";
      } else if (err?.message) {
        message = err.message;
      }
      setErrorMsg(message);
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-6 overflow-y-auto animate-in fade-in duration-200">
      {/* Backdrop */}
      <div
        className="fixed inset-0 bg-[#191817]/65 backdrop-blur-xs transition-opacity"
        onClick={() => {
          if (!isSubmitting) onClose();
        }}
      />

      {/* Modal Dialog */}
      <div className="relative w-full max-w-lg bg-[#FAFAF7] rounded-3xl border border-[#E8E5DC] shadow-2xl p-6 sm:p-8 z-10 my-8 text-[#191817] overflow-hidden">
        {/* Close Button */}
        <button
          onClick={onClose}
          disabled={isSubmitting}
          className="absolute top-5 right-5 p-2 rounded-full text-[#6B665E] hover:text-[#191817] hover:bg-[#F4F2EC] transition-colors disabled:opacity-40"
          aria-label="Close dialog"
        >
          <XIcon size={18} />
        </button>

        {cancelledResult ? (
          /* SUCCESS STATE */
          <div className="text-center py-4 space-y-4">
            <div className="w-14 h-14 mx-auto rounded-full bg-[#EDF5ED] text-[#2D6638] flex items-center justify-center shadow-xs">
              <CheckIcon size={28} />
            </div>

            <div className="space-y-1">
              <Badge variant="status" size="sm">
                Cancellation Confirmed
              </Badge>
              <h3 className="font-editorial text-2xl font-bold text-[#191817] pt-1">
                Booking Successfully Cancelled
              </h3>
              <p className="text-xs text-[#6B665E] max-w-sm mx-auto">
                Order <strong className="font-mono text-[#191817]">{cancelledResult.bookingCode}</strong> has been cancelled and associated digital passes voided.
              </p>
            </div>

            {/* Outcome Details Card */}
            <div className="p-4 bg-white rounded-2xl border border-[#E8E5DC] text-left text-xs space-y-2.5">
              <div className="flex justify-between items-center pb-2 border-b border-[#F4F2EC]">
                <span className="text-[#8E897F] font-mono uppercase text-[10px]">Showcase</span>
                <span className="font-semibold text-[#191817] truncate max-w-[240px]">
                  {cancelledResult.eventTitle}
                </span>
              </div>

              <div className="flex justify-between items-center pb-2 border-b border-[#F4F2EC]">
                <span className="text-[#8E897F] font-mono uppercase text-[10px]">Passes Released</span>
                <span className="font-semibold text-[#191817]">
                  {cancelledResult.ticketCount} {cancelledResult.ticketCount === 1 ? "seat" : "seats"}
                </span>
              </div>

              <div className="flex justify-between items-center pb-2 border-b border-[#F4F2EC]">
                <span className="text-[#8E897F] font-mono uppercase text-[10px]">Refund State</span>
                <span className="font-semibold text-[#2D6638]">
                  {cancelledResult.refundStatus === "completed"
                    ? `Completed (₹${(cancelledResult.refundAmount ?? cancelledResult.totalPaid).toLocaleString()})`
                    : cancelledResult.refundStatus === "pending"
                    ? `Pending (₹${(cancelledResult.refundAmount ?? cancelledResult.totalPaid).toLocaleString()})`
                    : "Not Applicable (Free Entry)"}
                </span>
              </div>

              {cancelledResult.refundStatus === "completed" && (
                <div className="p-2.5 rounded-xl bg-[#FAF4EB] text-[11px] text-[#854D0E] flex items-center gap-1.5">
                  <ShieldCheckIcon size={14} className="shrink-0 text-[#C85A32]" />
                  <span>
                    Simulated refund of ₹{(cancelledResult.refundAmount ?? cancelledResult.totalPaid).toLocaleString()} recorded in demonstration ledger.
                  </span>
                </div>
              )}

              <div className="flex justify-between items-center text-[11px] text-[#8E897F] pt-1">
                <span>Pass Status</span>
                <span className="font-mono font-medium text-red-600">Voided / Invalid for Entry</span>
              </div>
            </div>

            <button
              onClick={onClose}
              type="button"
              className="w-full py-3 px-5 rounded-full bg-[#191817] text-white hover:bg-[#2D2A26] font-medium text-sm transition-all shadow-xs"
            >
              Done & Return to Bookings
            </button>
          </div>
        ) : (
          /* CONFIRMATION FORM */
          <div className="space-y-5">
            <div>
              <div className="flex items-center gap-2 mb-1.5">
                <span className="text-[11px] font-mono uppercase text-[#C85A32] font-semibold">
                  Order: {booking.bookingCode}
                </span>
                <Badge variant="outline" size="sm">
                  {booking.bookingType === "free_rsvp" ? "Free RSVP" : "Paid Pass"}
                </Badge>
              </div>

              <h2 className="font-editorial text-2xl font-bold text-[#191817]">
                Cancel Booking Reservation
              </h2>
              <p className="text-xs text-[#6B665E] mt-0.5">
                Please review the cancellation details and release policy before confirming.
              </p>
            </div>

            {errorMsg && (
              <div className="p-3.5 rounded-xl bg-[#FDF0ED] border border-[#F8D2C9] text-[#C53030] text-xs flex items-start gap-2">
                <AlertCircleIcon size={16} className="shrink-0 mt-0.5" />
                <span className="leading-snug">{errorMsg}</span>
              </div>
            )}

            {/* Booking Details Card */}
            <div className="p-4 bg-white rounded-2xl border border-[#E8E5DC] space-y-2 text-xs">
              <h3 className="font-editorial text-base font-bold text-[#191817]">
                {booking.eventTitle}
              </h3>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-[#6B665E] pt-1">
                <div className="flex items-center gap-1.5">
                  <CalendarIcon size={12} className="text-[#C85A32]" />
                  <span>{booking.eventDate} · {booking.eventTime}</span>
                </div>
                <div className="flex items-center gap-1.5">
                  <MapPinIcon size={12} className="text-[#C85A32]" />
                  <span>{booking.venueName}, {booking.city}</span>
                </div>
                <div className="flex items-center gap-1.5">
                  <UsersIcon size={12} className="text-[#8E897F]" />
                  <span>Attendee: {booking.attendeeName}</span>
                </div>
                <div className="flex items-center gap-1.5">
                  <TicketIcon size={12} className="text-[#8E897F]" />
                  <span>{booking.ticketCount} {booking.ticketCount === 1 ? "Admission Pass" : "Admission Passes"}</span>
                </div>
              </div>
            </div>

            {/* Financial & Policy Notice */}
            {isPaid ? (
              <div className="p-3.5 rounded-2xl bg-[#FAF4EB] border border-[#ECD9BA] text-xs text-[#854D0E] space-y-1">
                <div className="flex items-center gap-1.5 font-semibold text-[#191817]">
                  <ShieldCheckIcon size={14} className="text-[#C85A32]" />
                  <span>Refund Policy: ₹{booking.totalPaid.toLocaleString()} (Simulated)</span>
                </div>
                <p className="text-[11px] leading-relaxed text-[#713F12]">
                  A full simulated refund of <strong>₹{booking.totalPaid.toLocaleString()}</strong> will be processed to your original payment method. The reserved seats will immediately return to the event&apos;s available capacity pool.
                </p>
                {booking.linkedCauseName && (
                  <p className="text-[10px] text-[#A16207] italic pt-0.5">
                    Note: Transparent multi-party settlement allocations will be safely reversed in the platform audit ledger.
                  </p>
                )}
              </div>
            ) : isModel3 ? (
              <div className="p-3.5 rounded-2xl bg-[#FAF4EB] border border-[#ECD9BA] text-xs text-[#854D0E] space-y-1">
                <div className="flex items-center gap-1.5 font-semibold text-[#191817]">
                  <HeartIcon size={14} className="text-[#C85A32]" />
                  <span>Model 3 Community Pass & Donation Policy</span>
                </div>
                <p className="text-[11px] leading-relaxed text-[#713F12]">
                  Your free admission pass ({booking.ticketCount} seats) will be released. Voluntary contributions of <strong>₹{booking.causeContributionAmount}</strong> to {booking.linkedCauseName} are irrevocable endowment gifts and remain fully preserved for the cause beneficiary.
                </p>
              </div>
            ) : (
              <div className="p-3.5 rounded-2xl bg-[#F4F2EC] border border-[#E8E5DC] text-xs text-[#5A554D] space-y-1">
                <div className="flex items-center gap-1.5 font-semibold text-[#191817]">
                  <TicketIcon size={14} className="text-[#C85A32]" />
                  <span>Free RSVP Reservation</span>
                </div>
                <p className="text-[11px] leading-relaxed">
                  No payment was charged. Cancelling will immediately return your {booking.ticketCount} reserved seat(s) to the open admission capacity pool for other community members.
                </p>
              </div>
            )}

            {/* Cancellation Reason Selector */}
            <div className="space-y-2">
              <label className="block text-xs font-mono uppercase text-[#6B665E] font-medium">
                Reason for Cancellation
              </label>
              <select
                value={selectedPreset}
                onChange={(e) => setSelectedPreset(e.target.value)}
                disabled={isSubmitting}
                className="w-full px-3.5 py-2.5 rounded-xl border border-[#D5D1C6] bg-white text-xs text-[#191817] focus:outline-none focus:border-[#C85A32]"
              >
                {REASON_PRESETS.map((preset) => (
                  <option key={preset} value={preset}>
                    {preset}
                  </option>
                ))}
              </select>

              {selectedPreset === "Other reason" && (
                <input
                  type="text"
                  placeholder="Please specify reason (optional)"
                  value={customReason}
                  onChange={(e) => setCustomReason(e.target.value)}
                  disabled={isSubmitting}
                  maxLength={200}
                  className="w-full px-3.5 py-2 rounded-xl border border-[#D5D1C6] bg-white text-xs text-[#191817] focus:outline-none focus:border-[#C85A32] mt-1.5"
                />
              )}
            </div>

            {/* Warning Pill */}
            <div className="text-[11px] text-[#8E897F] flex items-center gap-1.5">
              <span className="w-1.5 h-1.5 rounded-full bg-red-500 shrink-0" />
              <span>Digital passes and entry QR codes will be permanently invalidated.</span>
            </div>

            {/* Action Buttons */}
            <div className="pt-2 flex flex-col-reverse sm:flex-row items-center justify-end gap-2.5 border-t border-[#E8E5DC]">
              <button
                type="button"
                onClick={onClose}
                disabled={isSubmitting}
                className="w-full sm:w-auto px-4 py-2.5 rounded-full border border-[#D5D1C6] text-xs font-medium text-[#6B665E] hover:text-[#191817] hover:bg-[#F4F2EC] transition-colors disabled:opacity-50"
              >
                Keep Booking
              </button>
              <button
                type="button"
                onClick={handleConfirmCancel}
                disabled={isSubmitting}
                className="w-full sm:w-auto px-5 py-2.5 rounded-full bg-[#C53030] hover:bg-[#9B2C2C] text-white text-xs font-semibold transition-all shadow-xs disabled:opacity-50 flex items-center justify-center gap-2"
              >
                {isSubmitting ? (
                  <>
                    <span className="w-3.5 h-3.5 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                    <span>Processing Cancellation...</span>
                  </>
                ) : (
                  <span>Confirm Cancellation</span>
                )}
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
