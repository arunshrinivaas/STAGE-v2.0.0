"use client";

import React, { useState, useEffect } from "react";
import { XIcon, ClockIcon, AlertCircleIcon, ShieldCheckIcon } from "@/components/ui/Icons";
import { Badge } from "@/components/ui/Badge";
import { SocialCause, CauseChangeHistoryEntry } from "@/types";
import { useStageStore } from "@/context/StageStoreContext";

interface CampaignHistoryModalProps {
  cause: SocialCause | null;
  isOpen: boolean;
  onClose: () => void;
}

export function CampaignHistoryModal({
  cause,
  isOpen,
  onClose,
}: CampaignHistoryModalProps) {
  const { getCauseHistory } = useStageStore();

  const [history, setHistory] = useState<CauseChangeHistoryEntry[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    if (isOpen && cause?.id) {
      setIsLoading(true);
      setErrorMsg(null);
      getCauseHistory(cause.id)
        .then((records) => {
          setHistory(records || []);
        })
        .catch((err: any) => {
          setErrorMsg(err.message || "Unable to load campaign audit history.");
        })
        .finally(() => {
          setIsLoading(false);
        });
    }
  }, [isOpen, cause?.id, getCauseHistory]);

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    if (isOpen) {
      window.addEventListener("keydown", handleKeyDown);
    }
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen || !cause) return null;

  const getActionBadgeVariant = (changeType: string): "status" | "demo" | "terracotta" | "outline" => {
    switch (changeType) {
      case "created":
        return "status";
      case "status_resumed":
        return "status";
      case "status_paused":
        return "demo";
      case "status_withdrawn":
        return "terracotta";
      case "details_updated":
      default:
        return "outline";
    }
  };

  const formatChangeType = (changeType: string) => {
    switch (changeType) {
      case "created":
        return "Campaign Launched";
      case "status_paused":
        return "Contributions Paused";
      case "status_resumed":
        return "Contributions Resumed";
      case "status_withdrawn":
        return "Permanently Withdrawn";
      case "details_updated":
        return "Details Updated";
      default:
        return changeType.replace(/_/g, " ").toUpperCase();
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
      <div className="relative w-full max-w-xl bg-[#FAFAF7] rounded-3xl border border-[#E8E5DC] shadow-2xl p-6 sm:p-8 z-10 my-8 text-[#191817] overflow-hidden flex flex-col max-h-[85vh]">
        {/* Close Button */}
        <button
          onClick={onClose}
          className="absolute top-5 right-5 p-2 rounded-full text-[#6B665E] hover:text-[#191817] hover:bg-[#F4F2EC] transition-colors"
          aria-label="Close dialog"
        >
          <XIcon size={18} />
        </button>

        {/* Header */}
        <div className="pb-4 border-b border-[#E8E5DC]">
          <div className="flex items-center gap-2 mb-1.5">
            <span className="text-[11px] font-mono uppercase text-[#C85A32] font-semibold">
              Campaign: {cause.id}
            </span>
            <Badge variant="status" size="sm">
              Immutable Audit Log
            </Badge>
          </div>
          <h2 className="font-editorial text-2xl font-bold text-[#191817]">
            Lifecycle & Change History
          </h2>
          <p className="text-xs text-[#6B665E] mt-0.5">
            Chronological audit log for &ldquo;{cause.title}&rdquo; from creation to current status.
          </p>
        </div>

        {/* Content Body */}
        <div className="overflow-y-auto py-4 flex-1 space-y-4">
          {isLoading ? (
            <div className="py-12 text-center text-xs text-[#8E897F] space-y-2">
              <span className="w-5 h-5 border-2 border-[#C85A32]/30 border-t-[#C85A32] rounded-full animate-spin inline-block" />
              <p>Fetching authoritative audit history...</p>
            </div>
          ) : errorMsg ? (
            <div className="p-3.5 rounded-xl bg-[#FDF0ED] border border-[#F8D2C9] text-[#C53030] text-xs flex items-start gap-2">
              <AlertCircleIcon size={16} className="shrink-0 mt-0.5" />
              <span className="leading-snug">{errorMsg}</span>
            </div>
          ) : history.length === 0 ? (
            <div className="py-12 text-center text-xs text-[#8E897F] space-y-1">
              <ClockIcon size={24} className="mx-auto text-[#8E897F]" />
              <p>No historical state changes recorded for this campaign.</p>
            </div>
          ) : (
            <div className="space-y-3 relative before:absolute before:inset-0 before:left-3.5 before:w-0.5 before:bg-[#E8E5DC] before:z-0">
              {history.map((item, idx) => (
                <div key={item.id || idx} className="relative z-10 flex items-start gap-3 pl-1">
                  <div className="w-6 h-6 rounded-full bg-white border-2 border-[#C85A32] flex items-center justify-center shrink-0 mt-1 shadow-2xs">
                    <span className="w-1.5 h-1.5 rounded-full bg-[#C85A32]" />
                  </div>

                  <div className="flex-1 bg-white p-3.5 rounded-2xl border border-[#E8E5DC] text-xs space-y-1.5 shadow-2xs">
                    <div className="flex items-center justify-between flex-wrap gap-1.5">
                      <Badge variant={getActionBadgeVariant(item.changeType)} size="sm">
                        {formatChangeType(item.changeType)}
                      </Badge>
                      <span className="text-[11px] font-mono text-[#8E897F]">
                        {item.createdAt ? new Date(item.createdAt).toLocaleString() : "Recorded"}
                      </span>
                    </div>

                    <div className="text-[11px] text-[#6B665E]">
                      <strong>Actor:</strong> {item.actorName || "Organiser"} ({item.actorRole})
                    </div>

                    {item.reason && (
                      <div className="text-[11px] text-[#5A554D] bg-[#F4F2EC] p-2 rounded-lg italic">
                        &ldquo;{item.reason}&rdquo;
                      </div>
                    )}

                    {item.changedFields && item.changedFields.length > 0 && (
                      <div className="text-[10px] font-mono text-[#8E897F] pt-0.5">
                        Changed fields: {item.changedFields.join(", ")}
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="pt-3 border-t border-[#E8E5DC] flex justify-end">
          <button
            type="button"
            onClick={onClose}
            className="w-full sm:w-auto px-5 py-2.5 rounded-full bg-[#191817] text-white hover:bg-[#2D2A26] font-medium text-xs transition-colors"
          >
            Close Audit Log
          </button>
        </div>
      </div>
    </div>
  );
}
