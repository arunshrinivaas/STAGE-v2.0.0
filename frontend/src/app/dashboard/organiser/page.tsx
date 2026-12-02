"use client";

import React, { useState } from "react";
import {
  PlusIcon,
  ShieldCheckIcon,
  CheckCircleIcon,
  DownloadIcon,
  FileTextIcon,
  TicketIcon,
  CalendarIcon,
  MapPinIcon,
  UsersIcon,
  ClockIcon,
  CheckIcon,
  XIcon,
  SparklesIcon,
} from "@/components/ui/Icons";
import { Badge } from "@/components/ui/Badge";
import { CreateCampaignModal } from "@/components/dashboard/CreateCampaignModal";
import { EditCampaignModal } from "@/components/dashboard/EditCampaignModal";
import { CampaignActionModal, CampaignActionType } from "@/components/dashboard/CampaignActionModal";
import { CampaignHistoryModal } from "@/components/dashboard/CampaignHistoryModal";
import { CreateEventModal } from "@/components/dashboard/CreateEventModal";
import { EditEventModal } from "@/components/dashboard/EditEventModal";
import { CancelEventModal } from "@/components/dashboard/CancelEventModal";
import { EventHistoryModal } from "@/components/dashboard/EventHistoryModal";
import { SharedEventCard } from "@/components/ui/SharedEventCard";
import { EventDetailsModal } from "@/components/dashboard/EventDetailsModal";
import { LedgerDetailsModal } from "@/components/dashboard/LedgerDetailsModal";
import { RequestDetailsModal } from "@/components/requests/RequestDetailsModal";
import { ReturnRequestModal } from "@/components/requests/ReturnRequestModal";
import { OrganiserImpactFlowCopilot } from "@/components/dashboard/OrganiserImpactFlowCopilot";
import { useStageStore } from "@/context/StageStoreContext";
import { LedgerEntry, PerformanceEvent, PerformanceRequest, SocialCause } from "@/types";

export default function CauseOrganiserDashboardPage() {
  const { causes, ledger, events, requests, updateRequestStatus, currentUser, refreshData } = useStageStore();
  const [activeTab, setActiveTab] = useState<"campaigns" | "events" | "pitches" | "ledger">("campaigns");

  // Modals state
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [editingCause, setEditingCause] = useState<SocialCause | null>(null);
  const [actionCause, setActionCause] = useState<SocialCause | null>(null);
  const [actionType, setActionType] = useState<CampaignActionType | null>(null);
  const [historyCause, setHistoryCause] = useState<SocialCause | null>(null);
  const [isCreateEventOpen, setIsCreateEventOpen] = useState(false);
  const [selectedLedgerEntry, setSelectedLedgerEntry] = useState<LedgerEntry | null>(null);
  const [selectedEventModal, setSelectedEventModal] = useState<PerformanceEvent | null>(null);
  const [editingEvent, setEditingEvent] = useState<PerformanceEvent | null>(null);
  const [cancellingEvent, setCancellingEvent] = useState<PerformanceEvent | null>(null);
  const [historyEvent, setHistoryEvent] = useState<PerformanceEvent | null>(null);
  const [detailsModalReq, setDetailsModalReq] = useState<PerformanceRequest | null>(null);
  const [returnModalReq, setReturnModalReq] = useState<PerformanceRequest | null>(null);

  // Filters state
  const [eventModelFilter, setEventModelFilter] = useState<"all" | "model_1_commercial" | "model_2_open_talent" | "model_3_cause_driven">("all");
  const [pitchStatusFilter, setPitchStatusFilter] = useState<"all" | "pending" | "approved" | "returned" | "rejected">("all");
  const [campaignFilter, setCampaignFilter] = useState<"all" | "active" | "paused" | "withdrawn">("all");

  const [preFillData, setPreFillData] = useState<{
    title?: string;
    focusArea?: string;
    targetAmount?: number;
    description?: string;
  } | undefined>(undefined);
  const [toastMessage, setToastMessage] = useState<string | null>(null);
  const [impactSummaryGenerated, setImpactSummaryGenerated] = useState(false);

  const totalRaised = causes.reduce((sum, c) => sum + c.currentAmount, 0);

  // Deterministic impact formulas
  const violinsCount = Math.max(1, Math.floor(totalRaised / 8000));
  const therapyHours = Math.max(10, Math.floor(totalRaised / 1500));
  const masterBardsCount = Math.max(1, Math.floor(totalRaised / 25000));
  const solarRigsCount = Math.max(1, Math.floor(totalRaised / 120000));

  // Filtered lists
  const filteredEvents = events.filter((evt) => {
    if (eventModelFilter === "all") return true;
    return evt.eventModel === eventModelFilter;
  });

  const filteredPitches = requests.filter((req) => {
    if (pitchStatusFilter === "all") return true;
    return req.status === pitchStatusFilter;
  });

  const filteredCauses = causes.filter((cause) => {
    if (campaignFilter === "all") return true;
    const status = cause.status || "active";
    return status === campaignFilter;
  });

  const handleCampaignCreated = (title: string) => {
    setToastMessage(`Campaign '${title}' published! Artists can now pledge ticket percentages.`);
    setTimeout(() => setToastMessage(null), 5000);
  };

  const handleDownloadLedger = () => {
    setToastMessage("Simulated Ledger Export: STAGE_Impact_Ledger_2026.csv generated.");
    setTimeout(() => setToastMessage(null), 5000);
  };

  const handleApprovePitch = async (id: string, title: string) => {
    try {
      await updateRequestStatus(id, "approved", "Approved by Organiser for upcoming showcase series.");
      setToastMessage(`Pitch '${title}' approved! Added to scheduled showcases.`);
      setTimeout(() => setToastMessage(null), 5000);
    } catch {
      setToastMessage("Failed to approve pitch.");
    }
  };

  const handleDeclinePitch = async (id: string, title: string) => {
    try {
      await updateRequestStatus(id, "rejected", "Declined by Organiser due to seasonal programming schedule.");
      setToastMessage(`Pitch '${title}' declined.`);
      setTimeout(() => setToastMessage(null), 5000);
    } catch {
      setToastMessage("Failed to decline pitch.");
    }
  };

  const pendingPitchesCount = requests.filter((r) => r.status === "pending").length;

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

      {/* Organiser Header Summary */}
      <div className="bg-white rounded-2xl border border-[#E8E5DC] p-6 sm:p-8 shadow-2xs">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-6">
          <div className="space-y-1">
            <div className="flex items-center gap-2">
              <h1 className="font-editorial text-2xl sm:text-3xl font-medium text-[#191817]">
                Social Impact & Campaign Operations
              </h1>
              <Badge variant="status" size="sm">
                <ShieldCheckIcon size={11} /> Verified Partner
              </Badge>
            </div>
            <p className="text-xs font-mono text-[#8E897F]">
              {currentUser?.name || "Delta Melody Foundation"} & Allied Cultural Alliances
            </p>
            <p className="text-xs sm:text-sm text-[#5A554D] max-w-2xl leading-relaxed pt-1">
              Curate campaigns, program verified Model 1, 2, and 3 showcases, and review artist collaboration proposals directly allocating proceeds to grassroots pools.
            </p>
          </div>

          <div className="flex items-center gap-3">
            <button
              onClick={() => setIsCreateEventOpen(true)}
              type="button"
              className="inline-flex items-center justify-center gap-2 px-5 py-3 rounded-full bg-[#C85A32] text-white hover:bg-[#B34D28] font-medium text-xs sm:text-sm transition-colors shadow-2xs"
            >
              <TicketIcon size={16} />
              <span>Launch Event</span>
            </button>
            <button
              onClick={() => setIsCreateOpen(true)}
              type="button"
              className="inline-flex items-center justify-center gap-2 px-5 py-3 rounded-full bg-[#191817] text-white hover:bg-[#C85A32] font-medium text-xs sm:text-sm transition-colors shadow-2xs"
            >
              <PlusIcon size={16} />
              <span>Create Campaign</span>
            </button>
          </div>
        </div>

        {/* Global Impact Numbers */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 pt-6 mt-6 border-t border-[#F4F2EC]">
          <button
            type="button"
            onClick={() => setActiveTab("ledger")}
            className="text-left p-3 -m-3 rounded-xl hover:bg-[#F4F2EC]/60 transition-all focus:outline-none focus:ring-2 focus:ring-[#C85A32]/30 group cursor-pointer"
            title="View settlement transfer ledger"
          >
            <div className="text-[11px] font-mono uppercase text-[#8E897F] group-hover:text-[#191817] flex items-center justify-between">
              <span className="flex items-center gap-1">
                <span>Total Mobilized</span>
                <span className="text-[9px] lowercase text-[#8E897F]">(simulated)</span>
              </span>
              <span className="text-[10px] text-[#C85A32] opacity-0 group-hover:opacity-100 transition-opacity">↓ View</span>
            </div>
            <div className="font-editorial text-2xl font-bold text-[#191817] mt-0.5">
              ₹{totalRaised.toLocaleString()}
            </div>
          </button>

          <button
            type="button"
            onClick={() => setActiveTab("campaigns")}
            className="text-left p-3 -m-3 rounded-xl hover:bg-[#F4F2EC]/60 transition-all focus:outline-none focus:ring-2 focus:ring-[#C85A32]/30 group cursor-pointer"
            title="View grassroots campaign pools"
          >
            <div className="text-[11px] font-mono uppercase text-[#8E897F] group-hover:text-[#C85A32] flex items-center justify-between">
              <span>Active Campaigns</span>
              <span className="text-[10px] text-[#C85A32] opacity-0 group-hover:opacity-100 transition-opacity">↓ View</span>
            </div>
            <div className="font-editorial text-2xl font-bold text-[#C85A32] mt-0.5">
              {causes.length} Active
            </div>
          </button>

          <button
            type="button"
            onClick={() => setActiveTab("events")}
            className="text-left p-3 -m-3 rounded-xl hover:bg-[#F4F2EC]/60 transition-all focus:outline-none focus:ring-2 focus:ring-[#C85A32]/30 group cursor-pointer"
            title="View launched showcases"
          >
            <div className="text-[11px] font-mono uppercase text-[#8E897F] group-hover:text-[#191817] flex items-center justify-between">
              <span>My Showcases</span>
              <span className="text-[10px] text-[#8E897F] opacity-0 group-hover:opacity-100 transition-opacity">↓ View</span>
            </div>
            <div className="font-editorial text-2xl font-bold text-[#191817] mt-0.5">
              {events.length} Events
            </div>
          </button>

          <button
            type="button"
            onClick={() => setActiveTab("pitches")}
            className="text-left p-3 -m-3 rounded-xl hover:bg-[#F4F2EC]/60 transition-all focus:outline-none focus:ring-2 focus:ring-[#C85A32]/30 group cursor-pointer"
            title="View collaboration requests"
          >
            <div className="text-[11px] font-mono uppercase text-[#8E897F] flex items-center justify-between">
              <span>Incoming Pitches</span>
              {pendingPitchesCount > 0 && (
                <span className="text-[10px] font-bold text-[#C85A32] bg-[#FBF0EB] px-1.5 py-0.5 rounded-full">
                  {pendingPitchesCount} New
                </span>
              )}
            </div>
            <div className="font-editorial text-2xl font-bold text-[#2D6638] mt-0.5">
              {requests.length} Proposals
            </div>
          </button>
        </div>
      </div>

      {/* Primary Role Navigation Tabs */}
      <div className="flex border-b border-[#E8E5DC] gap-6 text-sm">
        <button
          onClick={() => setActiveTab("campaigns")}
          className={`pb-3 font-medium transition-colors relative flex items-center gap-2 ${
            activeTab === "campaigns"
              ? "text-[#C85A32] font-semibold"
              : "text-[#6B665E] hover:text-[#191817]"
          }`}
        >
          <span>My Campaigns</span>
          <span className="px-2 py-0.5 rounded-full bg-[#F4F2EC] text-xs font-mono text-[#5A554D]">
            {causes.length}
          </span>
          {activeTab === "campaigns" && (
            <div className="absolute bottom-0 left-0 right-0 h-0.5 bg-[#C85A32]" />
          )}
        </button>

        <button
          onClick={() => setActiveTab("events")}
          className={`pb-3 font-medium transition-colors relative flex items-center gap-2 ${
            activeTab === "events"
              ? "text-[#C85A32] font-semibold"
              : "text-[#6B665E] hover:text-[#191817]"
          }`}
        >
          <span>My Events & Showcases</span>
          <span className="px-2 py-0.5 rounded-full bg-[#F4F2EC] text-xs font-mono text-[#5A554D]">
            {events.length}
          </span>
          {activeTab === "events" && (
            <div className="absolute bottom-0 left-0 right-0 h-0.5 bg-[#C85A32]" />
          )}
        </button>

        <button
          onClick={() => setActiveTab("pitches")}
          className={`pb-3 font-medium transition-colors relative flex items-center gap-2 ${
            activeTab === "pitches"
              ? "text-[#C85A32] font-semibold"
              : "text-[#6B665E] hover:text-[#191817]"
          }`}
        >
          <span>Pitches & Proposals</span>
          <span className={`px-2 py-0.5 rounded-full text-xs font-mono ${
            pendingPitchesCount > 0 ? "bg-[#FBF0EB] text-[#C85A32] font-bold" : "bg-[#F4F2EC] text-[#5A554D]"
          }`}>
            {requests.length}
          </span>
          {activeTab === "pitches" && (
            <div className="absolute bottom-0 left-0 right-0 h-0.5 bg-[#C85A32]" />
          )}
        </button>

        <button
          onClick={() => setActiveTab("ledger")}
          className={`pb-3 font-medium transition-colors relative flex items-center gap-2 ${
            activeTab === "ledger"
              ? "text-[#C85A32] font-semibold"
              : "text-[#6B665E] hover:text-[#191817]"
          }`}
        >
          <span>Contribution Ledger</span>
          <span className="px-2 py-0.5 rounded-full bg-[#F4F2EC] text-xs font-mono text-[#5A554D]">
            {ledger.length}
          </span>
          {activeTab === "ledger" && (
            <div className="absolute bottom-0 left-0 right-0 h-0.5 bg-[#C85A32]" />
          )}
        </button>
      </div>

      {/* TAB 1: CAMPAIGNS */}
      {activeTab === "campaigns" && (
        <div className="space-y-8 animate-in fade-in duration-200">
          <OrganiserImpactFlowCopilot
            onPreFillCampaignModal={(title, focus, target, desc) => {
              setPreFillData({
                title,
                focusArea: focus,
                targetAmount: target,
                description: desc,
              });
              setIsCreateOpen(true);
            }}
          />

          <section id="active-campaigns" className="space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div>
                <h2 className="font-editorial text-xl sm:text-2xl font-medium text-[#191817]">
                  My Campaigns & Funding Pools
                </h2>
                <p className="text-xs text-[#6B665E]">
                  Transparent grassroots social impact initiatives fueled by live performance pledges.
                </p>
              </div>

              {/* Status Filter */}
              <div className="flex items-center gap-1.5 bg-[#F4F2EC] p-1 rounded-xl text-xs overflow-x-auto">
                {(["all", "active", "paused", "withdrawn"] as const).map((tab) => (
                  <button
                    key={tab}
                    onClick={() => setCampaignFilter(tab)}
                    className={`px-3 py-1.5 rounded-lg capitalize transition-colors ${
                      campaignFilter === tab
                        ? "bg-white text-[#191817] font-semibold shadow-2xs"
                        : "text-[#6B665E] hover:text-[#191817]"
                    }`}
                  >
                    {tab}
                  </button>
                ))}
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              {filteredCauses.map((cause) => {
                const percentage = Math.min(
                  100,
                  Math.round((cause.currentAmount / cause.targetAmount) * 100)
                );
                const causeStatus = cause.status || "active";
                const isWithdrawn = causeStatus === "withdrawn";
                const isPaused = causeStatus === "paused";

                return (
                  <div
                    key={cause.id}
                    className={`bg-white rounded-2xl border p-6 shadow-2xs flex flex-col justify-between space-y-4 transition-all ${
                      isWithdrawn
                        ? "border-[#E8E5DC] opacity-80 bg-white/70"
                        : isPaused
                        ? "border-[#FDE68A] bg-[#FFFDF7]"
                        : "border-[#E8E5DC]"
                    }`}
                  >
                    <div className="space-y-3">
                      <div className="flex items-center justify-between flex-wrap gap-2">
                        <div className="flex items-center gap-2">
                          <Badge variant="dark" size="sm">
                            {cause.focusArea}
                          </Badge>
                          <Badge
                            variant={
                              causeStatus === "active"
                                ? "status"
                                : causeStatus === "paused"
                                ? "demo"
                                : "terracotta"
                            }
                            size="sm"
                          >
                            {causeStatus.toUpperCase()}
                          </Badge>
                        </div>
                        <span className="text-xs font-mono text-[#8E897F]">
                          {cause.linkedPerformancesCount} Linked Events
                        </span>
                      </div>

                      <h3
                        className={`font-editorial text-xl font-medium ${
                          isWithdrawn
                            ? "text-[#6B665E] line-through decoration-[#8E897F]/60"
                            : "text-[#191817]"
                        }`}
                      >
                        {cause.title}
                      </h3>

                      {cause.tagline && (
                        <p className="text-xs text-[#C85A32] font-medium leading-snug line-clamp-1">
                          {cause.tagline}
                        </p>
                      )}

                      <p className="text-xs text-[#5A554D] leading-relaxed line-clamp-2">
                        {cause.description}
                      </p>

                      <div className="pt-2 space-y-1.5">
                        <div className="flex justify-between items-baseline text-xs">
                          <span className="font-semibold text-sm text-[#191817]">
                            {cause.currency}{cause.currentAmount.toLocaleString()} (Simulated)
                          </span>
                          <span className="text-[#8E897F]">
                            of {cause.currency}{cause.targetAmount.toLocaleString()} ({percentage}%)
                          </span>
                        </div>

                        <div className="w-full bg-[#F4F2EC] rounded-full h-2 overflow-hidden border border-[#E8E5DC]">
                          <div
                            className={`h-full rounded-full transition-all duration-700 ${
                              isWithdrawn
                                ? "bg-[#8E897F]"
                                : isPaused
                                ? "bg-[#D97706]"
                                : "bg-[#C85A32]"
                            }`}
                            style={{ width: `${percentage}%` }}
                          />
                        </div>
                      </div>

                      {/* Status Warnings */}
                      {isPaused && (
                        <div className="p-2.5 rounded-xl bg-[#FFFBEB] border border-[#FDE68A] text-xs text-[#92400E] flex items-center gap-1.5">
                          <span className="w-1.5 h-1.5 rounded-full bg-[#D97706] shrink-0" />
                          <span>Contributions currently paused. Event links temporarily blocked.</span>
                        </div>
                      )}

                      {isWithdrawn && (
                        <div className="p-2.5 rounded-xl bg-[#FDF0ED] border border-[#F8D2C9] text-xs text-[#C53030] flex items-center gap-1.5">
                          <span className="w-1.5 h-1.5 rounded-full bg-[#C53030] shrink-0" />
                          <span>Campaign permanently withdrawn. Closed to donations and edits.</span>
                        </div>
                      )}
                    </div>

                    <div className="pt-3 border-t border-[#F4F2EC] flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 text-xs">
                      <span className="text-[#8E897F]">
                        Organised by {cause.organizer.name}
                      </span>

                      {/* Campaign Actions */}
                      <div className="flex items-center flex-wrap gap-1.5 self-end sm:self-auto">
                        {!isWithdrawn && (
                          <button
                            type="button"
                            onClick={() => setEditingCause(cause)}
                            className="px-2.5 py-1 rounded-full border border-[#D5D1C6] text-[#191817] hover:border-[#C85A32] hover:text-[#C85A32] text-[11px] font-medium transition-colors"
                          >
                            Edit
                          </button>
                        )}

                        {causeStatus === "active" && (
                          <button
                            type="button"
                            onClick={() => {
                              setActionCause(cause);
                              setActionType("pause");
                            }}
                            className="px-2.5 py-1 rounded-full border border-amber-300 text-amber-700 hover:bg-amber-50 text-[11px] font-medium transition-colors"
                          >
                            Pause
                          </button>
                        )}

                        {causeStatus === "paused" && (
                          <button
                            type="button"
                            onClick={() => {
                              setActionCause(cause);
                              setActionType("resume");
                            }}
                            className="px-2.5 py-1 rounded-full border border-green-300 text-green-700 hover:bg-green-50 text-[11px] font-medium transition-colors"
                          >
                            Resume
                          </button>
                        )}

                        {!isWithdrawn && (
                          <button
                            type="button"
                            onClick={() => {
                              setActionCause(cause);
                              setActionType("withdraw");
                            }}
                            className="px-2.5 py-1 rounded-full border border-red-200 text-red-600 hover:bg-red-50 text-[11px] font-medium transition-colors"
                          >
                            Withdraw
                          </button>
                        )}

                        <button
                          type="button"
                          onClick={() => setHistoryCause(cause)}
                          className="px-2.5 py-1 rounded-full bg-[#191817] text-white hover:bg-[#C85A32] text-[11px] font-medium transition-colors"
                        >
                          History
                        </button>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          </section>
        </div>
      )}

      {/* TAB 2: MY EVENTS & SHOWCASES */}
      {activeTab === "events" && (
        <div className="space-y-6 animate-in fade-in duration-200">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <h2 className="font-editorial text-xl sm:text-2xl font-medium text-[#191817]">
                My Events & Launched Showcases
              </h2>
              <p className="text-xs text-[#6B665E]">
                Published cultural performances across Model 1 (Commercial), Model 2 (Open Talent), and Model 3 (Cause-Driven).
              </p>
            </div>

            {/* Model Filter Pills */}
            <div className="flex flex-wrap items-center gap-1.5 bg-[#F4F2EC] p-1 rounded-xl text-xs">
              {[
                { id: "all", label: "All Models" },
                { id: "model_1_commercial", label: "Model 1: Commercial" },
                { id: "model_2_open_talent", label: "Model 2: Open Talent" },
                { id: "model_3_cause_driven", label: "Model 3: Cause-Driven" },
              ].map((filter) => (
                <button
                  key={filter.id}
                  onClick={() => setEventModelFilter(filter.id as any)}
                  className={`px-3 py-1.5 rounded-lg transition-colors ${
                    eventModelFilter === filter.id
                      ? "bg-white text-[#191817] font-semibold shadow-2xs"
                      : "text-[#6B665E] hover:text-[#191817]"
                  }`}
                >
                  {filter.label}
                </button>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {filteredEvents.map((evt) => (
              <SharedEventCard
                key={evt.id}
                event={evt}
                userRole="organiser"
                onViewDetails={(e) => setSelectedEventModal(e)}
                onEdit={(e) => setEditingEvent(e)}
                onCancel={(e) => setCancellingEvent(e)}
                onViewHistory={(e) => setHistoryEvent(e)}
              />
            ))}
          </div>

          {filteredEvents.length === 0 && (
            <div className="p-12 text-center bg-white rounded-2xl border border-dashed border-[#E8E5DC] space-y-3">
              <TicketIcon size={32} className="mx-auto text-[#8E897F]" />
              <h3 className="font-editorial text-lg text-[#191817]">No events found</h3>
              <p className="text-xs text-[#6B665E]">
                No showcases match the selected model filter.
              </p>
              <button
                onClick={() => setIsCreateEventOpen(true)}
                className="inline-flex items-center gap-2 px-4 py-2 rounded-full bg-[#C85A32] text-white text-xs font-medium hover:bg-[#B34D28] transition-colors"
              >
                <PlusIcon size={14} /> Launch Event Now
              </button>
            </div>
          )}
        </div>
      )}

      {/* TAB 3: PITCHES & COLLABORATION REQUESTS */}
      {activeTab === "pitches" && (
        <div className="space-y-6 animate-in fade-in duration-200">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <h2 className="font-editorial text-xl sm:text-2xl font-medium text-[#191817]">
                Pitches & Collaboration Proposals
              </h2>
              <p className="text-xs text-[#6B665E]">
                Review incoming performer pitches, approve showcases, or request technical and scheduling changes.
              </p>
            </div>

            {/* Pitch Status Filters */}
            <div className="flex flex-wrap items-center gap-1.5 bg-[#F4F2EC] p-1 rounded-xl text-xs">
              {[
                { id: "all", label: "All Proposals" },
                { id: "pending", label: "Pending" },
                { id: "approved", label: "Approved" },
                { id: "returned", label: "Changes Requested" },
                { id: "rejected", label: "Declined" },
              ].map((f) => (
                <button
                  key={f.id}
                  onClick={() => setPitchStatusFilter(f.id as any)}
                  className={`px-3 py-1.5 rounded-lg transition-colors ${
                    pitchStatusFilter === f.id
                      ? "bg-white text-[#191817] font-semibold shadow-2xs"
                      : "text-[#6B665E] hover:text-[#191817]"
                  }`}
                >
                  {f.label}
                </button>
              ))}
            </div>
          </div>

          <div className="space-y-4">
            {filteredPitches.map((req) => (
              <div
                key={req.id}
                className="bg-white rounded-2xl border border-[#E8E5DC] p-6 shadow-2xs flex flex-col md:flex-row md:items-center justify-between gap-6 hover:border-[#C85A32]/30 transition-all"
              >
                <div className="space-y-2 max-w-2xl">
                  <div className="flex items-center gap-2">
                    <Badge
                      variant={
                        req.status === "approved"
                          ? "status"
                          : req.status === "pending"
                          ? "terracotta"
                          : req.status === "returned"
                          ? "outline"
                          : "dark"
                      }
                      size="sm"
                    >
                      {req.status === "approved"
                        ? "Approved"
                        : req.status === "pending"
                        ? "Pending Review"
                        : req.status === "returned"
                        ? "Changes Requested"
                        : "Declined"}
                    </Badge>
                    <span className="text-xs font-mono text-[#8E897F]">
                      {req.artForm} · {req.expectedAudienceSize} Expected Audience
                    </span>
                  </div>

                  <h3 className="font-editorial text-xl font-medium text-[#191817]">
                    {req.title}
                  </h3>

                  <p className="text-xs text-[#5A554D] line-clamp-2">
                    {req.description}
                  </p>

                  <div className="flex flex-wrap items-center gap-4 text-xs text-[#6B665E] pt-1">
                    <span className="flex items-center gap-1.5">
                      <CalendarIcon size={13} className="text-[#8E897F]" />
                      {req.date} at {req.time}
                    </span>
                    <span className="flex items-center gap-1.5">
                      <MapPinIcon size={13} className="text-[#8E897F]" />
                      {req.venueName || req.preferredLocation}
                    </span>
                    <span className="font-medium text-[#191817]">
                      Artist: {req.performerName} ({req.performerHandle})
                    </span>
                  </div>

                  {req.reviewNote && (
                    <div className="p-2.5 rounded-xl bg-[#F4F2EC] text-[11px] text-[#5A554D] border border-[#E8E5DC] mt-2">
                      <span className="font-semibold text-[#191817]">Note: </span>
                      {req.reviewNote}
                    </div>
                  )}
                </div>

                {/* Review Action Buttons */}
                <div className="flex md:flex-col items-center gap-2 self-end md:self-center shrink-0">
                  <button
                    onClick={() => setDetailsModalReq(req)}
                    className="w-full px-4 py-2 rounded-full border border-[#E8E5DC] text-xs font-medium text-[#191817] hover:bg-[#F4F2EC] transition-colors"
                  >
                    View Details
                  </button>

                  {req.status === "pending" && (
                    <>
                      <button
                        onClick={() => handleApprovePitch(req.id, req.title)}
                        className="w-full px-4 py-2 rounded-full bg-[#191817] text-white hover:bg-[#2D6638] text-xs font-medium transition-colors"
                      >
                        Approve
                      </button>
                      <button
                        onClick={() => setReturnModalReq(req)}
                        className="w-full px-4 py-2 rounded-full bg-[#F4F2EC] text-[#191817] hover:bg-[#E8E5DC] text-xs font-medium transition-colors"
                      >
                        Request Changes
                      </button>
                      <button
                        onClick={() => handleDeclinePitch(req.id, req.title)}
                        className="w-full px-4 py-2 rounded-full border border-[#E8E5DC] text-xs font-medium text-red-600 hover:bg-red-50 transition-colors"
                      >
                        Decline
                      </button>
                    </>
                  )}
                </div>
              </div>
            ))}

            {filteredPitches.length === 0 && (
              <div className="p-12 text-center bg-white rounded-2xl border border-dashed border-[#E8E5DC] space-y-3">
                <FileTextIcon size={32} className="mx-auto text-[#8E897F]" />
                <h3 className="font-editorial text-lg text-[#191817]">No pitches match this filter</h3>
                <p className="text-xs text-[#6B665E]">
                  Performer collaboration requests submitted to this organiser will appear here.
                </p>
              </div>
            )}
          </div>
        </div>
      )}

      {/* TAB 4: CONTRIBUTION LEDGER */}
      {activeTab === "ledger" && (
        <div className="space-y-8 animate-in fade-in duration-200">
          {/* Section: Deterministic Impact Summary Generator */}
          <section className="bg-white p-6 sm:p-8 rounded-2xl border border-[#E8E5DC] shadow-2xs space-y-6">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div>
                <div className="flex items-center gap-2">
                  <h2 className="font-editorial text-xl font-medium text-[#191817]">
                    Deterministic Real-World Impact Calculator
                  </h2>
                  <Badge variant="terracotta" size="sm">
                    Formula-Driven
                  </Badge>
                </div>
                <p className="text-xs text-[#6B665E] mt-0.5">
                  Calculated deterministically from total pool (₹{totalRaised.toLocaleString()}) using standardized unit allocation formulas.
                </p>
              </div>

              <div className="flex items-center gap-2.5">
                <button
                  onClick={() => setImpactSummaryGenerated(true)}
                  type="button"
                  className="px-4 py-2 rounded-full bg-[#191817] text-white hover:bg-[#C85A32] text-xs font-medium transition-colors"
                >
                  {impactSummaryGenerated ? "Recalculate Outcomes" : "Calculate Real-World Impact"}
                </button>
                <button
                  onClick={handleDownloadLedger}
                  type="button"
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-full bg-white text-[#191817] hover:bg-[#F4F2EC] border border-[#E8E5DC] text-xs font-medium transition-colors"
                >
                  <DownloadIcon size={14} />
                  <span>Export Ledger</span>
                </button>
              </div>
            </div>

            {impactSummaryGenerated ? (
              <div className="space-y-4 animate-in fade-in">
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 pt-2">
                  <div className="p-4 rounded-xl bg-[#FAF4EB] border border-[#ECD9BA] space-y-1">
                    <div className="font-editorial text-3xl font-bold text-[#A66E2E]">
                      {violinsCount} Violins
                    </div>
                    <div className="text-xs font-medium text-[#191817]">
                      Delivered to Schools
                    </div>
                    <p className="text-[11px] text-[#6B665E] leading-relaxed">
                      Formula: ⌊₹{totalRaised.toLocaleString()} / ₹8,000⌋ student violin & harmonium kits delivered.
                    </p>
                  </div>

                  <div className="p-4 rounded-xl bg-[#EDF5ED] border border-[#CFE4CF] space-y-1">
                    <div className="font-editorial text-3xl font-bold text-[#2D6638]">
                      {therapyHours} Hours
                    </div>
                    <div className="text-xs font-medium text-[#191817]">
                      Adolescent Therapy
                    </div>
                    <p className="text-[11px] text-[#6B665E] leading-relaxed">
                      Formula: ⌊₹{totalRaised.toLocaleString()} / ₹1,500⌋ weekly expressive drama workshop hours.
                    </p>
                  </div>

                  <div className="p-4 rounded-xl bg-[#FBF0EB] border border-[#F5DACD] space-y-1">
                    <div className="font-editorial text-3xl font-bold text-[#C85A32]">
                      {masterBardsCount} Master Bards
                    </div>
                    <div className="text-xs font-medium text-[#191817]">
                      Dignified Residencies
                    </div>
                    <p className="text-[11px] text-[#6B665E] leading-relaxed">
                      Formula: ⌊₹{totalRaised.toLocaleString()} / ₹25,000⌋ heritage artist stipends & live studio recordings.
                    </p>
                  </div>

                  <div className="p-4 rounded-xl bg-[#F4F2EC] border border-[#E8E5DC] space-y-1">
                    <div className="font-editorial text-3xl font-bold text-[#191817]">
                      {solarRigsCount} Solar Rigs
                    </div>
                    <div className="text-xs font-medium text-[#191817]">
                      Zero-Emission Stages
                    </div>
                    <p className="text-[11px] text-[#6B665E] leading-relaxed">
                      Formula: ⌊₹{totalRaised.toLocaleString()} / ₹120,000⌋ mobile solar battery sound systems deployed.
                    </p>
                  </div>
                </div>

                <div className="p-3 bg-[#F4F2EC] rounded-xl text-[11px] text-[#6B665E] flex items-center justify-between">
                  <span>Verified unit formulas: ₹8k/instrument · ₹1.5k/workshop hr · ₹25k/bard stipend · ₹120k/solar rig</span>
                  <Badge variant="status" size="sm">Deterministic Formula</Badge>
                </div>
              </div>
            ) : (
              <div className="p-6 rounded-xl bg-[#F4F2EC]/50 border border-dashed border-[#D5D1C6] text-center space-y-2">
                <FileTextIcon size={24} className="mx-auto text-[#8E897F]" />
                <p className="text-xs text-[#6B665E]">
                  Click <strong>Calculate Real-World Impact</strong> to compute tangible outcomes dynamically from the ₹{totalRaised.toLocaleString()} impact pool.
                </p>
              </div>
            )}
          </section>

          {/* Section: Transparent Contribution Allocation Ledger */}
          <section id="settlement-ledger" className="bg-white p-6 sm:p-8 rounded-2xl border border-[#E8E5DC] shadow-2xs space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
              <div>
                <h2 className="font-editorial text-xl font-medium text-[#191817]">
                  Transparent Contribution Ledger
                </h2>
                <p className="text-xs text-[#6B665E]">
                  Simulated real-time record of ticket pledge transfers and voluntary donations. Click any entry to inspect its allocation breakdown and verification details.
                </p>
              </div>
              <Badge variant="outline" size="sm">
                Simulated Platform Ledger
              </Badge>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-[#E8E5DC] text-[#8E897F] font-mono uppercase text-[10px]">
                    <th className="py-2.5 font-medium">Date</th>
                    <th className="py-2.5 font-medium">Cause Target</th>
                    <th className="py-2.5 font-medium">Event & Performer</th>
                    <th className="py-2.5 font-medium">Tickets</th>
                    <th className="py-2.5 font-medium">Gross Proceeds</th>
                    <th className="py-2.5 font-medium">Pledge %</th>
                    <th className="py-2.5 font-medium">Transferred to Pool</th>
                    <th className="py-2.5 font-medium text-right">Audit</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#F4F2EC] text-[#5A554D]">
                  {ledger.map((entry) => (
                    <tr
                      key={entry.id}
                      onClick={() => setSelectedLedgerEntry(entry)}
                      className="hover:bg-[#FBF0EB]/40 transition-colors cursor-pointer group"
                      title="Click to inspect ledger record & allocation breakdown"
                    >
                      <td className="py-3 font-mono">{entry.date}</td>
                      <td className="py-3 font-medium text-[#191817] group-hover:text-[#C85A32]">{entry.causeTitle}</td>
                      <td className="py-3">
                        <div className="text-[#191817] font-medium">{entry.eventTitle}</div>
                        <div className="text-[10px] text-[#8E897F]">{entry.performerName}</div>
                      </td>
                      <td className="py-3">{entry.ticketsSold} passes</td>
                      <td className="py-3">₹{entry.grossProceeds.toLocaleString()} (Simulated)</td>
                      <td className="py-3 font-medium text-[#C85A32]">{entry.pledgedPercentage}%</td>
                      <td className="py-3 font-semibold text-[#2D6638]">
                        ₹{entry.impactAmount.toLocaleString()} (Simulated)
                      </td>
                      <td className="py-3 text-right">
                        <span className="text-[10px] text-[#C85A32] font-medium opacity-0 group-hover:opacity-100 transition-opacity">
                          Inspect →
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}

      {/* Create Campaign Modal */}
      <CreateCampaignModal
        isOpen={isCreateOpen}
        onClose={() => {
          setIsCreateOpen(false);
          setPreFillData(undefined);
        }}
        onSuccessToast={handleCampaignCreated}
        initialValues={preFillData}
      />

      {/* Create Event Modal for Model 1, 2, 3 */}
      <CreateEventModal
        isOpen={isCreateEventOpen}
        onClose={() => setIsCreateEventOpen(false)}
        onSuccessToast={(title) => {
          setToastMessage(`Event '${title}' successfully launched!`);
          setTimeout(() => setToastMessage(null), 5000);
        }}
      />

      {/* Event Details Modal */}
      {selectedEventModal && (
        <EventDetailsModal
          event={selectedEventModal}
          isOpen={true}
          onClose={() => setSelectedEventModal(null)}
        />
      )}

      {editingEvent && (
        <EditEventModal
          event={editingEvent}
          isOpen={true}
          onClose={() => setEditingEvent(null)}
          onSuccess={async (updated) => {
            await refreshData();
            setToastMessage(`Showcase '${updated.title}' updated successfully.`);
            setTimeout(() => setToastMessage(null), 4000);
          }}
          onCancelEvent={(evt) => setCancellingEvent(evt)}
        />
      )}

      {/* Edit Campaign Modal */}
      {editingCause && (
        <EditCampaignModal
          cause={editingCause}
          isOpen={true}
          onClose={() => setEditingCause(null)}
          onSuccess={(updated) => {
            setToastMessage(`Campaign '${updated.title}' updated successfully.`);
            setTimeout(() => setToastMessage(null), 4000);
          }}
        />
      )}

      {/* Campaign Action Modal (Pause, Resume, Withdraw) */}
      {actionCause && actionType && (
        <CampaignActionModal
          cause={actionCause}
          action={actionType}
          isOpen={true}
          onClose={() => {
            setActionCause(null);
            setActionType(null);
          }}
          onSuccess={(updated, action) => {
            const verb = action === "pause" ? "paused" : action === "resume" ? "resumed" : "withdrawn";
            setToastMessage(`Campaign '${updated.title}' has been ${verb}.`);
            setTimeout(() => setToastMessage(null), 5000);
          }}
        />
      )}

      {/* Campaign History Modal */}
      {historyCause && (
        <CampaignHistoryModal
          cause={historyCause}
          isOpen={true}
          onClose={() => setHistoryCause(null)}
        />
      )}

      {/* Cancel Event Modal */}
      <CancelEventModal
        event={cancellingEvent}
        isOpen={Boolean(cancellingEvent)}
        onClose={() => setCancellingEvent(null)}
        onCancelled={(updated) => {
          setToastMessage(`Showcase '${updated.title}' was cancelled.`);
          setTimeout(() => setToastMessage(null), 5000);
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

      {/* Request Details Modal */}
      {detailsModalReq && (
        <RequestDetailsModal
          request={detailsModalReq}
          isOpen={true}
          onClose={() => setDetailsModalReq(null)}
          viewerRole="organiser"
          onApprove={() => {
            handleApprovePitch(detailsModalReq.id, detailsModalReq.title);
            setDetailsModalReq(null);
          }}
          onRequestChanges={() => {
            const req = detailsModalReq;
            setDetailsModalReq(null);
            setReturnModalReq(req);
          }}
          onDecline={() => {
            handleDeclinePitch(detailsModalReq.id, detailsModalReq.title);
            setDetailsModalReq(null);
          }}
        />
      )}

      {/* Return Request Modal */}
      {returnModalReq && (
        <ReturnRequestModal
          request={returnModalReq}
          isOpen={true}
          onClose={() => setReturnModalReq(null)}
          onReturned={(title) => {
            setToastMessage(`Changes requested on pitch '${title}'.`);
            setTimeout(() => setToastMessage(null), 5000);
          }}
        />
      )}

      {/* Ledger Transaction Details Modal */}
      {selectedLedgerEntry && (
        <LedgerDetailsModal
          entry={selectedLedgerEntry}
          isOpen={true}
          onClose={() => setSelectedLedgerEntry(null)}
        />
      )}
    </div>
  );
}
