"use client";

import React, { useState } from "react";
import { Navbar } from "@/components/layout/Navbar";
import { Footer } from "@/components/layout/Footer";
import { HelpFaqSection } from "@/components/help/HelpFaqSection";
import { SettingsModal, SettingsTab } from "@/components/settings/SettingsModal";
import { useStageStore } from "@/context/StageStoreContext";
import { HelpCircleIcon, ShieldCheckIcon } from "@/components/ui/Icons";

export default function HelpPage() {
  const { currentUser } = useStageStore();
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);
  const [settingsTab, setSettingsTab] = useState<SettingsTab>("account");

  return (
    <div className="min-h-screen bg-[#08090C] text-white flex flex-col font-sans">
      <Navbar
        onOpenSettings={(tab) => {
          setSettingsTab((tab as SettingsTab) || "account");
          setIsSettingsOpen(true);
        }}
      />

      <main className="flex-1 max-w-5xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-10 pt-24 space-y-8">
        {/* Banner */}
        <div className="border-b border-white/10 pb-8 space-y-3">
          <div className="flex items-center gap-2 text-xs font-mono uppercase tracking-wider text-amber-400">
            <HelpCircleIcon className="w-4 h-4" />
            <span>Platform Knowledge & Support</span>
          </div>
          <h1 className="text-3xl sm:text-4xl font-extrabold text-white tracking-tight">
            STAGE Help & FAQ Centre
          </h1>
          <p className="text-sm sm:text-base text-white/60 max-w-2xl leading-relaxed">
            Curated knowledge across all 17 operational categories, step-by-step procedures,
            and our strictly grounded Help Agent.
          </p>
        </div>

        {/* Knowledge Base & Agent Section */}
        <HelpFaqSection currentRole={currentUser?.role} />
      </main>

      <Footer />

      {isSettingsOpen && (
        <SettingsModal
          isOpen={isSettingsOpen}
          onClose={() => setIsSettingsOpen(false)}
          initialTab={settingsTab}
        />
      )}
    </div>
  );
}
