"use client";

import React, { useState, useEffect } from "react";
import {
  XIcon,
  AlertCircleIcon,
  ShieldCheckIcon,
  HeartIcon,
  CheckIcon,
} from "@/components/ui/Icons";
import { Badge } from "@/components/ui/Badge";
import { SocialCause } from "@/types";
import { useStageStore } from "@/context/StageStoreContext";

export type CampaignActionType = "pause" | "resume" | "withdraw";

interface CampaignActionModalProps {
  cause: SocialCause | null;
  action: CampaignActionType | null;
  isOpen: boolean;
  onClose: () => void;
  onSuccess?: (updatedCause: SocialCause, action: CampaignActionType) => void;
}

export function CampaignActionModal({
  cause,
  action,
  isOpen,
  onClose,
  onSuccess,
}: CampaignActionModalProps) {
  const { pauseCampaign, resumeCampaign, withdrawCampaign } = useStageStore();

  const [reason, setReason] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    if (isOpen) {
      setReason("");
      setErrorMsg(null);
      setIsSubmitting(false);
    }
  }, [isOpen, action, cause?.id]);

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !isSubmitting) onClose();
    };
    if (isOpen) {
      window.addEventListener("keydown", handleKeyDown);
    }
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, isSubmitting, onClose]);

  if (!isOpen || !cause || !action) return null;

  const isWithdraw = action === "withdraw";
  const isPause = action === "pause";
  const isResume = action === "resume";

  const actionTitle = isWithdraw
    ? "Permanently Withdraw Campaign"
    : isPause
    ? "Pause Campaign Contributions"
    : "Resume Campaign Contributions";

  const handleConfirm = async () => {
    if (isSubmitting) return;
    setIsSubmitting(true);
    setErrorMsg(null);

    try {
      let updated: SocialCause;
      const cleanReason = reason.trim() || undefined;

      if (isPause) {
        updated = await pauseCampaign(cause.id, cleanReason);
      } else if (isResume) {
        updated = await resumeCampaign(cause.id, cleanReason);
      } else {
        updated = await withdrawCampaign(cause.id, cleanReason);
      }

      onSuccess?.(updated, action);
      onClose();
    } catch (err: any) {
      let msg = `Unable to ${action} campaign. Please try again.`;
      if (err?.status === 401) {
        msg = "Your session has expired. Please sign in again.";
      } else if (err?.status === 403) {
        msg = "Unauthorized: Only the verified campaign organiser or platform administrator can perform this action.";
      } else if (err?.status === 404) {
        msg = "Campaign not found on the server.";
      } else if (err?.status === 400 || err?.status === 409) {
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
              <Badge
                variant={isWithdraw ? "terracotta" : isPause ? "demo" : "status"}
                size="sm"
              >
                {isWithdraw
                  ? "Destructive Action"
                  : isPause
                  ? "Lifecycle Transition"
                  : "Verification Gated"}
              </Badge>
              <span className="text-[11px] font-mono uppercase text-[#8E897F]">
                ID: {cause.id}
              </span>
            </div>

            <h2 className="font-editorial text-2xl font-bold text-[#191817]">
              {actionTitle}
            </h2>
            <p className="text-xs text-[#6B665E] mt-0.5">
              Review lifecycle impact and platform rules before confirming.
            </p>
          </div>

          {errorMsg && (
            <div className="p-3.5 rounded-xl bg-[#FDF0ED] border border-[#F8D2C9] text-[#C53030] text-xs flex items-start gap-2">
              <AlertCircleIcon size={16} className="shrink-0 mt-0.5" />
              <span className="leading-snug">{errorMsg}</span>
            </div>
          )}

          {/* Campaign Overview Card */}
          <div className="p-4 bg-white rounded-2xl border border-[#E8E5DC] space-y-2 text-xs">
            <div className="flex items-center justify-between">
              <h3 className="font-editorial text-base font-bold text-[#191817] truncate max-w-[280px]">
                {cause.title}
              </h3>
              <Badge variant="dark" size="sm">
                {cause.focusArea}
              </Badge>
            </div>

            <div className="grid grid-cols-2 gap-2 text-[#6B665E] pt-1">
              <div>
                <span className="text-[10px] font-mono uppercase text-[#8E897F] block">
                  Current Status
                </span>
                <span className="font-semibold capitalize text-[#191817]">
                  {cause.status || "active"}
                </span>
              </div>
              <div>
                <span className="text-[10px] font-mono uppercase text-[#8E897F] block">
                  Fundraising Progress
                </span>
                <span className="font-semibold text-[#2D6638]">
                  {cause.currency}{cause.currentAmount.toLocaleString()} of {cause.currency}{cause.targetAmount.toLocaleString()}
                </span>
              </div>
            </div>
          </div>

          {/* Action-Specific Advisory Banner */}
          {isPause && (
            <div className="p-4 rounded-2xl bg-[#FFFBEB] border border-[#FDE68A] text-xs text-[#92400E] space-y-1.5">
              <div className="flex items-center gap-1.5 font-bold text-[#78350F]">
                <AlertCircleIcon size={15} className="text-[#D97706]" />
                <span>Pause Lifecycle Rules:</span>
              </div>
              <ul className="list-disc list-inside space-y-1 text-[11px] leading-relaxed text-[#78350F]">
                <li>
                  The campaign remains visible in public discovery with a <em>Paused</em> status badge.
                </li>
                <li>
                  <strong>New contributions blocked:</strong> All voluntary donations to this campaign will be rejected by the backend.
                </li>
                <li>
                  New showcases cannot link ticket pledges to this campaign while paused.
                </li>
                <li>
                  You can resume this campaign at any time once verified.
                </li>
              </ul>
            </div>
          )}

          {isResume && (
            <div className="p-4 rounded-2xl bg-[#EDF5ED] border border-[#C6E1C6] text-xs text-[#2D6638] space-y-1.5">
              <div className="flex items-center gap-1.5 font-bold text-[#1E4D27]">
                <ShieldCheckIcon size={15} className="text-[#2D6638]" />
                <span>Resumption Verification Requirement:</span>
              </div>
              <p className="text-[11px] leading-relaxed text-[#1E4D27]">
                Resuming this campaign reopens contribution acceptance. Note that the backend strictly enforces organiser verification. If your organiser account is not verified, resumption will be rejected.
              </p>
            </div>
          )}

          {isWithdraw && (
            <div className="p-4 rounded-2xl bg-[#FDF0ED] border border-[#F8D2C9] text-xs text-[#C53030] space-y-2">
              <div className="flex items-center gap-1.5 font-bold text-[#9B2C2C]">
                <AlertCircleIcon size={15} className="text-[#C53030]" />
                <span>Permanent Withdrawal Safeguards:</span>
              </div>
              <ul className="list-disc list-inside space-y-1 text-[11px] leading-relaxed text-[#9B2C2C]">
                <li>
                  <strong>Permanent & Irreversible:</strong> Withdrawn campaigns cannot be resumed, edited, or reopened.
                </li>
                <li>
                  <strong>Active Showcase Check:</strong> Withdrawal is rejected if active scheduled showcases are linked to this campaign.
                </li>
                <li>
                  <strong>Pending Settlements Check:</strong> Withdrawal is rejected if pending financial settlements remain unresolved.
                </li>
                <li>
                  <strong>Audit Preservation:</strong> Historical contributions and impact ledgers are permanently preserved.
                </li>
              </ul>
            </div>
          )}

          {/* Reason Input */}
          <div className="space-y-1.5">
            <label className="block text-xs font-mono uppercase text-[#6B665E] font-medium">
              Action Reason (Recorded in Platform Audit History)
            </label>
            <input
              type="text"
              placeholder={
                isPause
                  ? "e.g. Temporary pause pending beneficiary documentation"
                  : isResume
                  ? "e.g. Beneficiary verification completed"
                  : "e.g. Target reached or program completed"
              }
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
              Cancel
            </button>
            <button
              type="button"
              onClick={handleConfirm}
              disabled={isSubmitting}
              className={`w-full sm:w-auto px-5 py-2.5 rounded-full text-white text-xs font-semibold transition-all shadow-xs disabled:opacity-50 flex items-center justify-center gap-2 ${
                isWithdraw
                  ? "bg-[#C53030] hover:bg-[#9B2C2C]"
                  : isPause
                  ? "bg-[#D97706] hover:bg-[#B45309]"
                  : "bg-[#2D6638] hover:bg-[#23512D]"
              }`}
            >
              {isSubmitting ? (
                <>
                  <span className="w-3.5 h-3.5 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                  <span>Processing...</span>
                </>
              ) : (
                <span>
                  {isWithdraw
                    ? "Confirm Withdrawal"
                    : isPause
                    ? "Confirm Pause"
                    : "Confirm Resumption"}
                </span>
              )}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
