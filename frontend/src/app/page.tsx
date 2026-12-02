"use client";

import React, { useState } from "react";
import { Navbar } from "@/components/layout/Navbar";
import { Footer } from "@/components/layout/Footer";
import { HeroSection } from "@/components/discover/HeroSection";
import { FeaturedPerformances } from "@/components/discover/FeaturedPerformances";
import { FindYourStage } from "@/components/discover/FindYourStage";
import { CausesSection } from "@/components/discover/CausesSection";
import { EcosystemSection } from "@/components/discover/EcosystemSection";
import {
  ReservationModal,
  ModalPayload,
} from "@/components/ui/ReservationModal";
import { SettingsModal, SettingsTab } from "@/components/settings/SettingsModal";
import { MOCK_PERFORMANCES, MOCK_VENUES, MOCK_CAUSES } from "@/data/mockData";
import { PerformanceEvent, StageVenue, SocialCause } from "@/types";
import { useStageStore } from "@/context/StageStoreContext";

export default function DiscoverPage() {
  const { events, venues, causes } = useStageStore();
  const [modalPayload, setModalPayload] = useState<ModalPayload>(null);
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);
  const [settingsTab, setSettingsTab] = useState<SettingsTab>("account");

  const displayEvents = events && events.length > 0 ? events : MOCK_PERFORMANCES;
  const displayVenues = venues && venues.length > 0 ? venues : MOCK_VENUES;
  const displayCauses = causes && causes.length > 0 ? causes : MOCK_CAUSES;

  const scrollToSection = (id: string) => {
    const el = document.getElementById(id);
    if (el) {
      el.scrollIntoView({ behavior: "smooth" });
    }
  };

  const handleSelectEvent = (event: PerformanceEvent) => {
    setModalPayload({ type: "event", data: event });
  };

  const handleRequestVenue = (venue: StageVenue) => {
    setModalPayload({ type: "venue", data: venue });
  };

  const handleSelectCause = (cause: SocialCause) => {
    setModalPayload({ type: "cause", data: cause });
  };

  return (
    <div id="discover" className="min-h-screen flex flex-col bg-[#FAFAF7] text-[#191817]">
      {/* Navigation */}
      <Navbar
        onOpenSettings={(tab) => {
          if (tab) setSettingsTab(tab as SettingsTab);
          setIsSettingsOpen(true);
        }}
      />

      {/* Main Content Sections */}
      <main className="flex-1">
        {/* 1. Hero Section */}
        <HeroSection
          onExploreEvents={() => scrollToSection("performances")}
          onFindStage={() => scrollToSection("stages")}
          onSelectSpotlight={() => handleSelectEvent(displayEvents[0])}
        />

        {/* 2. Featured Performances */}
        <FeaturedPerformances
          events={displayEvents}
          onSelectEvent={handleSelectEvent}
        />

        {/* 3. Find Your Stage */}
        <FindYourStage
          venues={displayVenues}
          onRequestVenue={handleRequestVenue}
        />

        {/* 4. Causes That Matter */}
        <CausesSection
          causes={displayCauses}
          onSelectCause={handleSelectCause}
        />

        {/* 5. The Four Pillars / Ecosystem */}
        <EcosystemSection />
      </main>

      {/* Footer */}
      <Footer />

      {/* Interactive Reservation / Booking / Donation Modal */}
      <ReservationModal
        payload={modalPayload}
        onClose={() => setModalPayload(null)}
      />

      {/* Central Settings Centre Modal */}
      <SettingsModal
        isOpen={isSettingsOpen}
        onClose={() => setIsSettingsOpen(false)}
        initialTab={settingsTab}
      />
    </div>
  );
}
