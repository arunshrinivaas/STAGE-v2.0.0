"use client";

import React from "react";
import Image from "next/image";
import {
  CalendarIcon,
  MapPinIcon,
  UsersIcon,
  HeartIcon,
  HeartFilledIcon,
  TicketIcon,
  CheckCircleIcon,
  ClockIcon,
} from "@/components/ui/Icons";
import { Badge } from "@/components/ui/Badge";
import { EventCardHeader } from "./EventCardHeader";
import { PerformanceEvent } from "@/types";

interface SharedEventCardProps {
  event: PerformanceEvent;
  onViewDetails?: (event: PerformanceEvent) => void;
  onEdit?: (event: PerformanceEvent) => void;
  onCancel?: (event: PerformanceEvent) => void;
  onViewHistory?: (event: PerformanceEvent) => void;
  onBook?: (event: PerformanceEvent) => void;
  isSaved?: boolean;
  onToggleSave?: (eventId: string) => void;
  userRole?: "organiser" | "performer" | "provider" | "audience" | "admin";
  className?: string;
}

export function SharedEventCard({
  event,
  onViewDetails,
  onEdit,
  onCancel,
  onViewHistory,
  onBook,
  isSaved = false,
  onToggleSave,
  userRole = "audience",
  className = "",
}: SharedEventCardProps) {
  const isCancelled =
    event.status === "cancelled" ||
    event.seatStatus === "cancelled" ||
    event.seat_status === "cancelled";
  const isSoldOut = event.seats.available <= 0 || isCancelled;
  const bookedSeats = Math.max(0, event.seats.total - event.seats.available);
  const fillPercentage = isCancelled
    ? 0
    : Math.min(100, Math.round((bookedSeats / Math.max(1, event.seats.total)) * 100));

  const canEdit =
    userRole === "admin" ||
    userRole === "organiser";

  return (
    <div
      onClick={() => onViewDetails?.(event)}
      className={`bg-white rounded-2xl border border-[#E8E5DC] overflow-hidden shadow-2xs hover:shadow-xs hover:border-[#C85A32]/60 transition-all flex flex-col justify-between cursor-pointer group ${className}`}
    >
      <div className="p-5 pb-0 space-y-3">
        {/* Standardized Header: Model Badge (Left) & Price (Right) */}
        <EventCardHeader
          model={event.eventModel || event.event_model}
          priceLabel={event.seats?.priceLabel}
          ticketingType={event.ticketingType || event.ticketing_type}
        />

        {/* Media Thumbnail */}
        <div className="relative aspect-[16/9] rounded-xl overflow-hidden bg-[#191817]">
          {event.imageUrl ? (
            <Image
              src={event.imageUrl}
              alt={event.title}
              fill
              className="object-cover group-hover:scale-102 transition-transform duration-300"
            />
          ) : (
            <div className="w-full h-full flex items-center justify-center bg-[#23211F] text-[#8E897F]">
              <TicketIcon size={32} />
            </div>
          )}
          <div className="absolute inset-0 bg-gradient-to-t from-black/60 via-transparent to-transparent" />

          {/* Subgenre Pill */}
          <div className="absolute top-2.5 left-2.5">
            <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-medium bg-black/60 text-white backdrop-blur-xs">
              {event.subGenre || event.artForm}
            </span>
          </div>

          {/* Wishlist toggle */}
          {onToggleSave && (
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                onToggleSave(event.id);
              }}
              className="absolute top-2.5 right-2.5 p-1.5 rounded-full bg-white/90 backdrop-blur-xs text-[#191817] hover:scale-110 transition-transform shadow-xs"
              aria-label={isSaved ? "Remove from favorites" : "Save to favorites"}
            >
              {isSaved ? <HeartFilledIcon size={14} /> : <HeartIcon size={14} />}
            </button>
          )}

          {/* Bottom Overlay Info */}
          <div className="absolute bottom-2.5 left-2.5 right-2.5 text-white flex items-center justify-between text-xs">
            <span className="font-medium text-[11px] truncate">{event.date} · {event.time}</span>
            <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold shrink-0 ${
              isCancelled
                ? "bg-red-700/90 text-white"
                : isSoldOut
                ? "bg-red-600/90 text-white"
                : "bg-black/50"
            }`}>
              {isCancelled ? "Cancelled" : isSoldOut ? "Sold Out" : `${event.seats.available} seats left`}
            </span>
          </div>
        </div>

        {/* Content Body */}
        <div className="space-y-2 pt-1">
          <div className="flex items-center justify-between text-[11px]">
            <div className="text-[#8E897F] flex items-center gap-1.5 truncate">
              <UsersIcon size={12} className="text-[#8E897F] shrink-0" />
              <span className="truncate font-medium">{event.performer.name}</span>
            </div>
            {isCancelled && (
              <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-[#FDF0ED] text-[#C53030] border border-[#F8D2C9] shrink-0">
                Cancelled
              </span>
            )}
          </div>

          <h3 className={`font-editorial text-lg font-medium transition-colors line-clamp-1 ${
            isCancelled
              ? "text-[#6B665E] line-through decoration-[#8E897F]/60"
              : "text-[#191817] group-hover:text-[#C85A32]"
          }`}>
            {event.title}
          </h3>

          <div className="flex items-center gap-1.5 text-xs text-[#6B665E]">
            <MapPinIcon size={12} className="text-[#C85A32] shrink-0" />
            <span className="line-clamp-1">{event.location.venueName}, {event.location.city}</span>
          </div>

          {/* Model 1 Allocation Breakdown Pill */}
          {(event.eventModel === "model_1_commercial" || event.event_model === "model_1_commercial") && event.causePercentage != null && (
            <div className="p-2 rounded-lg bg-[#FAF4EB] border border-[#ECD9BA] text-[10px] flex items-center justify-between text-[#854D0E] font-medium">
              <span>Cause: <strong className="text-[#C85A32]">{event.causePercentage}%</strong></span>
              <span>Artist: <strong>{event.performerPercentage || 0}%</strong></span>
              <span>Venue: <strong>{event.venuePercentage || 0}%</strong></span>
            </div>
          )}

          {/* Capacity Progress */}
          <div className="pt-1 space-y-1">
            <div className="flex justify-between text-[10px] text-[#8E897F]">
              <span>Capacity: {bookedSeats} / {event.seats.total} seats</span>
              <span>{fillPercentage}%</span>
            </div>
            <div className="w-full bg-[#F4F2EC] rounded-full h-1.5 overflow-hidden">
              <div
                className="bg-[#C85A32] h-full rounded-full transition-all duration-500"
                style={{ width: `${fillPercentage}%` }}
              />
            </div>
          </div>
        </div>
      </div>

      {/* Card Footer Actions */}
      <div className="p-5 pt-3 mt-3 border-t border-[#F4F2EC] flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              onViewDetails?.(event);
            }}
            className="text-xs font-medium text-[#191817] hover:text-[#C85A32] transition-colors"
          >
            Details →
          </button>
          {onViewHistory && (
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                onViewHistory?.(event);
              }}
              className="text-[11px] text-[#8E897F] hover:text-[#191817] underline ml-2 transition-colors"
            >
              History
            </button>
          )}
        </div>

        <div className="flex items-center gap-2">
          {canEdit && !isCancelled && onCancel && (
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                onCancel(event);
              }}
              className="px-3 py-1.5 rounded-full border border-red-200 text-xs font-medium text-red-600 hover:bg-red-50 hover:border-red-300 transition-colors"
            >
              Cancel
            </button>
          )}

          {canEdit && onEdit && (
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                if (!isCancelled) onEdit(event);
              }}
              disabled={isCancelled}
              className={`px-3 py-1.5 rounded-full border text-xs font-medium transition-colors ${
                isCancelled
                  ? "border-[#E8E5DC] text-[#8E897F] cursor-not-allowed bg-[#F4F2EC]"
                  : "border-[#D5D1C6] text-[#191817] hover:bg-[#F4F2EC]"
              }`}
            >
              {isCancelled ? "Cancelled" : "Edit"}
            </button>
          )}

          {onBook && (
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                if (!isCancelled) onBook(event);
              }}
              disabled={isSoldOut || isCancelled}
              className={`inline-flex items-center gap-1 px-4 py-1.5 rounded-full text-xs font-medium transition-colors ${
                isCancelled
                  ? "bg-[#FDF0ED] text-[#C53030] border border-[#F8D2C9] cursor-not-allowed"
                  : isSoldOut
                  ? "bg-[#E8E5DC] text-[#8E897F] cursor-not-allowed"
                  : "bg-[#191817] text-white hover:bg-[#C85A32] shadow-2xs"
              }`}
            >
              <TicketIcon size={12} />
              <span>{isCancelled ? "Cancelled" : isSoldOut ? "Sold Out" : "Book Pass"}</span>
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
