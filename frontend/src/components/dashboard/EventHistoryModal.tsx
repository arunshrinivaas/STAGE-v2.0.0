"use client";

import React, { useState, useEffect } from "react";
import { createPortal } from "react-dom";
import {
  XIcon,
  CalendarIcon,
  ClockIcon,
  ShieldCheckIcon,
  SparklesIcon,
} from "@/components/ui/Icons";
import { Badge } from "@/components/ui/Badge";
import { EventChangeHistoryItem } from "@/types";
import { api } from "@/services/api";

interface EventHistoryModalProps {
  eventId: string | null;
  eventTitle?: string;
  isOpen: boolean;
  onClose: () => void;
}

export function EventHistoryModal({
  eventId,
  eventTitle,
  isOpen,
  onClose,
}: EventHistoryModalProps) {
  const [mounted, setMounted] = useState(false);
  const [loading, setLoading] = useState(false);
  const [history, setHistory] = useState<EventChangeHistoryItem[]>([]);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    setMounted(true);
  }, []);

  useEffect(() => {
    if (isOpen && eventId) {
      setLoading(true);
      setErrorMsg(null);
      api
        .getEventHistory(eventId)
        .then((items) => {
          setHistory(items);
        })
        .catch((err) => {
          setErrorMsg(err.message || "Failed to load change history");
        })
        .finally(() => {
          setLoading(false);
        });
    } else {
      setHistory([]);
    }
  }, [isOpen, eventId]);

  if (!mounted || !isOpen || !eventId) return null;

  const renderBadge = (changeType: string) => {
    switch (changeType.toLowerCase()) {
      case "critical":
        return (
          <span className="text-[10px] font-mono px-2 py-0.5 rounded font-bold uppercase bg-red-500/20 text-red-300 border border-red-500/30">
            CRITICAL CHANGE
          </span>
        );
      case "material":
        return (
          <span className="text-[10px] font-mono px-2 py-0.5 rounded font-bold uppercase bg-amber-500/20 text-amber-300 border border-amber-500/30">
            MATERIAL CHANGE
          </span>
        );
      default:
        return (
          <span className="text-[10px] font-mono px-2 py-0.5 rounded font-bold uppercase bg-white/10 text-white/70 border border-white/20">
            MINOR UPDATE
          </span>
        );
    }
  };

  return createPortal(
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm animate-fade-in overflow-y-auto">
      <div className="bg-[#12131A] border border-white/10 rounded-2xl w-full max-w-2xl max-h-[85vh] overflow-hidden flex flex-col shadow-2xl my-8">
        {/* Header */}
        <div className="px-6 py-5 border-b border-white/10 flex items-center justify-between bg-white/[0.02]">
          <div>
            <h2 className="text-lg font-bold text-white flex items-center gap-2">
              <ShieldCheckIcon className="w-5 h-5 text-amber-400" />
              Event Audit & Change History
            </h2>
            <p className="text-xs text-white/50 truncate max-w-md">
              {eventTitle ? `Showing historical lifecycle entries for: ${eventTitle}` : `Event ID: ${eventId}`}
            </p>
          </div>
          <button
            onClick={onClose}
            className="p-2 text-white/50 hover:text-white hover:bg-white/5 rounded-lg transition-colors"
          >
            <XIcon className="w-5 h-5" />
          </button>
        </div>

        {/* Content */}
        <div className="overflow-y-auto p-6 space-y-4 flex-1">
          {loading && (
            <div className="text-center py-12 text-white/40 text-sm">
              Loading audit timeline...
            </div>
          )}

          {errorMsg && (
            <div className="p-3 bg-red-500/10 border border-red-500/20 rounded-xl text-red-400 text-sm">
              {errorMsg}
            </div>
          )}

          {!loading && !errorMsg && history.length === 0 && (
            <div className="text-center py-12 text-white/40 text-sm">
              No modifications recorded yet. This event maintains its original baseline state.
            </div>
          )}

          {!loading && history.length > 0 && (
            <div className="relative border-l border-white/10 ml-4 pl-6 space-y-6">
              {history.map((item) => (
                <div key={item.id} className="relative group">
                  {/* Timeline dot */}
                  <div className="absolute -left-[31px] top-1 w-3 h-3 rounded-full bg-amber-400 border-2 border-[#12131A]" />

                  <div className="bg-white/[0.02] border border-white/10 rounded-xl p-4 hover:border-white/20 transition-all">
                    <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                      <div className="flex items-center gap-2">
                        {renderBadge(item.change_type)}
                        <span className="text-xs font-semibold text-white/90">
                          {item.actor_name || item.actor_id}
                        </span>
                        {item.actor_role && (
                          <span className="text-[10px] uppercase font-mono px-1.5 py-0.5 rounded bg-white/5 text-white/50 border border-white/10">
                            {item.actor_role}
                          </span>
                        )}
                      </div>
                      <span className="text-xs text-white/40 font-mono">
                        {new Date(item.created_at).toLocaleString()}
                      </span>
                    </div>

                    <p className="text-sm text-white/80 mb-3">{item.summary}</p>

                    {item.changed_fields && Object.keys(item.changed_fields).length > 0 && (
                      <div className="bg-black/30 rounded-lg p-3 text-xs space-y-1.5 border border-white/5">
                        <div className="text-[10px] font-mono text-white/40 uppercase tracking-wider mb-1">
                          Audited Field Modifications:
                        </div>
                        {Object.entries(item.changed_fields).map(([k, val]: [string, any]) => (
                          <div key={k} className="flex items-center justify-between font-mono text-[11px]">
                            <span className="text-white/60">{k}:</span>
                            <span className="text-white/40 line-through mr-2">
                              {JSON.stringify(val.old)}
                            </span>
                            <span className="text-amber-400 font-semibold">
                              &rarr; {JSON.stringify(val.new)}
                            </span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="px-6 py-4 border-t border-white/10 flex items-center justify-between bg-white/[0.01]">
          <span className="text-[11px] text-white/40">
            Immutable transactional outbox & event change ledger
          </span>
          <button
            onClick={onClose}
            className="px-4 py-2 bg-white/5 hover:bg-white/10 text-white text-xs font-semibold rounded-lg transition-colors"
          >
            Close Audit
          </button>
        </div>
      </div>
    </div>,
    document.body
  );
}
