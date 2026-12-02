"use client";

import React, { useState, useEffect } from "react";
import {
  XIcon,
  AlertCircleIcon,
} from "@/components/ui/Icons";
import { Badge } from "@/components/ui/Badge";
import { TalentApplication } from "@/types";
import { useStageStore } from "@/context/StageStoreContext";

interface WithdrawTalentApplicationModalProps {
  application: TalentApplication | null;
  isOpen: boolean;
  onClose: () => void;
  onSuccess?: (withdrawnApp: TalentApplication) => void;
}

export function WithdrawTalentApplicationModal({
  application,
  isOpen,
  onClose,
  onSuccess,
}: WithdrawTalentApplicationModalProps) {
  const { withdrawTalentApplication } = useStageStore();

  const [reason, setReason] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    if (isOpen) {
      setReason("");
      setErrorMsg(null);
      setIsSubmitting(false);
    }
  }, [isOpen, application?.id]);

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !isSubmitting) onClose();
    };
    if (isOpen) {
      window.addEventListener("keydown", handleKeyDown);
    }
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, isSubmitting, onClose]);

  if (!isOpen || !application) return null;

  const handleConfirm = async () => {
    if (isSubmitting) return;
    setIsSubmitting(true);
    setErrorMsg(null);

    try {
      const cleanReason = reason.trim() || undefined;
      const updated = await withdrawTalentApplication(application.id, cleanReason);
      onSuccess?.(updated);
      onClose();
    } catch (err: any) {
      let msg = "Failed to withdraw talent application. Please try again.";
      if (err?.status === 403) {
        msg = "Unauthorized: Only the applying performer or platform administrator can withdraw this application.";
      } else if (err?.status === 400 || err?.status === 404) {
        msg = err.message || err.detail || msg;
      } else if (err?.message) {
        msg = err.message;
      }
      setErrorMsg(msg);
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 sm:p-6 overflow-y-auto animate-in fade-in duration-200">
      {/* Backdrop */}
      <div
        className="fixed inset-0 bg-[#191817]/60 backdrop-blur-xs transition-opacity"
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

        <div className="space-y-5">
          {/* Header */}
          <div>
            <div className="flex items-center gap-2 mb-1.5">
              <Badge variant="terracotta" size="sm">
                Destructive Action
              </Badge>
              <span className="text-[11px] font-mono uppercase text-[#8E897F]">
                ID: {application.id}
              </span>
            </div>

            <h2 className="font-editorial text-2xl font-bold text-[#191817]">
              Withdraw Application
            </h2>
            <p className="text-xs text-[#6B665E] mt-0.5">
              Formally withdraw your application from showcase selection.
            </p>
          </div>

          {errorMsg && (
            <div className="p-3.5 rounded-xl bg-[#FDF0ED] border border-[#F8D2C9] text-[#C53030] text-xs flex items-start gap-2">
              <AlertCircleIcon size={16} className="shrink-0 mt-0.5" />
              <span className="leading-snug">{errorMsg}</span>
            </div>
          )}

          {/* Application Summary Card */}
          <div className="p-4 bg-white rounded-2xl border border-[#E8E5DC] space-y-2 text-xs">
            <h3 className="font-editorial text-base font-bold text-[#191817]">
              {application.eventTitle || "Open Talent Showcase"}
            </h3>
            <div className="flex justify-between items-center text-[#6B665E] pt-1">
              <span>Discipline: <strong>{application.artForm}</strong></span>
              <span className="font-mono text-[11px] text-[#8E897F]">
                Applied: {new Date(application.appliedAt).toLocaleDateString()}
              </span>
            </div>
          </div>

          <div className="p-4 rounded-2xl bg-[#FFFBEB] border border-[#FDE68A] text-xs text-[#92400E] space-y-1">
            <div className="flex items-center gap-1.5 font-bold text-[#78350F]">
              <AlertCircleIcon size={15} className="text-[#D97706]" />
              <span>Withdrawal Impact:</span>
            </div>
            <p className="text-[11px] leading-relaxed text-[#78350F]">
              Withdrawing is permanent. The showcase organiser will be notified that you are no longer available for consideration.
            </p>
          </div>

          {/* Reason Input */}
          <div className="space-y-1.5">
            <label className="block text-xs font-mono uppercase text-[#6B665E] font-medium">
              Reason for Withdrawal (Optional)
            </label>
            <input
              type="text"
              placeholder="e.g. Schedule conflict / Accepted another performance engagement"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              disabled={isSubmitting}
              maxLength={200}
              className="w-full px-3.5 py-2 text-xs rounded-xl border border-[#D5D1C6] bg-white text-[#191817] focus:outline-none focus:border-[#C85A32]"
            />
          </div>

          {/* Action Buttons */}
          <div className="pt-2 flex flex-col-reverse sm:flex-row items-center justify-end gap-2.5 border-t border-[#E8E5DC]">
            <button
              type="button"
              onClick={onClose}
              disabled={isSubmitting}
              className="w-full sm:w-auto px-4 py-2.5 rounded-full border border-[#D5D1C6] text-xs font-medium text-[#6B665E] hover:text-[#191817] hover:bg-[#F4F2EC] transition-colors disabled:opacity-50"
            >
              Keep Application
            </button>
            <button
              type="button"
              onClick={handleConfirm}
              disabled={isSubmitting}
              className="w-full sm:w-auto px-5 py-2.5 rounded-full bg-[#C53030] hover:bg-[#9B2C2C] text-white text-xs font-semibold transition-all shadow-xs disabled:opacity-50 flex items-center justify-center gap-2"
            >
              {isSubmitting ? (
                <>
                  <span className="w-3.5 h-3.5 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                  <span>Withdrawing...</span>
                </>
              ) : (
                <span>Confirm Withdrawal</span>
              )}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
