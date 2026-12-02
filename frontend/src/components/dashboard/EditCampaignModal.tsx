"use client";

import React, { useState, useEffect } from "react";
import { XIcon, CheckIcon, AlertCircleIcon } from "@/components/ui/Icons";
import { Badge } from "@/components/ui/Badge";
import { SocialCause } from "@/types";
import { useStageStore } from "@/context/StageStoreContext";

interface EditCampaignModalProps {
  cause: SocialCause | null;
  isOpen: boolean;
  onClose: () => void;
  onSuccess?: (updatedCause: SocialCause) => void;
}

export function EditCampaignModal({
  cause,
  isOpen,
  onClose,
  onSuccess,
}: EditCampaignModalProps) {
  const { updateCampaign } = useStageStore();

  const [title, setTitle] = useState("");
  const [focusArea, setFocusArea] = useState("Youth Arts Education");
  const [targetAmount, setTargetAmount] = useState(400000);
  const [tagline, setTagline] = useState("");
  const [description, setDescription] = useState("");
  const [reason, setReason] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    if (isOpen && cause) {
      setTitle(cause.title || "");
      setFocusArea(cause.focusArea || "Youth Arts Education");
      setTargetAmount(cause.targetAmount || 400000);
      setTagline(cause.tagline || "");
      setDescription(cause.description || "");
      setReason("");
      setErrorMsg(null);
      setIsSubmitting(false);
    }
  }, [isOpen, cause]);

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !isSubmitting) onClose();
    };
    if (isOpen) {
      window.addEventListener("keydown", handleKeyDown);
    }
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, isSubmitting, onClose]);

  if (!isOpen || !cause) return null;

  const isWithdrawn = cause.status === "withdrawn";

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (isSubmitting) return;

    if (isWithdrawn) {
      setErrorMsg("Cannot edit a withdrawn cause campaign.");
      return;
    }

    if (!title.trim() || title.trim().length < 2) {
      setErrorMsg("Campaign title must be at least 2 characters long.");
      return;
    }

    if (Number(targetAmount) < 1000) {
      setErrorMsg("Target amount must be at least ₹1,000.");
      return;
    }

    setIsSubmitting(true);
    setErrorMsg(null);

    try {
      const payload = {
        title: title.trim(),
        focusArea,
        targetAmount: Number(targetAmount),
        tagline: tagline.trim(),
        description: description.trim(),
        reason: reason.trim() || undefined,
      };

      const updated = await updateCampaign(cause.id, payload);
      onSuccess?.(updated);
      onClose();
    } catch (err: any) {
      let msg = "Failed to update campaign details. Please check permissions.";
      if (err?.status === 400 || err?.status === 409 || err?.status === 403 || err?.status === 401) {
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
          <div>
            <div className="flex items-center gap-2 mb-1.5">
              <span className="text-[11px] font-mono uppercase text-[#C85A32] font-semibold">
                ID: {cause.id}
              </span>
              <Badge
                variant={
                  cause.status === "active"
                    ? "status"
                    : cause.status === "paused"
                    ? "demo"
                    : "terracotta"
                }
                size="sm"
              >
                {cause.status ? cause.status.toUpperCase() : "ACTIVE"}
              </Badge>
            </div>

            <h2 className="font-editorial text-2xl font-bold text-[#191817]">
              Edit Campaign Details
            </h2>
            <p className="text-xs text-[#6B665E] mt-0.5">
              Update fundraising narrative, target goals, or focus classification.
            </p>
          </div>

          {isWithdrawn && (
            <div className="p-3.5 rounded-xl bg-[#FDF0ED] border border-[#F8D2C9] text-[#C53030] text-xs flex items-start gap-2">
              <AlertCircleIcon size={16} className="shrink-0 mt-0.5" />
              <span>
                <strong>Campaign Withdrawn:</strong> This campaign has been permanently withdrawn and is immutable. Details cannot be edited.
              </span>
            </div>
          )}

          {errorMsg && (
            <div className="p-3.5 rounded-xl bg-[#FDF0ED] border border-[#F8D2C9] text-[#C53030] text-xs flex items-start gap-2">
              <AlertCircleIcon size={16} className="shrink-0 mt-0.5" />
              <span className="leading-snug">{errorMsg}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-mono uppercase text-[#6B665E] font-medium mb-1">
                Campaign Title *
              </label>
              <input
                type="text"
                required
                disabled={isWithdrawn || isSubmitting}
                placeholder="e.g. Strings for Hill District Schools"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                className="w-full px-3.5 py-2.5 text-xs rounded-xl bg-white border border-[#D5D1C6] focus:outline-none focus:border-[#C85A32] text-[#191817] disabled:bg-[#F4F2EC]"
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-mono uppercase text-[#6B665E] font-medium mb-1">
                  Impact Focus Area
                </label>
                <select
                  value={focusArea}
                  disabled={isWithdrawn || isSubmitting}
                  onChange={(e) => setFocusArea(e.target.value)}
                  className="w-full px-3 py-2.5 text-xs rounded-xl bg-white border border-[#D5D1C6] focus:outline-none focus:border-[#C85A32] text-[#191817] disabled:bg-[#F4F2EC]"
                >
                  <option value="Youth Arts Education">Youth Arts Education</option>
                  <option value="Mental Health & Shelter Support">Mental Health & Shelter</option>
                  <option value="Folk Preservation & Elder Care">Folk Preservation</option>
                  <option value="Ecological Action in Culture">Ecological Action</option>
                  <option value="Community Accessibility">Community Accessibility</option>
                </select>
              </div>

              <div>
                <label className="block text-xs font-mono uppercase text-[#6B665E] font-medium mb-1">
                  Target Amount (₹) *
                </label>
                <input
                  type="number"
                  min={1000}
                  step={5000}
                  required
                  disabled={isWithdrawn || isSubmitting}
                  value={targetAmount}
                  onChange={(e) => setTargetAmount(Number(e.target.value))}
                  className="w-full px-3.5 py-2.5 text-xs rounded-xl bg-white border border-[#D5D1C6] focus:outline-none focus:border-[#C85A32] text-[#191817] disabled:bg-[#F4F2EC]"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-mono uppercase text-[#6B665E] font-medium mb-1">
                Short Tagline
              </label>
              <input
                type="text"
                disabled={isWithdrawn || isSubmitting}
                placeholder="One sentence describing the concrete change"
                value={tagline}
                onChange={(e) => setTagline(e.target.value)}
                className="w-full px-3.5 py-2 text-xs rounded-xl bg-white border border-[#D5D1C6] focus:outline-none focus:border-[#C85A32] text-[#191817] disabled:bg-[#F4F2EC]"
              />
            </div>

            <div>
              <label className="block text-xs font-mono uppercase text-[#6B665E] font-medium mb-1">
                Cause Narrative & Impact Goals
              </label>
              <textarea
                rows={3}
                disabled={isWithdrawn || isSubmitting}
                placeholder="How will ticket contributions be allocated?"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                className="w-full px-3.5 py-2 text-xs rounded-xl bg-white border border-[#D5D1C6] focus:outline-none focus:border-[#C85A32] text-[#191817] disabled:bg-[#F4F2EC]"
              />
            </div>

            <div>
              <label className="block text-xs font-mono uppercase text-[#6B665E] font-medium mb-1">
                Change Reason (For Audit Log)
              </label>
              <input
                type="text"
                disabled={isWithdrawn || isSubmitting}
                placeholder="e.g. Expanded scope for Q2 school term"
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                className="w-full px-3.5 py-2 text-xs rounded-xl bg-white border border-[#D5D1C6] focus:outline-none focus:border-[#C85A32] text-[#191817] disabled:bg-[#F4F2EC]"
              />
            </div>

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
                type="submit"
                disabled={isWithdrawn || isSubmitting}
                className="w-full sm:w-auto px-5 py-2.5 rounded-full bg-[#191817] hover:bg-[#C85A32] text-white text-xs font-semibold transition-all shadow-xs disabled:opacity-50 flex items-center justify-center gap-2"
              >
                {isSubmitting ? (
                  <>
                    <span className="w-3.5 h-3.5 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                    <span>Saving Changes...</span>
                  </>
                ) : (
                  <>
                    <CheckIcon size={14} />
                    <span>Save Campaign Changes</span>
                  </>
                )}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}
