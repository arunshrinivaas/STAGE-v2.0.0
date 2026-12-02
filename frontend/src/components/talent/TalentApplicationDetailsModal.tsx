"use client";

import React from "react";
import {
  XIcon,
  CalendarIcon,
  ShieldCheckIcon,
  TicketIcon,
  ClockIcon,
} from "@/components/ui/Icons";
import { Badge } from "@/components/ui/Badge";
import { TalentApplication } from "@/types";

interface TalentApplicationDetailsModalProps {
  application: TalentApplication | null;
  isOpen: boolean;
  onClose: () => void;
  onWithdraw?: (app: TalentApplication) => void;
}

export function TalentApplicationDetailsModal({
  application,
  isOpen,
  onClose,
  onWithdraw,
}: TalentApplicationDetailsModalProps) {
  if (!isOpen || !application) return null;

  const isWithdrawn = application.status === "withdrawn";
  const canWithdraw =
    application.status === "submitted" || application.status === "under_review";

  const getStatusBadgeVariant = (status: string) => {
    switch (status) {
      case "accepted":
        return "status";
      case "under_review":
        return "demo";
      case "rejected":
        return "terracotta";
      case "withdrawn":
        return "outline";
      case "submitted":
      default:
        return "status";
    }
  };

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
              <Badge variant={getStatusBadgeVariant(application.status)} size="sm">
                {application.status.replace(/_/g, " ").toUpperCase()}
              </Badge>
              <span className="text-[11px] font-mono uppercase text-[#8E897F]">
                ID: {application.id}
              </span>
            </div>

            <h2 className="font-editorial text-2xl font-bold text-[#191817]">
              {application.eventTitle || "Open Talent Showcase"}
            </h2>
            <p className="text-xs text-[#6B665E] mt-0.5">
              Discipline: <strong>{application.artForm}</strong> · Applied: {new Date(application.appliedAt).toLocaleDateString()}
            </p>
          </div>

          {/* Details Card */}
          <div className="p-4 bg-white rounded-2xl border border-[#E8E5DC] space-y-3 text-xs">
            {application.statement && (
              <div>
                <span className="text-[10px] font-mono uppercase text-[#8E897F] block mb-1">
                  Artist Statement & Vision
                </span>
                <p className="text-[#5A554D] leading-relaxed italic bg-[#F4F2EC]/60 p-3 rounded-xl border border-[#E8E5DC]">
                  &ldquo;{application.statement}&rdquo;
                </p>
              </div>
            )}

            {application.technicalRequirements && (
              <div className="pt-2 border-t border-[#F4F2EC]">
                <span className="text-[10px] font-mono uppercase text-[#8E897F] block mb-1">
                  Technical Requirements & Audio Rider
                </span>
                <p className="text-[#5A554D] font-mono text-[11px]">
                  {application.technicalRequirements}
                </p>
              </div>
            )}

            {application.sampleWorkUrl && (
              <div className="pt-2 border-t border-[#F4F2EC] flex items-center justify-between">
                <span className="text-[10px] font-mono uppercase text-[#8E897F]">
                  Sample Work Link
                </span>
                <a
                  href={application.sampleWorkUrl}
                  target="_blank"
                  rel="noreferrer"
                  className="text-xs text-[#C85A32] hover:underline font-medium truncate max-w-[240px]"
                >
                  {application.sampleWorkUrl} &rarr;
                </a>
              </div>
            )}

            {application.statusReason && (
              <div className="pt-2 border-t border-[#F4F2EC]">
                <span className="text-[10px] font-mono uppercase text-[#8E897F] block mb-1">
                  Reviewer Note / Status Note
                </span>
                <p className="text-[#5A554D] text-xs">
                  {application.statusReason}
                </p>
              </div>
            )}

            {application.withdrawnAt && (
              <div className="pt-2 border-t border-[#F4F2EC] text-[11px] text-[#C53030]">
                Withdrawn on: {new Date(application.withdrawnAt).toLocaleString()}
              </div>
            )}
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
            {canWithdraw && onWithdraw && (
              <button
                type="button"
                onClick={() => {
                  onClose();
                  onWithdraw(application);
                }}
                className="w-full sm:w-auto px-5 py-2.5 rounded-full border border-red-200 text-red-600 hover:bg-red-50 text-xs font-semibold transition-all"
              >
                Withdraw Application
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
