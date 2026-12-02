"use client";

import React, { useState, useEffect } from "react";
import Image from "next/image";
import { VenueImage } from "@/components/ui/VenueImage";
import {
  CalendarIcon,
  MapPinIcon,
  PlusIcon,
  UsersIcon,
  CheckCircleIcon,
  ClockIcon,
  XCircleIcon,
  BuildingIcon,
  ShieldCheckIcon,
  XIcon,
  SparklesIcon,
  HeartIcon,
  TicketIcon,
} from "@/components/ui/Icons";
import { Badge } from "@/components/ui/Badge";
import { CreateRequestModal } from "@/components/dashboard/CreateRequestModal";
import { CreateEventModal } from "@/components/dashboard/CreateEventModal";
import { EventHistoryModal } from "@/components/dashboard/EventHistoryModal";
import { SharedEventCard } from "@/components/ui/SharedEventCard";
import { RequestDetailsModal } from "@/components/requests/RequestDetailsModal";
import { EditRequestModal } from "@/components/requests/EditRequestModal";
import { WithdrawPitchModal } from "@/components/dashboard/WithdrawPitchModal";
import { ApplyTalentModal } from "@/components/talent/ApplyTalentModal";
import { OpportunityDetailsModal } from "@/components/talent/OpportunityDetailsModal";
import { TalentApplicationDetailsModal } from "@/components/talent/TalentApplicationDetailsModal";
import { WithdrawTalentApplicationModal } from "@/components/talent/WithdrawTalentApplicationModal";
import { VenueDetailsModal } from "@/components/dashboard/VenueDetailsModal";
import { EventDetailsModal } from "@/components/dashboard/EventDetailsModal";
import { PerformerAiCopilot } from "@/components/dashboard/PerformerAiCopilot";
import { useStageStore } from "@/context/StageStoreContext";
import { PerformanceRequest, StageVenue, PerformanceEvent, TalentApplication } from "@/types";

export default function PerformerDashboardPage() {
  const {
    requests,
    venues,
    events,
    withdrawRequest,
    resubmitRequest,
    currentUser,
    ledger,
    talentOpportunities,
    myTalentApplications,
    refreshTalentOpportunities,
    refreshMyTalentApplications,
  } = useStageStore();
  const [activeTab, setActiveTab] = useState<"pitches" | "talent" | "applications" | "gigs" | "launched" | "stages" | "history">("pitches");
  const [pitchFilterStatus, setPitchFilterStatus] = useState<"all" | "pending" | "returned" | "approved" | "rejected" | "withdrawn">("all");

  const [isModalOpen, setIsModalOpen] = useState(false);
  const [isCreateCommunityOpen, setIsCreateCommunityOpen] = useState(false);
  const [preselectedVenueId, setPreselectedVenueId] = useState<string | undefined>(undefined);
  const [toastMessage, setToastMessage] = useState<string | null>(null);

  // Request Lifecycle Modals
  const [detailsModalReq, setDetailsModalReq] = useState<PerformanceRequest | null>(null);
  const [editModalReq, setEditModalReq] = useState<PerformanceRequest | null>(null);
  const [withdrawModalReq, setWithdrawModalReq] = useState<PerformanceRequest | null>(null);

  // Open Talent Modals
  const [selectedOpportunity, setSelectedOpportunity] = useState<PerformanceEvent | null>(null);
  const [applyingOpportunity, setApplyingOpportunity] = useState<PerformanceEvent | null>(null);
  const [selectedApplication, setSelectedApplication] = useState<TalentApplication | null>(null);
  const [withdrawingApplication, setWithdrawingApplication] = useState<TalentApplication | null>(null);
  const [isWithdrawing, setIsWithdrawing] = useState(false);

  useEffect(() => {
    refreshTalentOpportunities();
    refreshMyTalentApplications();
  }, []);





  // Functional Tile Modals
  const [selectedGigModal, setSelectedGigModal] = useState<PerformanceEvent | null>(null);
  const [historyEvent, setHistoryEvent] = useState<PerformanceEvent | null>(null);
  const [selectedVenueModal, setSelectedVenueModal] = useState<StageVenue | null>(null);

  // Dynamic performer scoping (currentUser with demo fallback to Aarav Mehta)
  const isAaravOrAdmin = !currentUser || currentUser.role === "admin" || currentUser.id === "usr-aarav" || currentUser.name.includes("Aarav");
  const performerRequests = requests.filter((r) =>
    (currentUser && r.performerId === currentUser.id) ||
    r.performerName === currentUser?.name ||
    (isAaravOrAdmin && (r.performerId === "perf-mehta" || r.performerName.includes("Aarav")))
  );

  const upcomingGigs = events.filter((e) =>
    (currentUser && e.performer.name === currentUser.name) ||
    (isAaravOrAdmin && e.performer.name.includes("Aarav"))
  );

  // Active duplicate pitch tracking
  const activePitchedVenueIds = new Set(
    performerRequests
      .filter((r) => r.status === "pending" || r.status === "approved" || r.status === "returned")
      .map((r) => r.venueId)
  );

  const filteredPitches = performerRequests.filter((r) => {
    if (pitchFilterStatus === "all") return true;
    return r.status === pitchFilterStatus;
  });

  // Dynamic deterministic calculations based on active confirmed ticket sales + baseline past gigs
  const dynamicTicketsSold = upcomingGigs.reduce(
    (sum, gig) => sum + (gig.seats.total - gig.seats.available),
    0
  );
  const simulatedEarnings = 120700 + Math.round(dynamicTicketsSold * 450 * 0.85);
  const simulatedPledged = 21300 + Math.round(dynamicTicketsSold * 450 * 0.3);

  const handleOpenPitch = (venueId?: string) => {
    setPreselectedVenueId(venueId);
    setIsModalOpen(true);
  };

  const handleToast = (message: string) => {
    setToastMessage(message);
    setTimeout(() => setToastMessage(null), 5000);
  };

  const confirmWithdraw = async () => {
    if (!withdrawModalReq) return;
    setIsWithdrawing(true);
    try {
      await withdrawRequest(withdrawModalReq.id);
      handleToast(`Pitch '${withdrawModalReq.title}' has been withdrawn.`);
      setWithdrawModalReq(null);
    } catch {
      handleToast("Failed to withdraw pitch.");
    } finally {
      setIsWithdrawing(false);
    }
  };

  const handleResubmit = async (req: PerformanceRequest) => {
    try {
      await resubmitRequest(req.id);
      handleToast(`Pitch '${req.title}' resubmitted to venue host for review.`);
    } catch {
      handleToast("Failed to resubmit pitch.");
    }
  };

  const handleDuplicate = (req: PerformanceRequest) => {
    setPreselectedVenueId(req.venueId);
    setIsModalOpen(true);
    handleToast(`Pitch form pre-populated from '${req.title}'. Adjust terms and submit.`);
  };

  return (
    <div className="space-y-10">
      {/* Toast Alert */}
      {toastMessage && (
        <div className="p-4 rounded-xl bg-[#EDF5ED] border border-[#CFE4CF] text-[#2D6638] text-xs sm:text-sm font-medium flex items-center justify-between shadow-sm animate-in fade-in slide-in-from-top-2">
          <div className="flex items-center gap-2">
            <CheckCircleIcon size={16} />
            <span>{toastMessage}</span>
          </div>
          <button
            onClick={() => setToastMessage(null)}
            className="text-xs hover:underline"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Performer Profile Card */}
      <div className="bg-white rounded-2xl border border-[#E8E5DC] p-6 sm:p-8 shadow-2xs">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-6">
          <div className="flex items-start sm:items-center gap-4 sm:gap-5">
            <div className="relative w-16 h-16 sm:w-20 sm:h-20 rounded-2xl overflow-hidden bg-[#191817] shrink-0 border border-[#D5D1C6]">
              <Image
                src={currentUser?.avatarUrl || "https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=300&auto=format&fit=crop&q=80"}
                alt={currentUser?.name || "Aarav Mehta & Clara Dubois"}
                fill
                className="object-cover"
              />
            </div>
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="font-editorial text-2xl sm:text-3xl font-medium text-[#191817]">
                  {currentUser?.name || "Aarav Mehta & Clara Dubois"}
                </h1>
                <Badge variant="status" size="sm">
                  <ShieldCheckIcon size={11} /> Verified Performer
                </Badge>
              </div>
              <p className="text-xs font-mono text-[#8E897F]">
                @mehta.dubois · Indo-Classical & Baroque Chamber Fusion
              </p>
              <p className="text-xs sm:text-sm text-[#5A554D] max-w-2xl leading-relaxed pt-1">
                Classical Indian sitar paired with baroque French cello, exploring cross-continental raga improvisations across natural stone acoustic venues.
              </p>
            </div>
          </div>

          {/* Primary CTA */}
          <div className="shrink-0 flex flex-wrap items-center gap-2.5">
            <button
              onClick={() => setIsCreateCommunityOpen(true)}
              type="button"
              className="w-full sm:w-auto inline-flex items-center justify-center gap-2 px-4 py-3 rounded-full border border-[#ECD9BA] bg-[#FAF4EB] text-[#A66E2E] hover:bg-[#F5EAD4] font-medium text-xs sm:text-sm transition-colors shadow-2xs"
            >
              <HeartIcon size={16} />
              <span>Launch Community Art</span>
            </button>
            <button
              onClick={() => handleOpenPitch()}
              type="button"
              className="w-full sm:w-auto inline-flex items-center justify-center gap-2 px-5 py-3 rounded-full bg-[#191817] text-white hover:bg-[#C85A32] font-medium text-xs sm:text-sm transition-colors shadow-2xs"
            >
              <PlusIcon size={16} />
              <span>Pitch New Stage</span>
            </button>
          </div>
        </div>

        {/* Live Metrics Grid */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mt-8 pt-8 border-t border-[#F4F2EC]">
          <button
            type="button"
            onClick={() => setActiveTab("gigs")}
            className="text-left p-3 -m-3 rounded-xl hover:bg-[#F4F2EC]/60 transition-all focus:outline-none focus:ring-2 focus:ring-[#C85A32]/30 group cursor-pointer"
            title="View confirmed performances"
          >
            <div className="text-xs font-mono text-[#8E897F] mb-1 group-hover:text-[#191817] flex items-center justify-between">
              <span>Confirmed Gigs</span>
              <span className="text-[10px] text-[#C85A32] opacity-0 group-hover:opacity-100 transition-opacity">↓ View</span>
            </div>
            <div className="font-editorial text-2xl font-bold text-[#191817]">
              {upcomingGigs.length} Confirmed
            </div>
          </button>

          <button
            type="button"
            onClick={() => setActiveTab("pitches")}
            className="text-left p-3 -m-3 rounded-xl hover:bg-[#F4F2EC]/60 transition-all focus:outline-none focus:ring-2 focus:ring-[#C85A32]/30 group cursor-pointer"
            title="View stage pitches & approvals"
          >
            <div className="text-xs font-mono text-[#8E897F] mb-1 group-hover:text-[#191817] flex items-center justify-between">
              <span>My Pitches</span>
              <span className="text-[10px] text-[#C85A32] opacity-0 group-hover:opacity-100 transition-opacity">↓ View</span>
            </div>
            <div className="font-editorial text-2xl font-bold text-[#C85A32]">
              {performerRequests.length} Pitches
            </div>
          </button>

          <button
            type="button"
            onClick={() => setActiveTab("history")}
            className="text-left p-3 -m-3 rounded-xl hover:bg-[#F4F2EC]/60 transition-all focus:outline-none focus:ring-2 focus:ring-[#C85A32]/30 group cursor-pointer"
            title="Click to view earnings calculation breakdown"
          >
            <div className="text-xs font-mono text-[#8E897F] mb-1 flex items-center justify-between">
              <span className="flex items-center gap-1">
                <span>Simulated Net</span>
                <span className="text-[9px] lowercase text-[#8E897F]">(simulated)</span>
              </span>
              <span className="text-[10px] text-[#8E897F] opacity-0 group-hover:opacity-100 transition-opacity">ℹ Info</span>
            </div>
            <div className="font-editorial text-2xl font-bold text-[#191817]">
              ₹{simulatedEarnings.toLocaleString()}
            </div>
          </button>

          <button
            type="button"
            onClick={() => setActiveTab("history")}
            className="text-left p-3 -m-3 rounded-xl hover:bg-[#F4F2EC]/60 transition-all focus:outline-none focus:ring-2 focus:ring-[#C85A32]/30 group cursor-pointer"
            title="Click to view cause pledges breakdown"
          >
            <div className="text-xs font-mono text-[#8E897F] mb-1 flex items-center justify-between">
              <span className="flex items-center gap-1">
                <span>Cause Impact</span>
                <span className="text-[9px] lowercase text-[#8E897F]">(simulated)</span>
              </span>
              <span className="text-[10px] text-[#2D6638] opacity-0 group-hover:opacity-100 transition-opacity">ℹ Info</span>
            </div>
            <div className="font-editorial text-2xl font-bold text-[#2D6638]">
              ₹{simulatedPledged.toLocaleString()}
            </div>
          </button>
        </div>
      </div>

      {/* Performer AI Assistant */}
      <PerformerAiCopilot onSelectVenueForPitch={handleOpenPitch} />

      {/* Navigation Tabs */}
      <div className="flex border-b border-[#E8E5DC] gap-6 text-sm overflow-x-auto">
        <button
          onClick={() => setActiveTab("pitches")}
          className={`pb-3 font-medium transition-colors relative flex items-center gap-2 shrink-0 ${
            activeTab === "pitches"
              ? "text-[#C85A32] font-semibold"
              : "text-[#6B665E] hover:text-[#191817]"
          }`}
        >
          <span>My Pitches</span>
          <span className="px-2 py-0.5 rounded-full bg-[#F4F2EC] text-xs font-mono text-[#5A554D]">
            {performerRequests.length}
          </span>
          {activeTab === "pitches" && (
            <div className="absolute bottom-0 left-0 right-0 h-0.5 bg-[#C85A32]" />
          )}
        </button>

        <button
          onClick={() => setActiveTab("talent")}
          className={`pb-3 font-medium transition-colors relative flex items-center gap-2 shrink-0 ${
            activeTab === "talent"
              ? "text-[#C85A32] font-semibold"
              : "text-[#6B665E] hover:text-[#191817]"
          }`}
        >
          <span>Open Talent</span>
          <span className="px-2 py-0.5 rounded-full bg-[#F4F2EC] text-xs font-mono text-[#5A554D]">
            {talentOpportunities.length}
          </span>
          {activeTab === "talent" && (
            <div className="absolute bottom-0 left-0 right-0 h-0.5 bg-[#C85A32]" />
          )}
        </button>

        <button
          onClick={() => setActiveTab("applications")}
          className={`pb-3 font-medium transition-colors relative flex items-center gap-2 shrink-0 ${
            activeTab === "applications"
              ? "text-[#C85A32] font-semibold"
              : "text-[#6B665E] hover:text-[#191817]"
          }`}
        >
          <span>My Applications</span>
          <span className="px-2 py-0.5 rounded-full bg-[#F4F2EC] text-xs font-mono text-[#5A554D]">
            {myTalentApplications.length}
          </span>
          {activeTab === "applications" && (
            <div className="absolute bottom-0 left-0 right-0 h-0.5 bg-[#C85A32]" />
          )}
        </button>

        <button
          onClick={() => setActiveTab("gigs")}
          className={`pb-3 font-medium transition-colors relative flex items-center gap-2 shrink-0 ${
            activeTab === "gigs"
              ? "text-[#C85A32] font-semibold"
              : "text-[#6B665E] hover:text-[#191817]"
          }`}
        >
          <span>Confirmed Gigs</span>
          <span className="px-2 py-0.5 rounded-full bg-[#F4F2EC] text-xs font-mono text-[#5A554D]">
            {upcomingGigs.length}
          </span>
          {activeTab === "gigs" && (
            <div className="absolute bottom-0 left-0 right-0 h-0.5 bg-[#C85A32]" />
          )}
        </button>

        <button
          onClick={() => setActiveTab("launched")}
          className={`pb-3 font-medium transition-colors relative flex items-center gap-2 shrink-0 ${
            activeTab === "launched"
              ? "text-[#C85A32] font-semibold"
              : "text-[#6B665E] hover:text-[#191817]"
          }`}
        >
          <span>Launched Events</span>
          <span className="px-2 py-0.5 rounded-full bg-[#F4F2EC] text-xs font-mono text-[#5A554D]">
            {upcomingGigs.length}
          </span>
          {activeTab === "launched" && (
            <div className="absolute bottom-0 left-0 right-0 h-0.5 bg-[#C85A32]" />
          )}
        </button>

        <button
          onClick={() => setActiveTab("stages")}
          className={`pb-3 font-medium transition-colors relative flex items-center gap-2 shrink-0 ${
            activeTab === "stages"
              ? "text-[#C85A32] font-semibold"
              : "text-[#6B665E] hover:text-[#191817]"
          }`}
        >
          <span>Pitch Opportunities</span>
          <span className="px-2 py-0.5 rounded-full bg-[#F4F2EC] text-xs font-mono text-[#5A554D]">
            {venues.length}
          </span>
          {activeTab === "stages" && (
            <div className="absolute bottom-0 left-0 right-0 h-0.5 bg-[#C85A32]" />
          )}
        </button>

        <button
          onClick={() => setActiveTab("history")}
          className={`pb-3 font-medium transition-colors relative flex items-center gap-2 shrink-0 ${
            activeTab === "history"
              ? "text-[#C85A32] font-semibold"
              : "text-[#6B665E] hover:text-[#191817]"
          }`}
        >
          <span>Performance History</span>
          {activeTab === "history" && (
            <div className="absolute bottom-0 left-0 right-0 h-0.5 bg-[#C85A32]" />
          )}
        </button>
      </div>

      {/* TAB 1: MY PITCHES */}
      {activeTab === "pitches" && (
        <section id="stage-requests" className="space-y-6 animate-in fade-in duration-200">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <h2 className="font-editorial text-xl sm:text-2xl font-medium text-[#191817]">
                My Stage Pitches & Lifecycle Status
              </h2>
              <p className="text-xs text-[#6B665E]">
                Track, alter riders, withdraw, or resubmit performance pitches in real-time.
              </p>
            </div>

            {/* Filter Status Tabs */}
            <div className="flex flex-wrap items-center gap-1.5 bg-[#F4F2EC] p-1 rounded-xl text-xs">
              {[
                { id: "all", label: "All Pitches" },
                { id: "pending", label: "Pending" },
                { id: "returned", label: "Changes Requested" },
                { id: "approved", label: "Approved" },
                { id: "rejected", label: "Declined" },
                { id: "withdrawn", label: "Withdrawn" },
              ].map((f) => (
                <button
                  key={f.id}
                  onClick={() => setPitchFilterStatus(f.id as any)}
                  className={`px-3 py-1.5 rounded-lg transition-colors ${
                    pitchFilterStatus === f.id
                      ? "bg-white text-[#191817] font-semibold shadow-2xs"
                      : "text-[#6B665E] hover:text-[#191817]"
                  }`}
                >
                  {f.label}
                </button>
              ))}
            </div>
          </div>

          <div className="space-y-3">
            {filteredPitches.map((req) => (
              <div
                key={req.id}
                className="bg-white p-5 rounded-2xl border border-[#E8E5DC] shadow-2xs hover:border-[#D5D1C6] transition-all"
              >
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-[#F4F2EC]">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-semibold text-sm sm:text-base text-[#191817]">
                        {req.title}
                      </span>
                      <Badge variant="default" size="sm">
                        {req.artForm}
                      </Badge>
                    </div>
                    <div className="flex items-center gap-3 text-xs text-[#6B665E] mt-1">
                      <span className="flex items-center gap-1">
                        <BuildingIcon size={12} className="text-[#C85A32]" />
                        {req.venueName}
                      </span>
                      <span className="flex items-center gap-1">
                        <CalendarIcon size={12} />
                        {req.date} {req.time ? `· ${req.time}` : ""}
                      </span>
                      <span className="flex items-center gap-1 hidden md:flex">
                        <UsersIcon size={12} />
                        ~{req.expectedAudienceSize} audience
                      </span>
                      <span className="flex items-center gap-1 font-mono text-[#2D6638] hidden lg:flex">
                        {req.currency} {req.budget.toLocaleString()}
                      </span>
                    </div>
                  </div>

                  {/* Status Indicator */}
                  <div className="shrink-0 flex items-center gap-2">
                    {req.status === "approved" && (
                      <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-[#EDF5ED] text-[#2D6638] border border-[#CFE4CF]">
                        <CheckCircleIcon size={13} /> Approved by Host
                      </span>
                    )}
                    {req.status === "returned" && (
                      <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-[#F5F0FF] text-[#6B21A8] border border-[#E9D5FF]">
                        <ClockIcon size={13} /> Changes Requested
                      </span>
                    )}
                    {req.status === "pending" && (
                      <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-[#FAF4EB] text-[#A66E2E] border border-[#ECD9BA]">
                        <ClockIcon size={13} /> Pending Review
                      </span>
                    )}
                    {req.status === "rejected" && (
                      <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-[#FDF0ED] text-[#C53030] border border-[#F8D2C9]">
                        <XCircleIcon size={13} /> Declined
                      </span>
                    )}
                    {req.status === "withdrawn" && (
                      <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-[#F4F2EC] text-[#6B665E] border border-[#E8E5DC]">
                        <XIcon size={13} /> Withdrawn
                      </span>
                    )}
                  </div>
                </div>

                {/* Rider Note / Host Feedback */}
                <div className="pt-3 text-xs text-[#5A554D] flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                  <p className="line-clamp-1 italic text-xs">
                    &ldquo;{req.description}&rdquo;
                  </p>

                  {req.reviewNote && (
                    <span
                      className={`text-[11px] font-medium px-2.5 py-1 rounded-lg shrink-0 ${
                        req.status === "returned"
                          ? "bg-[#FAF5FF] text-[#6B21A8] border border-[#E9D5FF]"
                          : "bg-[#F4F2EC] text-[#191817]"
                      }`}
                    >
                      Host: {req.reviewNote}
                    </span>
                  )}
                </div>

                {/* Action Buttons for Pitch Lifecycle */}
                <div className="pt-3 mt-3 border-t border-[#F4F2EC] flex flex-wrap items-center justify-between gap-2">
                  <div className="text-[11px] font-mono text-[#8E897F]">
                    {req.durationMinutes ? `${req.durationMinutes} min session` : "60 min session"} · {req.preferredLocation}
                  </div>

                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => setDetailsModalReq(req)}
                      className="px-3 py-1.5 rounded-lg text-xs font-medium text-[#191817] bg-[#F4F2EC] hover:bg-[#ECEAE1] transition-colors"
                    >
                      View Details & History
                    </button>

                    {req.status === "returned" && (
                      <button
                        type="button"
                        onClick={() => handleResubmit(req)}
                        className="px-3 py-1.5 rounded-lg text-xs font-semibold text-white bg-[#6B21A8] hover:bg-[#7E22CE] shadow-2xs transition-colors"
                      >
                        Resubmit Pitch
                      </button>
                    )}

                    {(req.status === "pending" || req.status === "returned" || req.status === "approved") && (
                      <button
                        type="button"
                        onClick={() => setEditModalReq(req)}
                        className="px-3 py-1.5 rounded-lg text-xs font-medium text-[#191817] border border-[#E8E5DC] hover:border-[#C85A32] bg-white transition-colors"
                      >
                        Edit Pitch
                      </button>
                    )}

                    {(req.status === "pending" || req.status === "approved") && (
                      <button
                        type="button"
                        onClick={() => setWithdrawModalReq(req)}
                        className="px-2.5 py-1.5 rounded-lg text-xs font-medium text-red-600 hover:bg-red-50 transition-colors"
                      >
                        Withdraw
                      </button>
                    )}

                    {(req.status === "rejected" || req.status === "withdrawn") && (
                      <button
                        type="button"
                        onClick={() => handleDuplicate(req)}
                        className="px-3 py-1.5 rounded-lg text-xs font-medium text-[#C85A32] border border-[#C85A32]/30 hover:bg-[#FBF0EB] transition-colors"
                      >
                        Duplicate Pitch →
                      </button>
                    )}
                  </div>
                </div>
              </div>
            ))}

            {filteredPitches.length === 0 && (
              <div className="p-12 text-center bg-white rounded-2xl border border-dashed border-[#E8E5DC] space-y-3">
                <BuildingIcon size={32} className="mx-auto text-[#8E897F]" />
                <h3 className="font-editorial text-lg text-[#191817]">No pitches in this category</h3>
                <p className="text-xs text-[#6B665E]">
                  Submit performance pitches to heritage lofts and amphitheatres across the network.
                </p>
                <button
                  onClick={() => handleOpenPitch()}
                  className="inline-flex items-center gap-2 px-4 py-2 rounded-full bg-[#191817] text-white text-xs font-medium hover:bg-[#C85A32] transition-colors"
                >
                  <PlusIcon size={14} /> Submit New Pitch
                </button>
              </div>
            )}
          </div>
        </section>
      )}

      {/* TAB: OPEN TALENT OPPORTUNITIES */}
      {activeTab === "talent" && (
        <div className="space-y-4">
          {talentOpportunities.length === 0 ? (
            <div className="bg-white rounded-3xl border border-[#E8E5DC] p-10 text-center space-y-2">
              <SparklesIcon size={28} className="mx-auto text-[#C85A32]" />
              <h3 className="font-editorial text-lg font-bold text-[#191817]">
                No Open Talent Opportunities Yet
              </h3>
              <p className="text-xs text-[#6B665E] max-w-md mx-auto">
                Check back soon for new Model 2 Open Talent showcases published by venue hosts and organisers.
              </p>
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
              {talentOpportunities.map((opp) => {
                const existingApp = myTalentApplications.find(
                  (a) => a.eventId === opp.id && a.status !== "withdrawn"
                );
                return (
                  <div
                    key={opp.id}
                    className="bg-white rounded-2xl border border-[#E8E5DC] p-5 shadow-2xs flex flex-col justify-between gap-4"
                  >
                    <div className="space-y-2">
                      <div className="flex items-start justify-between gap-3">
                        <div>
                          <span className="inline-block px-2 py-0.5 rounded-full text-[10px] font-mono uppercase bg-[#F4F2EC] text-[#5A554D] mb-1.5">
                            {opp.artForm} · Open Talent
                          </span>
                          <h3 className="font-editorial text-lg font-bold text-[#191817]">
                            {opp.title}
                          </h3>
                        </div>
                        {existingApp && (
                          <Badge variant={existingApp.status === "accepted" ? "status" : existingApp.status === "rejected" ? "outline" : "terracotta"}>
                            {existingApp.status.replace("_", " ")}
                          </Badge>
                        )}
                      </div>
                      <div className="flex flex-wrap items-center gap-3 text-xs text-[#6B665E]">
                        <span className="flex items-center gap-1">
                          <CalendarIcon size={13} />
                          {opp.date} · {opp.time}
                        </span>
                        <span className="flex items-center gap-1">
                          <MapPinIcon size={13} />
                          {opp.location.venueName}, {opp.location.city}
                        </span>
                        <span className="flex items-center gap-1">
                          <UsersIcon size={13} />
                          {opp.seats.available}/{opp.seats.total} seats
                        </span>
                      </div>
                      <p className="text-xs text-[#5A554D] line-clamp-2">
                        {opp.description}
                      </p>
                    </div>
                    <div className="flex items-center justify-end gap-2 pt-3 border-t border-[#F4F2EC]">
                      <button
                        type="button"
                        onClick={() => setSelectedOpportunity(opp)}
                        className="px-3.5 py-2 rounded-xl border border-[#E8E5DC] text-xs font-medium text-[#191817] hover:bg-[#F4F2EC] transition-colors"
                      >
                        View Details
                      </button>
                      {existingApp ? (
                        <button
                          type="button"
                          onClick={() => setSelectedApplication(existingApp)}
                          className="px-3.5 py-2 rounded-xl bg-[#EDF5ED] text-[#2D6638] text-xs font-semibold"
                        >
                          Applied ({existingApp.status})
                        </button>
                      ) : (
                        <button
                          type="button"
                          onClick={() => setApplyingOpportunity(opp)}
                          className="px-4 py-2 rounded-xl bg-[#191817] hover:bg-[#C85A32] text-white text-xs font-semibold transition-colors"
                        >
                          Apply Now
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* TAB: MY TALENT APPLICATIONS */}
      {activeTab === "applications" && (
        <div className="space-y-4">
          {myTalentApplications.length === 0 ? (
            <div className="bg-white rounded-3xl border border-[#E8E5DC] p-10 text-center space-y-2">
              <TicketIcon size={28} className="mx-auto text-[#8E897F]" />
              <h3 className="font-editorial text-lg font-bold text-[#191817]">
                No Talent Applications Submitted
              </h3>
              <p className="text-xs text-[#6B665E]">
                Browse the Open Talent tab to apply to upcoming community showcases.
              </p>
            </div>
          ) : (
            <div className="space-y-3">
              {myTalentApplications.map((app) => (
                <div
                  key={app.id}
                  className="bg-white rounded-2xl border border-[#E8E5DC] p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
                >
                  <div className="space-y-1">
                    <div className="flex items-center gap-2 flex-wrap">
                      <h4 className="font-editorial text-base font-bold text-[#191817]">
                        {app.eventTitle || app.eventId}
                      </h4>
                      <Badge variant={app.status === "accepted" ? "status" : app.status === "rejected" || app.status === "withdrawn" ? "outline" : "terracotta"}>
                        {app.status.replace("_", " ")}
                      </Badge>
                    </div>
                    <p className="text-xs text-[#6B665E]">
                      Art Form: {app.artForm} · Applied {app.appliedAt}
                    </p>
                    {app.statusReason && (
                      <p className="text-xs text-[#5A554D] italic">
                        Note: {app.statusReason}
                      </p>
                    )}
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <button
                      type="button"
                      onClick={() => setSelectedApplication(app)}
                      className="px-3.5 py-2 rounded-xl border border-[#E8E5DC] text-xs font-medium text-[#191817] hover:bg-[#F4F2EC]"
                    >
                      Details
                    </button>
                    {app.status !== "withdrawn" && app.status !== "rejected" && (
                      <button
                        type="button"
                        onClick={() => setWithdrawingApplication(app)}
                        className="px-3.5 py-2 rounded-xl border border-red-200 text-xs font-medium text-red-700 hover:bg-red-50"
                      >
                        Withdraw
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* TAB 2: CONFIRMED GIGS */}
      {activeTab === "gigs" && (
        <section id="upcoming-gigs" className="space-y-6 animate-in fade-in duration-200">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="font-editorial text-xl sm:text-2xl font-medium text-[#191817]">
                Upcoming Confirmed Gigs
              </h2>
              <p className="text-xs text-[#6B665E]">
                Confirmed stage dates with verified participation and live ticket reservations.
              </p>
            </div>
            <Badge variant="status" size="sm">
              Live Season
            </Badge>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            {upcomingGigs.map((gig) => (
              <SharedEventCard
                key={gig.id}
                event={gig}
                userRole="performer"
                onViewDetails={(e) => setSelectedGigModal(e)}
                onViewHistory={(e) => setHistoryEvent(e)}
              />
            ))}
          </div>

          {upcomingGigs.length === 0 && (
            <div className="p-12 text-center bg-white rounded-2xl border border-dashed border-[#E8E5DC] space-y-3">
              <CalendarIcon size={32} className="mx-auto text-[#8E897F]" />
              <h3 className="font-editorial text-lg text-[#191817]">No upcoming gigs confirmed yet</h3>
              <p className="text-xs text-[#6B665E]">
                Once a venue host approves your pitch, your confirmed gig will appear here with live seat availability.
              </p>
            </div>
          )}
        </section>
      )}

      {/* TAB 3: LAUNCHED EVENTS */}
      {activeTab === "launched" && (
        <section className="space-y-6 animate-in fade-in duration-200">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="font-editorial text-xl sm:text-2xl font-medium text-[#191817]">
                Launched Events Featuring You
              </h2>
              <p className="text-xs text-[#6B665E]">
                Active live showcases featuring your confirmed participation, ticket pricing, and cause pledge rates.
              </p>
            </div>
            <button
              onClick={() => setIsCreateCommunityOpen(true)}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-full bg-[#191817] text-white hover:bg-[#C85A32] text-xs font-medium transition-colors"
            >
              <PlusIcon size={14} /> Launch Community Event
            </button>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {upcomingGigs.map((evt) => (
              <SharedEventCard
                key={evt.id}
                event={evt}
                userRole="performer"
                onViewDetails={(e) => setSelectedGigModal(e)}
                onViewHistory={(e) => setHistoryEvent(e)}
              />
            ))}
          </div>

          {upcomingGigs.length === 0 && (
            <div className="p-12 text-center bg-white rounded-2xl border border-dashed border-[#E8E5DC] space-y-3">
              <TicketIcon size={32} className="mx-auto text-[#8E897F]" />
              <h3 className="font-editorial text-lg text-[#191817]">No launched events active</h3>
              <p className="text-xs text-[#6B665E]">
                Events scheduled with your confirmed participation will be listed here.
              </p>
            </div>
          )}
        </section>
      )}

      {/* TAB 4: PITCH OPPORTUNITIES (STAGES) */}
      {activeTab === "stages" && (
        <section id="available-stages" className="space-y-6 animate-in fade-in duration-200">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="font-editorial text-xl sm:text-2xl font-medium text-[#191817]">
                Discover Stage Pitch Opportunities
              </h2>
              <p className="text-xs text-[#6B665E]">
                Venues currently accepting performance requests, acoustic riders, and seasonal collaborations ({venues.length} spaces available).
              </p>
            </div>
            <Badge variant="status" size="sm">
              Venue Directory
            </Badge>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
            {venues.map((venue) => {
              const hasActivePitch = activePitchedVenueIds.has(venue.id);

              return (
                <div
                  key={venue.id}
                  onClick={() => setSelectedVenueModal(venue)}
                  className="bg-white p-4 rounded-2xl border border-[#E8E5DC] shadow-2xs hover:shadow-xs hover:border-[#C85A32]/60 transition-all flex flex-col justify-between cursor-pointer group"
                  title="Click to view acoustic specifications & host policy"
                >
                  <div>
                    <div className="relative aspect-[16/10] rounded-xl overflow-hidden mb-3 bg-[#191817]">
                      <VenueImage
                        src={venue.imageUrl}
                        alt={venue.name}
                        venueId={venue.id}
                        venueName={venue.name}
                        venueType={venue.venueType}
                        fill
                        className="object-cover"
                      />
                      <div className="absolute top-2 left-2 flex items-center gap-1">
                        <span className="text-[10px] font-semibold bg-black/60 text-white px-2 py-0.5 rounded-full">
                          {venue.capacity.formatted}
                        </span>
                        {hasActivePitch && (
                          <span className="text-[10px] font-semibold bg-[#C85A32] text-white px-2 py-0.5 rounded-full">
                            Pitch Active
                          </span>
                        )}
                      </div>
                    </div>
                    <h4 className="font-medium text-sm text-[#191817] line-clamp-1">
                      {venue.name}
                    </h4>
                    <div className="text-xs text-[#8E897F] line-clamp-1">
                      {venue.location.city} · {venue.venueType}
                    </div>
                    <div className="text-[11px] text-[#2D6638] font-medium mt-1">
                      {venue.availabilityNotice}
                    </div>
                  </div>

                  <div className="pt-3 mt-3 border-t border-[#F4F2EC]">
                    {hasActivePitch ? (
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          setActiveTab("pitches");
                        }}
                        type="button"
                        className="w-full py-1.5 text-xs font-semibold rounded-lg bg-[#FAF4EB] text-[#A66E2E] border border-[#ECD9BA] hover:bg-[#F5EAD4] transition-colors"
                      >
                        Pitch Active · View Status
                      </button>
                    ) : (
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          handleOpenPitch(venue.id);
                        }}
                        type="button"
                        className="w-full py-1.5 text-xs font-medium rounded-lg bg-[#F4F2EC] hover:bg-[#C85A32] hover:text-white text-[#191817] transition-colors"
                      >
                        Pitch Rider
                      </button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      )}

      {/* TAB 5: PERFORMANCE HISTORY */}
      {activeTab === "history" && (
        <section className="bg-white p-6 sm:p-8 rounded-2xl border border-[#E8E5DC] shadow-2xs space-y-6 animate-in fade-in duration-200">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <div>
              <h2 className="font-editorial text-xl font-medium text-[#191817]">
                Performance History & Settlement Record
              </h2>
              <p className="text-xs text-[#6B665E]">
                Past showcases and social impact contributions (explicitly simulated demonstration figures).
              </p>
            </div>
            <Badge variant="outline" size="sm">
              Simulated Ledger
            </Badge>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-[#E8E5DC] text-[#8E897F] font-mono uppercase text-[10px]">
                  <th className="py-2.5 font-medium">Date</th>
                  <th className="py-2.5 font-medium">Show Title</th>
                  <th className="py-2.5 font-medium">Venue</th>
                  <th className="py-2.5 font-medium">Audience</th>
                  <th className="py-2.5 font-medium">Simulated Performer Net (85%)</th>
                  <th className="py-2.5 font-medium">Simulated Cause Contribution</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F4F2EC] text-[#5A554D]">
                <tr>
                  <td className="py-3 font-mono">Nov 12, 2026</td>
                  <td className="py-3 font-medium text-[#191817]">Raga Bhairav Dawn Recital</td>
                  <td className="py-3">The Sunken Garden Pavilion</td>
                  <td className="py-3">180 attendees</td>
                  <td className="py-3 font-semibold text-[#191817]">₹38,250 (Simulated)</td>
                  <td className="py-3 text-[#2D6638] font-medium">₹6,750 (Delta Melody)</td>
                </tr>
                <tr>
                  <td className="py-3 font-mono">Oct 28, 2026</td>
                  <td className="py-3 font-medium text-[#191817]">Baroque & Sitar Dialogue II</td>
                  <td className="py-3">The Vault Amphitheater</td>
                  <td className="py-3">140 attendees</td>
                  <td className="py-3 font-semibold text-[#191817]">₹44,200 (Simulated)</td>
                  <td className="py-3 text-[#2D6638] font-medium">₹7,800 (Riverbank School)</td>
                </tr>
                <tr>
                  <td className="py-3 font-mono">Oct 04, 2026</td>
                  <td className="py-3 font-medium text-[#191817]">Autumn Acoustic Sessions</td>
                  <td className="py-3">Acoustic Cellar at Old Mill</td>
                  <td className="py-3">55 attendees</td>
                  <td className="py-3 font-semibold text-[#191817]">₹38,250 (Simulated)</td>
                  <td className="py-3 text-[#2D6638] font-medium">₹6,750 (Shelter Stories)</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* Create Pitch Modal */}
      <CreateRequestModal
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        preselectedVenueId={preselectedVenueId}
        onSuccessToast={(title) => handleToast(`Performance pitch '${title}' was successfully submitted!`)}
      />

      {/* Request Details & History Modal */}
      {detailsModalReq && (
        <RequestDetailsModal
          request={detailsModalReq}
          isOpen={true}
          onClose={() => setDetailsModalReq(null)}
          onEdit={() => {
            setEditModalReq(detailsModalReq);
            setDetailsModalReq(null);
          }}
          onWithdraw={() => {
            setWithdrawModalReq(detailsModalReq);
            setDetailsModalReq(null);
          }}
          onResubmit={() => {
            handleResubmit(detailsModalReq);
            setDetailsModalReq(null);
          }}
          onDuplicate={() => {
            handleDuplicate(detailsModalReq);
            setDetailsModalReq(null);
          }}
          viewerRole="performer"
        />
      )}

      {/* Edit Request Modal */}
      {editModalReq && (
        <EditRequestModal
          request={editModalReq}
          isOpen={true}
          onClose={() => setEditModalReq(null)}
          onSaved={(title) => handleToast(`Pitch '${title}' alterations saved successfully.`)}
        />
      )}

      {/* Withdraw Confirmation Modal */}
      {withdrawModalReq && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60 backdrop-blur-xs animate-in fade-in">
          <div className="bg-white rounded-3xl border border-[#E8E5DC] shadow-2xl max-w-md w-full p-6 text-[#191817]">
            <h3 className="font-editorial text-xl font-bold mb-2">
              Withdraw Performance Pitch?
            </h3>
            <p className="text-xs text-[#6B665E] leading-relaxed mb-6">
              Are you sure you want to withdraw <strong>&lsquo;{withdrawModalReq.title}&rsquo;</strong>? The venue host will be notified, and this pitch will no longer be considered for scheduling. You can duplicate it as a new pitch later if needed.
            </p>
            <div className="flex items-center justify-end gap-3">
              <button
                type="button"
                onClick={() => setWithdrawModalReq(null)}
                className="px-4 py-2 rounded-xl text-xs font-medium text-[#6B665E] hover:text-[#191817]"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={confirmWithdraw}
                disabled={isWithdrawing}
                className="px-4 py-2 rounded-xl bg-red-600 hover:bg-red-700 text-white text-xs font-semibold shadow-xs transition-colors"
              >
                {isWithdrawing ? "Withdrawing..." : "Confirm Withdrawal"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Venue Details Modal */}
      {selectedVenueModal && (
        <VenueDetailsModal
          venue={selectedVenueModal}
          isOpen={true}
          onClose={() => setSelectedVenueModal(null)}
          onPitch={(vId) => handleOpenPitch(vId)}
          viewerRole="performer"
        />
      )}

      {/* Gig Event Details Modal */}
      {selectedGigModal && (
        <EventDetailsModal
          event={selectedGigModal}
          isOpen={true}
          onClose={() => setSelectedGigModal(null)}
          isAlreadyBooked={true}
        />
      )}

      {/* Create Event Modal for Model 3 Cause-Driven Community Art */}
      <CreateEventModal
        isOpen={isCreateCommunityOpen}
        onClose={() => setIsCreateCommunityOpen(false)}
        initialModel="model_3_cause_driven"
        onSuccessToast={(title) => {
          handleToast(`Community Performance '${title}' successfully launched!`);
        }}
      />

      {historyEvent && (
        <EventHistoryModal
          eventId={historyEvent.id}
          eventTitle={historyEvent.title}
          isOpen={true}
          onClose={() => setHistoryEvent(null)}
        />
      )}

      <OpportunityDetailsModal
        opportunity={selectedOpportunity}
        isOpen={!!selectedOpportunity}
        onClose={() => setSelectedOpportunity(null)}
        onApply={(opp) => {
          setSelectedOpportunity(null);
          setApplyingOpportunity(opp);
        }}
      />

      <ApplyTalentModal
        opportunity={applyingOpportunity}
        isOpen={!!applyingOpportunity}
        onClose={() => setApplyingOpportunity(null)}
        onSuccess={(app) =>
          handleToast(`Open Talent application submitted for '${app.eventTitle || "showcase"}'.`)
        }
      />

      <TalentApplicationDetailsModal
        application={selectedApplication}
        isOpen={!!selectedApplication}
        onClose={() => setSelectedApplication(null)}
        onWithdraw={(app) => {
          setSelectedApplication(null);
          setWithdrawingApplication(app);
        }}
      />

      <WithdrawTalentApplicationModal
        application={withdrawingApplication}
        isOpen={!!withdrawingApplication}
        onClose={() => setWithdrawingApplication(null)}
        onSuccess={() => handleToast("Talent application withdrawn.")}
      />
    </div>
  );
}
