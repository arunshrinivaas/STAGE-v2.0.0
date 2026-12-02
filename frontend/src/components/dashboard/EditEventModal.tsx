"use client";

import React, { useState, useEffect } from "react";
import { createPortal } from "react-dom";
import {
  XIcon,
  CalendarIcon,
  ClockIcon,
  MapPinIcon,
  TicketIcon,
  ShieldCheckIcon,
  SparklesIcon,
} from "@/components/ui/Icons";
import { Badge } from "@/components/ui/Badge";
import { EventModelBadge } from "@/components/ui/EventModelBadge";
import { PerformanceEvent, EventUpdatePayload } from "@/types";
import { api } from "@/services/api";
import { useStageStore } from "@/context/StageStoreContext";

interface EditEventModalProps {
  event: PerformanceEvent | null;
  isOpen: boolean;
  onClose: () => void;
  onSuccess?: (updatedEvent: PerformanceEvent) => void;
  onCancelEvent?: (event: PerformanceEvent) => void;
}

export function EditEventModal({
  event,
  isOpen,
  onClose,
  onSuccess,
  onCancelEvent,
}: EditEventModalProps) {
  const { venues } = useStageStore();
  const [mounted, setMounted] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successInfo, setSuccessInfo] = useState<{
    message: string;
    changeType?: string;
  } | null>(null);

  // Form Fields
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [subGenre, setSubGenre] = useState("");
  const [date, setDate] = useState("");
  const [time, setTime] = useState("");
  const [venueName, setVenueName] = useState("");
  const [totalSeats, setTotalSeats] = useState(100);
  const [attendanceMode, setAttendanceMode] = useState<"" | "seated" | "standing" | "mixed">("");
  const [seatedAttendance, setSeatedAttendance] = useState<number>(50);
  const [standingAttendance, setStandingAttendance] = useState<number>(50);
  const [mixedCapacityLimit, setMixedCapacityLimit] = useState<number>(100);
  const [priceLabel, setPriceLabel] = useState("");
  const [seatStatus, setSeatStatus] = useState<"available" | "limited" | "sold_out">("available");

  // Model 1 Revenue Allocations (Default 70% Cause / 15% Performer / 15% Venue)
  const [causePercentage, setCausePercentage] = useState(70);
  const [performerPercentage, setPerformerPercentage] = useState(15);
  const [venuePercentage, setVenuePercentage] = useState(15);

  useEffect(() => {
    setMounted(true);
  }, []);

  useEffect(() => {
    if (event) {
      setTitle(event.title || "");
      setDescription(event.description || "");
      setSubGenre(event.subGenre || "");
      setDate(event.date || "");
      setTime(event.time || "");
      setVenueName(event.location?.venueName || "");
      setTotalSeats(event.seats?.total || 100);
      setAttendanceMode(event.attendanceMode || "");
      setSeatedAttendance(event.seatedAttendance ?? Math.min(50, event.seats?.total || 50));
      setStandingAttendance(
        event.standingAttendance ?? Math.max(0, (event.seats?.total || 100) - (event.seatedAttendance ?? Math.min(50, event.seats?.total || 50)))
      );
      setMixedCapacityLimit(event.mixedCapacityLimit ?? (event.seats?.total || 100));
      setPriceLabel(event.seats?.priceLabel || "Free Entry");
      const validSeatStatus: "available" | "limited" | "sold_out" =
        event.seats?.status === "limited"
          ? "limited"
          : event.seats?.status === "sold_out"
          ? "sold_out"
          : "available";
      setSeatStatus(validSeatStatus);

      setCausePercentage(event.causePercentage ?? 70);
      setPerformerPercentage(event.performerPercentage ?? 15);
      setVenuePercentage(event.venuePercentage ?? 15);

      setErrorMsg(null);
      setSuccessInfo(null);
    }
  }, [event]);

  if (!mounted || !isOpen || !event) return null;

  const isModel1 =
    event.eventModel === "model_1_commercial" ||
    event.event_model === "model_1_commercial";

  const totalAllocation = causePercentage + performerPercentage + venuePercentage;
  const isAllocationValid =
    !isModel1 ||
    (Math.abs(totalAllocation - 100) < 0.01 &&
      causePercentage > performerPercentage &&
      causePercentage > venuePercentage);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSuccessInfo(null);

    if (isModel1 && !isAllocationValid) {
      setErrorMsg(
        "Model 1 allocation must total exactly 100%, and Cause % must be strictly greater than Performer % and Venue %."
      );
      return;
    }

    const matchedVenue = venues.find((v) => v.name === venueName || v.name === event.location?.venueName);
    if (attendanceMode === "seated" && matchedVenue?.capacity?.seated != null && Number(totalSeats) > matchedVenue.capacity.seated) {
      setErrorMsg(`Seated capacity exceeded: total capacity (${totalSeats}) exceeds venue '${matchedVenue.name}' seated limit (${matchedVenue.capacity.seated}).`);
      return;
    }
    if (attendanceMode === "standing" && matchedVenue?.capacity?.standing != null && Number(totalSeats) > matchedVenue.capacity.standing) {
      setErrorMsg(`Standing capacity exceeded: total capacity (${totalSeats}) exceeds venue '${matchedVenue.name}' standing limit (${matchedVenue.capacity.standing}).`);
      return;
    }
    if (attendanceMode === "mixed") {
      if (seatedAttendance + standingAttendance !== Number(totalSeats)) {
        setErrorMsg(`Mixed attendance split (${seatedAttendance} seated + ${standingAttendance} standing) must equal total capacity (${totalSeats}).`);
        return;
      }
      if (matchedVenue?.capacity?.seated != null && seatedAttendance > matchedVenue.capacity.seated) {
        setErrorMsg(`Seated portion (${seatedAttendance}) exceeds venue seated limit (${matchedVenue.capacity.seated}).`);
        return;
      }
      if (matchedVenue?.capacity?.standing != null && mixedCapacityLimit > matchedVenue.capacity.standing) {
        setErrorMsg(`Mixed capacity limit (${mixedCapacityLimit}) cannot exceed venue standing limit (${matchedVenue.capacity.standing}).`);
        return;
      }
      if (Number(totalSeats) > mixedCapacityLimit) {
        setErrorMsg(`Total mixed attendance (${totalSeats}) exceeds mixed capacity limit (${mixedCapacityLimit}).`);
        return;
      }
    }

    setIsSubmitting(true);
    try {
      const payload: EventUpdatePayload = {
        title,
        description,
        sub_genre: subGenre,
        date,
        time,
        venue_name: venueName,
        total_seats: Number(totalSeats),
        price_label: priceLabel,
        seat_status: seatStatus,
      };

      if (attendanceMode) {
        payload.attendance_mode = attendanceMode;
        if (attendanceMode === "mixed") {
          payload.seated_attendance = Number(seatedAttendance);
          payload.standing_attendance = Number(standingAttendance);
          payload.mixed_capacity_limit = Number(mixedCapacityLimit);
        }
      }

      // Model 1 allocations are platform-governed; preserve existing allocation fields during normal metadata edits.

      const updatedEvent = await api.updateEvent(event.id, payload);
      setSuccessInfo({
        message: "Event updated successfully",
      });

      if (onSuccess && updatedEvent) {
        onSuccess(updatedEvent);
      }

      setTimeout(() => {
        onClose();
      }, 1400);
    } catch (err: any) {
      setErrorMsg(err.message || "Failed to update event. Please check permissions.");
    } finally {
      setIsSubmitting(false);
    }
  };

  return createPortal(
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm animate-fade-in overflow-y-auto">
      <div className="bg-[#12131A] border border-white/10 rounded-2xl w-full max-w-2xl max-h-[90vh] overflow-hidden flex flex-col shadow-2xl my-8">
        {/* Header */}
        <div className="px-6 py-5 border-b border-white/10 flex items-center justify-between bg-white/[0.02]">
          <div className="flex items-center gap-3">
            <EventModelBadge
              model={event.eventModel || event.event_model}
            />
            <div>
              <h2 className="text-lg font-bold text-white">Edit Showcase Listing</h2>
              <p className="text-xs text-white/50">ID: {event.id}</p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-2 text-white/50 hover:text-white hover:bg-white/5 rounded-lg transition-colors"
          >
            <XIcon className="w-5 h-5" />
          </button>
        </div>

        {/* Form Body */}
        <form onSubmit={handleSubmit} className="overflow-y-auto p-6 space-y-6 flex-1">
          {errorMsg && (
            <div className="p-3 bg-red-500/10 border border-red-500/20 rounded-xl text-red-400 text-sm">
              {errorMsg}
            </div>
          )}

          {successInfo && (
            <div className="p-3 bg-emerald-500/10 border border-emerald-500/20 rounded-xl text-emerald-400 text-sm flex items-center justify-between">
              <span>{successInfo.message}</span>
              {successInfo.changeType && (
                <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-emerald-500/20 border border-emerald-500/30 uppercase">
                  {successInfo.changeType} change
                </span>
              )}
            </div>
          )}

          {/* Core Info */}
          <div className="space-y-4">
            <div>
              <label className="block text-xs font-semibold text-white/70 uppercase tracking-wider mb-2">
                Event Title *
              </label>
              <input
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                required
                className="w-full px-4 py-2.5 bg-white/5 border border-white/10 rounded-xl text-white text-sm focus:outline-none focus:border-amber-400/50"
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-semibold text-white/70 uppercase tracking-wider mb-2">
                  Sub-Genre
                </label>
                <input
                  type="text"
                  value={subGenre}
                  onChange={(e) => setSubGenre(e.target.value)}
                  className="w-full px-4 py-2.5 bg-white/5 border border-white/10 rounded-xl text-white text-sm focus:outline-none focus:border-amber-400/50"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-white/70 uppercase tracking-wider mb-2">
                  Venue Name *
                </label>
                <input
                  type="text"
                  value={venueName}
                  onChange={(e) => setVenueName(e.target.value)}
                  required
                  className="w-full px-4 py-2.5 bg-white/5 border border-white/10 rounded-xl text-white text-sm focus:outline-none focus:border-amber-400/50"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-semibold text-white/70 uppercase tracking-wider mb-2">
                  Event Date (YYYY-MM-DD) *
                </label>
                <input
                  type="date"
                  value={date}
                  onChange={(e) => setDate(e.target.value)}
                  required
                  className="w-full px-4 py-2.5 bg-white/5 border border-white/10 rounded-xl text-white text-sm focus:outline-none focus:border-amber-400/50"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-white/70 uppercase tracking-wider mb-2">
                  Event Time *
                </label>
                <input
                  type="text"
                  value={time}
                  onChange={(e) => setTime(e.target.value)}
                  placeholder="e.g. 7:30 PM"
                  required
                  className="w-full px-4 py-2.5 bg-white/5 border border-white/10 rounded-xl text-white text-sm focus:outline-none focus:border-amber-400/50"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div>
                <label className="block text-xs font-semibold text-white/70 uppercase tracking-wider mb-2">
                  Capacity (Seats) *
                </label>
                <input
                  type="number"
                  min="1"
                  value={totalSeats}
                  onChange={(e) => setTotalSeats(Number(e.target.value))}
                  required
                  className="w-full px-4 py-2.5 bg-white/5 border border-white/10 rounded-xl text-white text-sm focus:outline-none focus:border-amber-400/50"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-white/70 uppercase tracking-wider mb-2">
                  Price / Entry Label *
                </label>
                <input
                  type="text"
                  value={priceLabel}
                  onChange={(e) => setPriceLabel(e.target.value)}
                  required
                  className="w-full px-4 py-2.5 bg-white/5 border border-white/10 rounded-xl text-white text-sm focus:outline-none focus:border-amber-400/50"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-white/70 uppercase tracking-wider mb-2">
                  Seat Status
                </label>
                <select
                  value={seatStatus}
                  onChange={(e) => setSeatStatus(e.target.value as any)}
                  className="w-full px-4 py-2.5 bg-[#1A1B23] border border-white/10 rounded-xl text-white text-sm focus:outline-none focus:border-amber-400/50"
                >
                  <option value="available">Available</option>
                  <option value="limited">Limited Seats</option>
                  <option value="sold_out">Sold Out</option>
                </select>
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-white/70 uppercase tracking-wider mb-2">
                Attendance Mode (Seating Configuration)
              </label>
              <select
                value={attendanceMode}
                onChange={(e) => setAttendanceMode(e.target.value as "" | "seated" | "standing" | "mixed")}
                className="w-full px-4 py-2.5 bg-[#1A1B23] border border-white/10 rounded-xl text-white text-sm focus:outline-none focus:border-amber-400/50"
              >
                <option value="">Unspecified (Requires selection before municipal submission)</option>
                <option value="seated">Seated</option>
                <option value="standing">Standing</option>
                <option value="mixed">Mixed (explicit seated + standing split)</option>
              </select>
              {attendanceMode === "mixed" && (
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 mt-3 p-3 rounded-xl bg-white/5 border border-white/10">
                  <div>
                    <label className="block text-[11px] text-white/60 mb-1">Seated Count</label>
                    <input
                      type="number"
                      min={0}
                      value={seatedAttendance}
                      onChange={(e) => setSeatedAttendance(Math.max(0, Number(e.target.value)))}
                      className="w-full px-3 py-1.5 bg-white/5 border border-white/10 rounded-lg text-white text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] text-white/60 mb-1">Standing Count</label>
                    <input
                      type="number"
                      min={0}
                      value={standingAttendance}
                      onChange={(e) => setStandingAttendance(Math.max(0, Number(e.target.value)))}
                      className="w-full px-3 py-1.5 bg-white/5 border border-white/10 rounded-lg text-white text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] text-white/60 mb-1">Mixed Cap Limit</label>
                    <input
                      type="number"
                      min={1}
                      value={mixedCapacityLimit}
                      onChange={(e) => setMixedCapacityLimit(Math.max(1, Number(e.target.value)))}
                      className="w-full px-3 py-1.5 bg-white/5 border border-white/10 rounded-lg text-white text-sm"
                    />
                  </div>
                </div>
              )}
            </div>

            <div>
              <label className="block text-xs font-semibold text-white/70 uppercase tracking-wider mb-2">
                Showcase Description
              </label>
              <textarea
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                rows={3}
                className="w-full px-4 py-2.5 bg-white/5 border border-white/10 rounded-xl text-white text-sm focus:outline-none focus:border-amber-400/50 resize-none"
              />
            </div>
          </div>

          {/* Model 1 Revenue Allocations (Read-Only Authoritative Record) */}
          {isModel1 && (
            <div className="p-4 bg-white/[0.02] border border-white/10 rounded-xl space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold uppercase tracking-wider text-amber-400">
                  Model 1 Financial Allocations (Read-Only)
                </span>
                <span
                  className={`text-xs font-mono font-bold ${
                    event.allocation_complete !== false && isAllocationValid ? "text-emerald-400" : "text-red-400"
                  }`}
                >
                  {event.allocation_complete === false
                    ? "Incomplete Legacy Allocation"
                    : `Total: ${totalAllocation}%`}
                </span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
                <div className="px-3 py-2 bg-white/5 border border-white/10 rounded-lg text-white">
                  <div className="text-[11px] text-white/60">Cause Allocation</div>
                  <div className="font-mono font-bold">{event.causePercentage ?? "Not configured"}%</div>
                </div>
                <div className="px-3 py-2 bg-white/5 border border-white/10 rounded-lg text-white">
                  <div className="text-[11px] text-white/60">Performer Allocation</div>
                  <div className="font-mono font-bold">{event.performerPercentage ?? "Not configured"}%</div>
                </div>
                <div className="px-3 py-2 bg-white/5 border border-white/10 rounded-lg text-white">
                  <div className="text-[11px] text-white/60">Venue Allocation</div>
                  <div className="font-mono font-bold">{event.venuePercentage ?? "Not configured"}%</div>
                </div>
              </div>

              {event.allocation_complete === false &&
                (event.status === "unpublished" || event.status === "draft") && (
                  <button
                    type="button"
                    onClick={async () => {
                      setIsSubmitting(true);
                      try {
                        const updated = await api.applyStandardAllocation(event.id);
                        if (onSuccess) onSuccess(updated);
                        onClose();
                      } catch (err: any) {
                        setErrorMsg(err.message || "Failed to apply standard 70/15/15 rule.");
                      } finally {
                        setIsSubmitting(false);
                      }
                    }}
                    className="px-3 py-2 rounded-lg bg-amber-500/20 border border-amber-400/40 text-amber-200 text-xs font-semibold hover:bg-amber-500/30"
                  >
                    Apply Standard 70/15/15 Rule (Unpublished Only)
                  </button>
                )}
              <p className="text-[11px] text-white/40">
                Rule: Cause allocation must be strictly greater than performer and venue allocations individually.
              </p>
            </div>
          )}

          {/* Notice on Notifications */}
          <div className="p-3 bg-blue-500/10 border border-blue-500/20 rounded-xl text-xs text-blue-300">
            <strong>Change Notification:</strong> Schedule and venue changes are classified as Critical and automatically notify all confirmed performers, venue hosts, and booked passholders.
          </div>

          {/* Footer Actions */}
          <div className="pt-2 flex items-center justify-between gap-3 border-t border-white/10">
            {event && onCancelEvent && event.status !== "cancelled" ? (
              <button
                type="button"
                onClick={() => {
                  onClose();
                  onCancelEvent(event);
                }}
                disabled={isSubmitting}
                className="px-4 py-2 rounded-xl text-red-400 hover:text-red-300 hover:bg-red-500/10 text-sm font-medium transition-colors"
              >
                Cancel Showcase
              </button>
            ) : (
              <div />
            )}
            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={onClose}
                disabled={isSubmitting}
                className="px-4 py-2 rounded-xl text-white/60 hover:text-white hover:bg-white/5 text-sm transition-colors"
              >
                Close
              </button>
              <button
                type="submit"
                disabled={isSubmitting || (isModel1 && !isAllocationValid)}
                className="px-5 py-2 rounded-xl bg-gradient-to-r from-amber-500 to-amber-600 hover:from-amber-400 hover:to-amber-500 text-black font-semibold text-sm transition-all shadow-lg shadow-amber-500/20 disabled:opacity-50"
              >
                {isSubmitting ? "Saving Changes..." : "Save Showcase Changes"}
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>,
    document.body
  );
}
