"use client";

import React, { useState, useEffect } from "react";
import { createPortal } from "react-dom";
import {
  XIcon,
  HelpCircleIcon,
  ShieldCheckIcon,
} from "@/components/ui/Icons";
import { HelpFaqSection } from "./HelpFaqSection";
import { useStageStore } from "@/context/StageStoreContext";

interface HelpCenterModalProps {
  isOpen: boolean;
  onClose: () => void;
  initialCategory?: string;
}

export function HelpCenterModal({
  isOpen,
  onClose,
  initialCategory,
}: HelpCenterModalProps) {
  const [mounted, setMounted] = useState(false);
  const { currentUser } = useStageStore();

  useEffect(() => {
    setMounted(true);
  }, []);

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    if (isOpen) {
      window.addEventListener("keydown", handleKeyDown);
    }
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, onClose]);

  if (!mounted || !isOpen) return null;

  return createPortal(
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-md animate-fade-in overflow-y-auto">
      <div className="bg-[#0F1015] border border-white/10 rounded-2xl w-full max-w-4xl max-h-[90vh] overflow-hidden flex flex-col shadow-2xl my-8">
        {/* Header */}
        <div className="px-6 py-5 border-b border-white/10 flex items-center justify-between bg-white/[0.02]">
          <div className="flex items-center gap-3">
            <div className="p-2.5 rounded-xl bg-amber-500/10 border border-amber-500/20 text-amber-400">
              <HelpCircleIcon className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-lg font-bold text-white flex items-center gap-2">
                STAGE Help & FAQ Centre
              </h2>
              <p className="text-xs text-white/50">
                Verified platform knowledge, operational workflows, and grounded Help Agent
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-2 text-white/50 hover:text-white hover:bg-white/5 rounded-lg transition-colors"
          >
            <XIcon className="w-5 h-5" />
          </button>
        </div>

        {/* Modal Body */}
        <div className="overflow-y-auto p-6 flex-1">
          <HelpFaqSection
            currentRole={currentUser?.role}
            initialCategory={initialCategory}
          />
        </div>

        {/* Footer */}
        <div className="px-6 py-4 border-t border-white/10 flex items-center justify-between bg-white/[0.01]">
          <span className="text-[11px] text-white/40 flex items-center gap-1.5">
            <ShieldCheckIcon className="w-3.5 h-3.5 text-emerald-400" />
            Strictly grounded in STAGE platform architecture and verified procedures
          </span>
          <button
            onClick={onClose}
            className="px-4 py-2 bg-white/5 hover:bg-white/10 text-white text-xs font-semibold rounded-lg transition-colors"
          >
            Close Help
          </button>
        </div>
      </div>
    </div>,
    document.body
  );
}
