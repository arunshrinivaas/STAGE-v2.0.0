"use client";

import React, { useState, useEffect } from "react";
import {
  XIcon,
  AlertCircleIcon,
  CalendarIcon,
  MapPinIcon,
  ShieldCheckIcon,
} from "@/components/ui/Icons";
import { Badge } from "@/components/ui/Badge";
import { PerformanceRequest } from "@/types";
import { useStageStore } from "@/context/StageStoreContext";

interface WithdrawPitchModalProps {
  request: PerformanceRequest | null;
  isOpen: boolean;
  onClose: () => void;
  onSuccess?: (withdrawnReq: PerformanceRequest) => void;
}

export function WithdrawPitchModal({
  request,
  isOpen,
  onClose,
  onSuccess,
}: WithdrawPitchModalProps) {
  const { withdrawRequest } = useStageStore();

  const [reason, setReason] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    if (isOpen) {
      setReason("");
      setErrorMsg(null);
      setIsSubmitting(false);
    }
  }, [isOpen, request?.id]);

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !isSubmitting) onClose();
    };
    if (isOpen) {
      window.addEventListener("keydown", handleKeyDown);
    }
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, isSubmitting, onClose]);

  if (!isOpen || !request) return null;

  const isApproved = request.status === "approved";

  const handleConfirm = async () => {
    if (isSubmitting) return;
    setIsSubmitting(true);
    setErrorMsg(null);

    try {
      const cleanReason = reason.trim() || undefined;
      const updated = await withdrawRequest(request.id, cleanReason);
      onSuccess?.(updated);
      onClose();
    } catch (err: any) {
      let msg = "Failed to withdraw performance pitch. Please try again.";
      if (err?.status === 403) {
        msg = "Unauthorized: Only the pitch creator or platform administrator can withdraw this pitch.";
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
                ID: {request.id}
              </span>
            </div>

            <h2 className="font-editorial text-2xl font-bold text-[#191817]">
              Withdraw Performance Pitch
            </h2>
            <p className="text-xs text-[#6B665E] mt-0.5">
              Formally withdraw your stage proposal from venue host consideration.
            </p>
          </div>

          {errorMsg && (
            <div className="p-3.5 rounded-xl bg-[#FDF0ED] border border-[#F8D2C9] text-[#C53030] text-xs flex items-start gap-2">
              <AlertCircleIcon size={16} className="shrink-0 mt-0.5" />
              <span className="leading-snug">{errorMsg}</span>
            </div>
          )}

          {/* Pitch Summary Card */}
          <div className="p-4 bg-white rounded-2xl border border-[#E8E5DC] space-y-2 text-xs">
            <div className="flex items-center justify-between">
              <h3 className="font-editorial text-base font-bold text-[#191817] truncate max-w-[280px]">
                {request.title}
              </h3>
              <Badge variant="dark" size="sm">
                {request.artForm}
              </Badge>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-[#6B665E] pt-1">
              <div className="flex items-center gap-1.5">
                <CalendarIcon size={12} className="text-[#C85A32]" />
                <span>{request.date} {request.time ? `· ${request.time}` : ""}</span>
              </div>
              <div className="flex items-center gap-1.5">
                <MapPinIcon size={12} className="text-[#C85A32]" />
                <span>{request.venueName || request.preferredLocation}</span>
              </div>
            </div>
          </div>

          {/* Impact Advisory */}
          <div className="p-4 rounded-2xl bg-[#FFFBEB] border border-[#FDE68A] text-xs text-[#92400E] space-y-2">
            <div className="flex items-center gap-1.5 font-bold text-[#78350F]">
              <AlertCircleIcon size={15} className="text-[#D97706]" />
              <span>Withdrawal Lifecycle Impact:</span>
            </div>
            <ul className="list-disc list-inside space-y-1 text-[11px] leading-relaxed text-[#78350F]">
              <li>
                The venue host will be formally notified that this pitch is withdrawn.
              </li>
              <li>
                This pitch will no longer be considered for stage scheduling. You can duplicate it as a new pitch later if needed.
              </li>
              {isApproved && (
                <li className="font-semibold text-red-700">
                  <strong>Model 2 Showcase Synchronization:</strong> Because this pitch was approved, any automatically scheduled public showcase will be cancelled, sales closed, and capacity released.
                </li>
              )}
              {isApproved && (
                <li>
                  <strong>Pass Preservation:</strong> Any previously issued attendee passes remain preserved with cancelled status in user accounts for audit compliance.
                </li>
              )}
            </ul>
          </div>

          {/* Reason Input */}
          <div className="space-y-1.5">
            <label className="block text-xs font-mono uppercase text-[#6B665E] font-medium">
              Formal Reason for Withdrawal
            </label>
            <input
              type="text"
              placeholder="e.g. Tour itinerary change / Artist scheduling conflict"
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
              Keep Pitch Active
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
                  <span>Withdrawing Pitch...</span>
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
