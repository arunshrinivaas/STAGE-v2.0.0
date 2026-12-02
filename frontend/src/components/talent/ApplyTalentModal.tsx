"use client";

import React, { useState, useEffect } from "react";
import {
  XIcon,
  AlertCircleIcon,
  CheckIcon,
  CalendarIcon,
  MapPinIcon,
  SparklesIcon,
} from "@/components/ui/Icons";
import { Badge } from "@/components/ui/Badge";
import { PerformanceEvent, TalentApplication } from "@/types";
import { useStageStore } from "@/context/StageStoreContext";

interface ApplyTalentModalProps {
  opportunity: PerformanceEvent | null;
  isOpen: boolean;
  onClose: () => void;
  onSuccess?: (app: TalentApplication) => void;
}

export function ApplyTalentModal({
  opportunity,
  isOpen,
  onClose,
  onSuccess,
}: ApplyTalentModalProps) {
  const { applyToTalentOpportunity, currentUser } = useStageStore();

  const [artForm, setArtForm] = useState("Music");
  const [statement, setStatement] = useState("");
  const [sampleWorkUrl, setSampleWorkUrl] = useState("");
  const [technicalRequirements, setTechnicalRequirements] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    if (isOpen && opportunity) {
      setArtForm(opportunity.artForm || "Music");
      setStatement("");
      setSampleWorkUrl("");
      setTechnicalRequirements("");
      setErrorMsg(null);
      setIsSubmitting(false);
    }
  }, [isOpen, opportunity]);

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !isSubmitting) onClose();
    };
    if (isOpen) {
      window.addEventListener("keydown", handleKeyDown);
    }
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, isSubmitting, onClose]);

  if (!isOpen || !opportunity) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (isSubmitting) return;

    if (!artForm.trim()) {
      setErrorMsg("Please specify your art form or primary performance discipline.");
      return;
    }

    setIsSubmitting(true);
    setErrorMsg(null);

    try {
      const payload = {
        artForm: artForm.trim(),
        statement: statement.trim() || undefined,
        sampleWorkUrl: sampleWorkUrl.trim() || undefined,
        technicalRequirements: technicalRequirements.trim() || undefined,
      };

      const result = await applyToTalentOpportunity(opportunity.id, payload);
      onSuccess?.(result);
      onClose();
    } catch (err: any) {
      let msg = "Failed to submit talent application. Please try again.";
      if (err?.status === 409) {
        msg = "You have already submitted an active application for this Open Talent showcase.";
      } else if (err?.status === 403) {
        msg = "Unauthorized: Only performers with valid accounts can apply to Open Talent opportunities.";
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
              <Badge variant="status" size="sm">
                Open Talent Application
              </Badge>
              <span className="text-[11px] font-mono uppercase text-[#8E897F]">
                Model 2 Showcase
              </span>
            </div>

            <h2 className="font-editorial text-2xl font-bold text-[#191817]">
              Apply to Showcase
            </h2>
            <p className="text-xs text-[#6B665E] mt-0.5">
              Submit your artistic proposal and technical requirements to the host organiser.
            </p>
          </div>

          {errorMsg && (
            <div className="p-3.5 rounded-xl bg-[#FDF0ED] border border-[#F8D2C9] text-[#C53030] text-xs flex items-start gap-2">
              <AlertCircleIcon size={16} className="shrink-0 mt-0.5" />
              <span className="leading-snug">{errorMsg}</span>
            </div>
          )}

          {/* Showcase Info Card */}
          <div className="p-4 bg-white rounded-2xl border border-[#E8E5DC] space-y-2 text-xs">
            <h3 className="font-editorial text-base font-bold text-[#191817]">
              {opportunity.title}
            </h3>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-[#6B665E] pt-1">
              <div className="flex items-center gap-1.5">
                <CalendarIcon size={12} className="text-[#C85A32]" />
                <span>{opportunity.date} · {opportunity.time}</span>
              </div>
              <div className="flex items-center gap-1.5">
                <MapPinIcon size={12} className="text-[#C85A32]" />
                <span>{opportunity.location.venueName}, {opportunity.location.city}</span>
              </div>
            </div>
          </div>

          {/* Application Form */}
          <form onSubmit={handleSubmit} className="space-y-3.5">
            <div>
              <label className="block text-xs font-mono uppercase text-[#6B665E] font-medium mb-1">
                Art Form / Discipline *
              </label>
              <input
                type="text"
                required
                disabled={isSubmitting}
                placeholder="e.g. Contemporary Classical / Sitar & Cello"
                value={artForm}
                onChange={(e) => setArtForm(e.target.value)}
                className="w-full px-3.5 py-2 text-xs rounded-xl border border-[#D5D1C6] bg-white text-[#191817] focus:outline-none focus:border-[#C85A32]"
              />
            </div>

            <div>
              <label className="block text-xs font-mono uppercase text-[#6B665E] font-medium mb-1">
                Artist Statement & Performance Vision
              </label>
              <textarea
                rows={3}
                disabled={isSubmitting}
                placeholder="Describe what you plan to perform, set duration, and how it aligns with this community showcase..."
                value={statement}
                onChange={(e) => setStatement(e.target.value)}
                className="w-full px-3.5 py-2 text-xs rounded-xl border border-[#D5D1C6] bg-white text-[#191817] focus:outline-none focus:border-[#C85A32]"
              />
            </div>

            <div>
              <label className="block text-xs font-mono uppercase text-[#6B665E] font-medium mb-1">
                Sample Work / Performance Video Link
              </label>
              <input
                type="url"
                disabled={isSubmitting}
                placeholder="https://youtube.com/watch?v=... or https://soundcloud.com/..."
                value={sampleWorkUrl}
                onChange={(e) => setSampleWorkUrl(e.target.value)}
                className="w-full px-3.5 py-2 text-xs rounded-xl border border-[#D5D1C6] bg-white text-[#191817] focus:outline-none focus:border-[#C85A32]"
              />
            </div>

            <div>
              <label className="block text-xs font-mono uppercase text-[#6B665E] font-medium mb-1">
                Technical Requirements & Audio Rider
              </label>
              <input
                type="text"
                disabled={isSubmitting}
                placeholder="e.g. 2 DI boxes, 1 vocal mic, acoustic guitar monitor feed"
                value={technicalRequirements}
                onChange={(e) => setTechnicalRequirements(e.target.value)}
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
                type="submit"
                disabled={isSubmitting}
                className="w-full sm:w-auto px-5 py-2.5 rounded-full bg-[#191817] hover:bg-[#C85A32] text-white text-xs font-semibold transition-all shadow-xs disabled:opacity-50 flex items-center justify-center gap-2"
              >
                {isSubmitting ? (
                  <>
                    <span className="w-3.5 h-3.5 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                    <span>Submitting Application...</span>
                  </>
                ) : (
                  <>
                    <CheckIcon size={14} />
                    <span>Submit Application</span>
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
