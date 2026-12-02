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
  ShieldCheckIcon,
} from "@/components/ui/Icons";
import { Badge } from "@/components/ui/Badge";
import { PerformanceEvent } from "@/types";
import { useStageStore } from "@/context/StageStoreContext";

interface CancelEventModalProps {
  event: PerformanceEvent | null;
  isOpen: boolean;
  onClose: () => void;
  onCancelled?: (updatedEvent: PerformanceEvent) => void;
}

const EVENT_REASON_PRESETS = [
  "Unforeseen scheduling or logistical conflict",
  "Artist illness / Performance unavailable",
  "Acoustic or technical stage incompatibility",
  "Severe weather or transport disruption",
  "Other operational reason",
];

export function CancelEventModal({
  event,
  isOpen,
  onClose,
  onCancelled,
}: CancelEventModalProps) {
  const { cancelEvent } = useStageStore();

  const [selectedPreset, setSelectedPreset] = useState(EVENT_REASON_PRESETS[0]);
  const [customReason, setCustomReason] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [cancelledResult, setCancelledResult] = useState<PerformanceEvent | null>(null);

  useEffect(() => {
    if (isOpen) {
      setSelectedPreset(EVENT_REASON_PRESETS[0]);
      setCustomReason("");
      setErrorMsg(null);
      setCancelledResult(null);
      setIsSubmitting(false);
    }
  }, [isOpen, event?.id]);

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !isSubmitting) onClose();
    };
    if (isOpen) {
      window.addEventListener("keydown", handleKeyDown);
    }
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, isSubmitting, onClose]);

  if (!isOpen || !event) return null;

  const bookedSeats = Math.max(0, event.seats.total - event.seats.available);

  const finalReason =
    selectedPreset === "Other operational reason" && customReason.trim()
      ? customReason.trim()
      : selectedPreset;

  const handleConfirmCancel = async () => {
    if (isSubmitting) return;
    setIsSubmitting(true);
    setErrorMsg(null);

    try {
      const result = await cancelEvent(event.id, finalReason);
      setCancelledResult(result);
      onCancelled?.(result);
    } catch (err: any) {
      let message = "Unable to process showcase cancellation. Please try again.";
      if (err?.status === 401) {
        message = "Your session has expired. Please sign in again.";
      } else if (err?.status === 403) {
        message = "Unauthorized: Only the event organiser or platform administrator can cancel this showcase.";
      } else if (err?.status === 404) {
        message = "Event not found or already deleted on the server.";
      } else if (err?.status === 409 || err?.status === 400) {
        message = err?.message || "Cannot cancel this showcase due to an active lifecycle conflict.";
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
                Showcase Cancelled
              </Badge>
              <h3 className="font-editorial text-2xl font-bold text-[#191817] pt-1">
                Event Cancellation Confirmed
              </h3>
              <p className="text-xs text-[#6B665E] max-w-sm mx-auto">
                &ldquo;{cancelledResult.title}&rdquo; is now permanently marked as cancelled.
              </p>
            </div>

            {/* Cascade Summary Card */}
            <div className="p-4 bg-white rounded-2xl border border-[#E8E5DC] text-left text-xs space-y-2.5">
              <div className="flex justify-between items-center pb-2 border-b border-[#F4F2EC]">
                <span className="text-[#8E897F] font-mono uppercase text-[10px]">Event Status</span>
                <span className="font-semibold text-red-600">Cancelled</span>
              </div>

              <div className="flex justify-between items-center pb-2 border-b border-[#F4F2EC]">
                <span className="text-[#8E897F] font-mono uppercase text-[10px]">Ticket Sales</span>
                <span className="font-semibold text-[#191817]">Permanently Closed</span>
              </div>

              <div className="flex justify-between items-center pb-2 border-b border-[#F4F2EC]">
                <span className="text-[#8E897F] font-mono uppercase text-[10px]">Pass Invalidation</span>
                <span className="font-semibold text-[#2D6638]">All Digital Passes Voided</span>
              </div>

              <div className="flex justify-between items-center pb-2 border-b border-[#F4F2EC]">
                <span className="text-[#8E897F] font-mono uppercase text-[10px]">Refund Processing</span>
                <span className="font-semibold text-[#191817]">
                  {bookedSeats > 0 ? "Automated Bulk Refunds Initiated" : "No Paid Passes to Refund"}
                </span>
              </div>

              <div className="p-2.5 rounded-xl bg-[#FAF4EB] text-[11px] text-[#854D0E] flex items-start gap-1.5">
                <ShieldCheckIcon size={14} className="shrink-0 mt-0.5 text-[#C85A32]" />
                <span>
                  High-priority cancellation notifications have been dispatched to the performer, venue host, and all booked attendees.
                </span>
              </div>
            </div>

            <button
              onClick={onClose}
              type="button"
              className="w-full py-3 px-5 rounded-full bg-[#191817] text-white hover:bg-[#2D2A26] font-medium text-sm transition-all shadow-xs"
            >
              Done & Return to Showcase Management
            </button>
          </div>
        ) : (
          /* CONFIRMATION FORM */
          <div className="space-y-5">
            <div>
              <div className="flex items-center gap-2 mb-1.5">
                <Badge variant="terracotta" size="sm">
                  Destructive Action
                </Badge>
                <span className="text-[11px] font-mono uppercase text-[#8E897F]">
                  ID: {event.id}
                </span>
              </div>

              <h2 className="font-editorial text-2xl font-bold text-[#191817]">
                Cancel Performance Showcase
              </h2>
              <p className="text-xs text-[#6B665E] mt-0.5">
                Cancelling this showcase triggers an immediate platform-wide cancellation cascade.
              </p>
            </div>

            {errorMsg && (
              <div className="p-3.5 rounded-xl bg-[#FDF0ED] border border-[#F8D2C9] text-[#C53030] text-xs flex items-start gap-2">
                <AlertCircleIcon size={16} className="shrink-0 mt-0.5" />
                <span className="leading-snug">{errorMsg}</span>
              </div>
            )}

            {/* Event Summary Card */}
            <div className="p-4 bg-white rounded-2xl border border-[#E8E5DC] space-y-2 text-xs">
              <div className="flex items-center justify-between">
                <h3 className="font-editorial text-base font-bold text-[#191817] truncate max-w-[280px]">
                  {event.title}
                </h3>
                <span className="text-[10px] font-mono uppercase bg-[#F4F2EC] px-2 py-0.5 rounded text-[#5A554D]">
                  {event.artForm}
                </span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-[#6B665E] pt-1">
                <div className="flex items-center gap-1.5">
                  <CalendarIcon size={12} className="text-[#C85A32]" />
                  <span>{event.date} · {event.time}</span>
                </div>
                <div className="flex items-center gap-1.5">
                  <MapPinIcon size={12} className="text-[#C85A32]" />
                  <span>{event.location.venueName}, {event.location.city}</span>
                </div>
                <div className="flex items-center gap-1.5">
                  <UsersIcon size={12} className="text-[#8E897F]" />
                  <span>Performer: {event.performer.name}</span>
                </div>
                <div className="flex items-center gap-1.5">
                  <TicketIcon size={12} className="text-[#8E897F]" />
                  <span>
                    Booked: <strong>{bookedSeats}</strong> / {event.seats.total} seats
                  </span>
                </div>
              </div>
            </div>

            {/* Cascade Warning Box */}
            <div className="p-4 rounded-2xl bg-[#FFFBEB] border border-[#FDE68A] text-xs text-[#92400E] space-y-1.5">
              <div className="flex items-center gap-1.5 font-bold text-[#78350F]">
                <AlertCircleIcon size={15} className="text-[#D97706]" />
                <span>Immediate Cascade Effects:</span>
              </div>
              <ul className="list-disc list-inside space-y-1 text-[11px] leading-relaxed text-[#78350F]">
                <li>
                  <strong>Event Status:</strong> Permanently updated to <em>Cancelled</em>; ticket sales immediately cease.
                </li>
                <li>
                  <strong>Digital Passes:</strong> All {bookedSeats} booked passes are voided and rejected at entrance scanners.
                </li>
                <li>
                  <strong>Automated Refunds:</strong> Simulated refunds are initiated for all paid attendee orders.
                </li>
                <li>
                  <strong>Stakeholder Alerts:</strong> High-priority notifications are delivered to performers, venue hosts, and attendees.
                </li>
              </ul>
            </div>

            {/* Reason Selector */}
            <div className="space-y-2">
              <label className="block text-xs font-mono uppercase text-[#6B665E] font-medium">
                Formal Cancellation Reason *
              </label>
              <select
                value={selectedPreset}
                onChange={(e) => setSelectedPreset(e.target.value)}
                disabled={isSubmitting}
                className="w-full px-3.5 py-2.5 rounded-xl border border-[#D5D1C6] bg-white text-xs text-[#191817] focus:outline-none focus:border-[#C85A32]"
              >
                {EVENT_REASON_PRESETS.map((preset) => (
                  <option key={preset} value={preset}>
                    {preset}
                  </option>
                ))}
              </select>

              {selectedPreset === "Other operational reason" && (
                <textarea
                  rows={2}
                  placeholder="Explain why this showcase is being cancelled..."
                  value={customReason}
                  onChange={(e) => setCustomReason(e.target.value)}
                  disabled={isSubmitting}
                  maxLength={300}
                  className="w-full px-3.5 py-2 rounded-xl border border-[#D5D1C6] bg-white text-xs text-[#191817] focus:outline-none focus:border-[#C85A32] mt-1.5 resize-none"
                />
              )}
            </div>

            {/* Action Buttons */}
            <div className="pt-2 flex flex-col-reverse sm:flex-row items-center justify-end gap-2.5 border-t border-[#E8E5DC]">
              <button
                type="button"
                onClick={onClose}
                disabled={isSubmitting}
                className="w-full sm:w-auto px-4 py-2.5 rounded-full border border-[#D5D1C6] text-xs font-medium text-[#6B665E] hover:text-[#191817] hover:bg-[#F4F2EC] transition-colors disabled:opacity-50"
              >
                Keep Showcase Active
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
                    <span>Cancelling Showcase...</span>
                  </>
                ) : (
                  <span>Confirm Event Cancellation</span>
                )}
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
