"use client";

import React from "react";
import {
  XIcon,
  CalendarIcon,
  MapPinIcon,
  UsersIcon,
  TicketIcon,
  ShieldCheckIcon,
} from "@/components/ui/Icons";
import { Badge } from "@/components/ui/Badge";
import { PerformanceEvent } from "@/types";

interface OpportunityDetailsModalProps {
  opportunity: PerformanceEvent | null;
  isOpen: boolean;
  onClose: () => void;
  onApply?: (opp: PerformanceEvent) => void;
}

export function OpportunityDetailsModal({
  opportunity,
  isOpen,
  onClose,
  onApply,
}: OpportunityDetailsModalProps) {
  if (!isOpen || !opportunity) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 sm:p-6 overflow-y-auto animate-in fade-in duration-200">
      {/* Backdrop */}
      <div
        className="fixed inset-0 bg-[#191817]/60 backdrop-blur-xs transition-opacity"
        onClick={onClose}
      />

      {/* Modal Dialog */}
      <div className="relative w-full max-w-lg bg-[#FAFAF7] rounded-3xl border border-[#E8E5DC] shadow-2xl p-6 sm:p-8 z-10 my-8 text-[#191817] overflow-hidden">
        {/* Close Button */}
        <button
          onClick={onClose}
          className="absolute top-5 right-5 p-2 rounded-full text-[#6B665E] hover:text-[#191817] hover:bg-[#F4F2EC] transition-colors"
          aria-label="Close dialog"
        >
          <XIcon size={18} />
        </button>

        <div className="space-y-5">
          {/* Header */}
          <div>
            <div className="flex items-center gap-2 mb-1.5">
              <Badge variant="status" size="sm">
                Open Talent Opportunity
              </Badge>
              <Badge variant="dark" size="sm">
                {opportunity.artForm}
              </Badge>
            </div>

            <h2 className="font-editorial text-2xl font-bold text-[#191817]">
              {opportunity.title}
            </h2>
            <p className="text-xs text-[#6B665E] mt-0.5">
              Model 2 Open Showcase · Community Admission
            </p>
          </div>

          {/* Details Card */}
          <div className="p-4 bg-white rounded-2xl border border-[#E8E5DC] space-y-3 text-xs">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-[#6B665E]">
              <div className="flex items-center gap-1.5">
                <CalendarIcon size={13} className="text-[#C85A32]" />
                <span className="font-medium text-[#191817]">
                  {opportunity.date} · {opportunity.time}
                </span>
              </div>
              <div className="flex items-center gap-1.5">
                <MapPinIcon size={13} className="text-[#C85A32]" />
                <span>
                  {opportunity.location.venueName}, {opportunity.location.city}
                </span>
              </div>
              <div className="flex items-center gap-1.5">
                <TicketIcon size={13} className="text-[#8E897F]" />
                <span>
                  Capacity: {opportunity.seats.total} seats ({opportunity.seats.available} available)
                </span>
              </div>
              <div className="flex items-center gap-1.5">
                <ShieldCheckIcon size={13} className="text-[#2D6638]" />
                <span className="text-[#2D6638] font-medium">
                  {opportunity.seats.priceLabel || "Free Community RSVP"}
                </span>
              </div>
            </div>

            {opportunity.description && (
              <div className="pt-2 border-t border-[#F4F2EC]">
                <span className="text-[10px] font-mono uppercase text-[#8E897F] block mb-1">
                  Showcase Description
                </span>
                <p className="text-[#5A554D] leading-relaxed">
                  {opportunity.description}
                </p>
              </div>
            )}
          </div>

          {/* Policy Notice */}
          <div className="p-3.5 rounded-xl bg-[#FAF4EB] border border-[#ECD9BA] text-xs text-[#854D0E] space-y-1">
            <div className="flex items-center gap-1.5 font-semibold text-[#191817]">
              <ShieldCheckIcon size={14} className="text-[#C85A32]" />
              <span>Model 2 Open Talent Framework</span>
            </div>
            <p className="text-[11px] leading-relaxed text-[#713F12]">
              Showcases in Model 2 provide free community admission with zero platform commissions. Applying artists submit technical requirements directly to the hosting venue organiser for selection.
            </p>
          </div>

          {/* Action Buttons */}
          <div className="pt-2 flex flex-col-reverse sm:flex-row items-center justify-end gap-2.5 border-t border-[#E8E5DC]">
            <button
              type="button"
              onClick={onClose}
              className="w-full sm:w-auto px-4 py-2.5 rounded-full border border-[#D5D1C6] text-xs font-medium text-[#6B665E] hover:text-[#191817] hover:bg-[#F4F2EC] transition-colors"
            >
              Close
            </button>
            {onApply && (
              <button
                type="button"
                onClick={() => {
                  onClose();
                  onApply(opportunity);
                }}
                className="w-full sm:w-auto px-5 py-2.5 rounded-full bg-[#191817] hover:bg-[#C85A32] text-white text-xs font-semibold transition-all shadow-xs"
              >
                Apply for this Showcase
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
