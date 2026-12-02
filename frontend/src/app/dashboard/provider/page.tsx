"use client";

import React, { useState, useEffect, useCallback } from "react";
import { VenueImage } from "@/components/ui/VenueImage";
import {
  BuildingIcon,
  PlusIcon,
  CheckIcon,
  XIcon,
  CalendarIcon,
  UsersIcon,
  CheckCircleIcon,
  ClockIcon,
  SparklesIcon,
  TicketIcon,
} from "@/components/ui/Icons";
import { Badge } from "@/components/ui/Badge";
import { AddVenueModal } from "@/components/dashboard/AddVenueModal";
import { RequestDetailsModal } from "@/components/requests/RequestDetailsModal";
import { ReturnRequestModal } from "@/components/requests/ReturnRequestModal";
import { VenueDetailsModal } from "@/components/dashboard/VenueDetailsModal";
import { EventDetailsModal } from "@/components/dashboard/EventDetailsModal";
import { EventHistoryModal } from "@/components/dashboard/EventHistoryModal";
import { ProviderAiDecisionSupport } from "@/components/dashboard/ProviderAiDecisionSupport";
import { useStageStore } from "@/context/StageStoreContext";
import { api } from "@/services/api";
import { PerformanceRequest, StageVenue, PerformanceEvent, TalentApplication } from "@/types";

export default function StageProviderDashboardPage() {
  const { venues, requests, events, updateRequestStatus, currentUser, refreshTalentOpportunities } = useStageStore();
  const [activeTab, setActiveTab] = useState<"venues" | "pitches" | "talent" | "bookings" | "history">("pitches");
  const [isAddVenueOpen, setIsAddVenueOpen] = useState(false);
  const [toastMessage, setToastMessage] = useState<string | null>(null);

  // Open Talent Opportunity & Application state
  const [myOpportunities, setMyOpportunities] = useState<PerformanceEvent[]>([]);
  const [incomingTalentApps, setIncomingTalentApps] = useState<TalentApplication[]>([]);
  const [isCreateOppOpen, setIsCreateOppOpen] = useState(false);
  const [editingOpp, setEditingOpp] = useState<PerformanceEvent | null>(null);
  const [oppForm, setOppForm] = useState({
    title: "",
    artForm: "Music",
    date: "2027-07-15",
    time: "18:30",
    venueId: "",
    totalSeats: 40,
    ticketingType: "free_rsvp" as "free_rsvp" | "open_walkin",
    description: "",
  });
  const [isSavingOpp, setIsSavingOpp] = useState(false);

  // Modals for Request details, Return for Changes, and Venue details
  const [detailsModalReq, setDetailsModalReq] = useState<PerformanceRequest | null>(null);
  const [returnModalReq, setReturnModalReq] = useState<PerformanceRequest | null>(null);
  const [selectedVenueModal, setSelectedVenueModal] = useState<StageVenue | null>(null);
  const [selectedEventModal, setSelectedEventModal] = useState<PerformanceEvent | null>(null);
  const [historyEvent, setHistoryEvent] = useState<PerformanceEvent | null>(null);
  const [filterStatus, setFilterStatus] = useState<"all" | "pending" | "returned" | "approved" | "rejected">("all");

  // Scope to provider's managed venues (with fallback for demo persona Priya Sanghavi / Heritage Arts Trust)
  const isHeritageOrAdmin = !currentUser || currentUser.role === "admin" || currentUser.id === "usr-heritage" || currentUser.name.includes("Priya");
  const providerVenues = venues.filter((v) =>
    (currentUser && v.host.name === currentUser.name) ||
    (isHeritageOrAdmin && (v.id === "venue-01" || v.id === "venue-02" || v.host.name.includes("Priya") || v.host.name.includes("Heritage")))
  );
  const providerVenueIds = new Set(providerVenues.map((v) => v.id));
  const providerVenueNames = new Set(providerVenues.map((v) => v.name));

  // Scope incoming requests to provider's venues
  const incomingRequests = requests.filter((r) =>
    (r.venueId ? providerVenueIds.has(r.venueId) : false) || (isHeritageOrAdmin && (!r.venueId || r.venueId === "venue-01" || r.venueId === "venue-02"))
  );
  const pendingRequests = incomingRequests.filter((r) => r.status === "pending");

  const filteredRequests = incomingRequests.filter((r) => {
    if (filterStatus === "all") return true;
    return r.status === filterStatus;
  });

  // Scope events scheduled at provider's venues
  const providerEvents = events.filter((e) =>
    providerVenueNames.has(e.location.venueName) || (isHeritageOrAdmin && (e.location.venueName.includes("Vault") || e.location.venueName.includes("Heritage") || e.location.venueName.includes("Mill")))
  );

  // Dynamic calculations across hosted events
  const totalAudienceHosted = providerEvents.reduce(
    (sum, e) => sum + (e.seats.total - e.seats.available),
    0
  );
  const simulatedHostFees = 45000 + Math.round(totalAudienceHosted * 150);

  const handleApprove = async (id: string, title: string, note?: string) => {
    try {
      await updateRequestStatus(id, "approved", note || "Approved by venue host. Technical sound check scheduled.");
      setToastMessage(`Request '${title}' approved! Added to scheduled performances.`);
      setTimeout(() => setToastMessage(null), 5000);
    } catch {
      setToastMessage("Failed to approve request.");
    }
  };

  const handleReject = async (id: string, title: string, note?: string) => {
    try {
      await updateRequestStatus(id, "rejected", note || "Declined: Date conflict or capacity constraints.");
      setToastMessage(`Request '${title}' declined.`);
      setTimeout(() => setToastMessage(null), 5000);
    } catch {
      setToastMessage("Failed to decline request.");
    }
  };

  const handleReturn = async (id: string, title: string, note?: string) => {
    try {
      await updateRequestStatus(id, "returned", note || "Returned for technical rider clarification or alternate date.");
      setToastMessage(`Request '${title}' returned to performer for adjustment.`);
      setTimeout(() => setToastMessage(null), 5000);
    } catch {
      setToastMessage("Failed to return request.");
    }
  };

  const handleVenueAdded = (name: string) => {
    setToastMessage(`Venue '${name}' added to your active spaces.`);
    setTimeout(() => setToastMessage(null), 5000);
  };

  const loadTalentData = useCallback(async () => {
    if (!currentUser || !["provider", "organiser", "admin"].includes(currentUser.role)) return;
    try {
      const [opps, apps] = await Promise.all([
        api.getMyTalentOpportunities(),
        api.getIncomingTalentApplications(),
      ]);
      setMyOpportunities(opps || []);
      setIncomingTalentApps(apps || []);
    } catch {
      // Ignore unauthorized or network glitches during initial mount
    }
  }, [currentUser]);

  useEffect(() => {
    loadTalentData();
  }, [loadTalentData]);

  const openCreateOpp = () => {
    setEditingOpp(null);
    const defaultVenue = providerVenues[0];
    setOppForm({
      title: "",
      artForm: "Music",
      date: "2027-07-15",
      time: "18:30",
      venueId: defaultVenue?.id || "",
      totalSeats: 40,
      ticketingType: "free_rsvp",
      description: "",
    });
    setIsCreateOppOpen(true);
  };

  const openEditOpp = (opp: PerformanceEvent) => {
    setEditingOpp(opp);
    const matchedVenue = providerVenues.find((v) => v.name === opp.location.venueName);
    setOppForm({
      title: opp.title,
      artForm: opp.artForm,
      date: opp.date,
      time: opp.time,
      venueId: matchedVenue?.id || providerVenues[0]?.id || "",
      totalSeats: opp.seats.total,
      ticketingType: (opp.ticketing_type as "free_rsvp" | "open_walkin") || "free_rsvp",
      description: opp.description || "",
    });
    setIsCreateOppOpen(true);
  };

  const handleSaveOpportunity = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!oppForm.title.trim()) return;
    setIsSavingOpp(true);
    try {
      const chosenVenue = providerVenues.find((v) => v.id === oppForm.venueId) || providerVenues[0];
      if (editingOpp) {
        await api.updateEvent(editingOpp.id, {
          title: oppForm.title.trim(),
          date: oppForm.date,
          time: oppForm.time,
          total_seats: Number(oppForm.totalSeats),
          description: oppForm.description.trim(),
        });
        setToastMessage(`Open Talent opportunity '${oppForm.title}' updated.`);
      } else {
        await api.createEvent({
          title: oppForm.title.trim(),
          artForm: oppForm.artForm,
          date: oppForm.date,
          time: oppForm.time,
          venueId: chosenVenue?.id,
          venueName: chosenVenue?.name,
          city: chosenVenue?.location?.city || "Kolkata",
          totalSeats: Number(oppForm.totalSeats),
          eventModel: "model_2_open_talent",
          ticketingType: oppForm.ticketingType,
          description: oppForm.description.trim(),
        });
        setToastMessage(`Open Talent opportunity '${oppForm.title}' published.`);
      }
      setIsCreateOppOpen(false);
      await Promise.all([loadTalentData(), refreshTalentOpportunities()]);
    } catch (err: any) {
      setToastMessage(err?.message || "Failed to save Open Talent opportunity.");
    } finally {
      setIsSavingOpp(false);
      setTimeout(() => setToastMessage(null), 5000);
    }
  };

  const handleToggleOppPublish = async (opp: PerformanceEvent) => {
    const nextStatus = opp.status === "unpublished" ? "scheduled" : "unpublished";
    try {
      await api.updateEvent(opp.id, {
        status: nextStatus,
        reason: nextStatus === "unpublished" ? "Unpublished by venue provider" : "Published by venue provider",
      });
      setToastMessage(
        nextStatus === "unpublished"
          ? `Opportunity '${opp.title}' unpublished.`
          : `Opportunity '${opp.title}' published.`
      );
      await Promise.all([loadTalentData(), refreshTalentOpportunities()]);
    } catch (err: any) {
      setToastMessage(err?.message || "Failed to update opportunity status.");
    } finally {
      setTimeout(() => setToastMessage(null), 5000);
    }
  };

  const handleCloseOpportunity = async (opp: PerformanceEvent) => {
    try {
      await api.cancelEvent(opp.id, "Closed by venue provider");
      setToastMessage(`Opportunity '${opp.title}' closed.`);
      await Promise.all([loadTalentData(), refreshTalentOpportunities()]);
    } catch (err: any) {
      setToastMessage(err?.message || "Failed to close opportunity.");
    } finally {
      setTimeout(() => setToastMessage(null), 5000);
    }
  };

  const handleTalentDecision = async (
    app: TalentApplication,
    status: "under_review" | "accepted" | "rejected"
  ) => {
    try {
      await api.updateTalentApplicationStatus(
        app.id,
        status,
        status === "accepted"
          ? "Accepted by venue provider for Open Talent showcase."
          : status === "rejected"
          ? "Declined by venue provider."
          : "Marked under review by venue provider."
      );
      setToastMessage(`Application from ${app.performerName} marked '${status}'.`);
      await loadTalentData();
    } catch (err: any) {
      setToastMessage(err?.message || "Failed to update talent application status.");
    } finally {
      setTimeout(() => setToastMessage(null), 5000);
    }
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

      {/* Provider Header Summary */}
      <div className="bg-white rounded-2xl border border-[#E8E5DC] p-6 sm:p-8 shadow-2xs">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-6">
          <div className="space-y-1">
            <div className="flex items-center gap-2">
              <h1 className="font-editorial text-2xl sm:text-3xl font-medium text-[#191817]">
                Stage Provider Operations
              </h1>
              <Badge variant="status" size="sm">
                Active Host
              </Badge>
            </div>
            <p className="text-xs font-mono text-[#8E897F]">
              {currentUser?.name || "Priya Sanghavi"} · Heritage Arts Trust · {providerVenues.length} Managed Locations
            </p>
            <p className="text-xs sm:text-sm text-[#5A554D] max-w-2xl leading-relaxed pt-1">
              Curate incoming performer riders, schedule acoustic sound checks, request revisions, and manage physical availability across your spaces.
            </p>
          </div>

          <div className="shrink-0">
            <button
              onClick={() => setIsAddVenueOpen(true)}
              type="button"
              className="w-full sm:w-auto inline-flex items-center justify-center gap-2 px-5 py-3 rounded-full bg-[#191817] text-white hover:bg-[#C85A32] font-medium text-xs sm:text-sm transition-colors shadow-2xs"
            >
              <PlusIcon size={16} />
              <span>Add New Venue</span>
            </button>
          </div>
        </div>

        {/* Operational Metrics */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 pt-6 mt-6 border-t border-[#F4F2EC]">
          <button
            type="button"
            onClick={() => setActiveTab("venues")}
            className="text-left p-3 -m-3 rounded-xl hover:bg-[#F4F2EC]/60 transition-all focus:outline-none focus:ring-2 focus:ring-[#C85A32]/30 group cursor-pointer"
            title="View managed performance spaces"
          >
            <div className="text-[11px] font-mono uppercase text-[#8E897F] group-hover:text-[#191817] flex items-center justify-between">
              <span>Managed Stages</span>
              <span className="text-[10px] text-[#C85A32] opacity-0 group-hover:opacity-100 transition-opacity">↓ View</span>
            </div>
            <div className="font-editorial text-2xl font-bold text-[#191817] mt-0.5">
              {providerVenues.length} Spaces
            </div>
          </button>

          <button
            type="button"
            onClick={() => {
              setFilterStatus("pending");
              setActiveTab("pitches");
            }}
            className="text-left p-3 -m-3 rounded-xl hover:bg-[#F4F2EC]/60 transition-all focus:outline-none focus:ring-2 focus:ring-[#C85A32]/30 group cursor-pointer"
            title="Filter pending pitches awaiting host review"
          >
            <div className="text-[11px] font-mono uppercase text-[#8E897F] group-hover:text-[#C85A32] flex items-center justify-between">
              <span>Pending Pitches</span>
              <span className="text-[10px] text-[#C85A32] opacity-0 group-hover:opacity-100 transition-opacity">↓ Review</span>
            </div>
            <div className="font-editorial text-2xl font-bold text-[#C85A32] mt-0.5">
              {pendingRequests.length} Waiting
            </div>
          </button>

          <button
            type="button"
            onClick={() =>
              setToastMessage(
                `Simulated Host Fees: ₹45,000 baseline reserve + ₹150 facility share per guest hosted across your ${providerVenues.length} stages (${totalAudienceHosted} attendees total).`
              )
            }
            className="text-left p-3 -m-3 rounded-xl hover:bg-[#F4F2EC]/60 transition-all focus:outline-none focus:ring-2 focus:ring-[#C85A32]/30 group cursor-pointer"
            title="Click to view host fee structure"
          >
            <div className="text-[11px] font-mono uppercase text-[#8E897F] flex items-center justify-between">
              <span className="flex items-center gap-1">
                <span>Simulated Fees</span>
                <span className="text-[9px] lowercase text-[#8E897F]">(simulated)</span>
              </span>
              <span className="text-[10px] text-[#8E897F] opacity-0 group-hover:opacity-100 transition-opacity">ℹ Info</span>
            </div>
            <div className="font-editorial text-2xl font-bold text-[#191817] mt-0.5">
              ₹{simulatedHostFees.toLocaleString()}
            </div>
          </button>

          <button
            type="button"
            onClick={() =>
              setToastMessage(
                `Audience Hosted: ${totalAudienceHosted} guests attended performances at your venues with verified check-in procedures.`
              )
            }
            className="text-left p-3 -m-3 rounded-xl hover:bg-[#F4F2EC]/60 transition-all focus:outline-none focus:ring-2 focus:ring-[#C85A32]/30 group cursor-pointer"
            title="Click to view hosted guest metrics"
          >
            <div className="text-[11px] font-mono uppercase text-[#8E897F] flex items-center justify-between">
              <span className="flex items-center gap-1">
                <span>Audience Hosted</span>
                <span className="text-[9px] lowercase text-[#8E897F]">(simulated)</span>
              </span>
              <span className="text-[10px] text-[#2D6638] opacity-0 group-hover:opacity-100 transition-opacity">ℹ Info</span>
            </div>
            <div className="font-editorial text-2xl font-bold text-[#2D6638] mt-0.5">
              {totalAudienceHosted} Guests
            </div>
          </button>
        </div>
      </div>

      {/* Provider AI Decision Support */}
      <ProviderAiDecisionSupport
        onRequestApproved={handleApprove}
        onRequestRejected={handleReject}
        onRequestReturned={handleReturn}
      />

      {/* Primary Role Navigation Tabs */}
      <div className="flex border-b border-[#E8E5DC] gap-6 text-sm overflow-x-auto">
        <button
          onClick={() => setActiveTab("pitches")}
          className={`pb-3 font-medium transition-colors relative flex items-center gap-2 shrink-0 ${
            activeTab === "pitches"
              ? "text-[#C85A32] font-semibold"
              : "text-[#6B665E] hover:text-[#191817]"
          }`}
        >
          <span>Incoming Stage Requests</span>
          <span className={`px-2 py-0.5 rounded-full text-xs font-mono ${
            pendingRequests.length > 0 ? "bg-[#FBF0EB] text-[#C85A32] font-bold" : "bg-[#F4F2EC] text-[#5A554D]"
          }`}>
            {incomingRequests.length}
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
            {myOpportunities.length}
          </span>
          {activeTab === "talent" && (
            <div className="absolute bottom-0 left-0 right-0 h-0.5 bg-[#C85A32]" />
          )}
        </button>

        <button
          onClick={() => setActiveTab("venues")}
          className={`pb-3 font-medium transition-colors relative flex items-center gap-2 shrink-0 ${
            activeTab === "venues"
              ? "text-[#C85A32] font-semibold"
              : "text-[#6B665E] hover:text-[#191817]"
          }`}
        >
          <span>My Venues & Spaces</span>
          <span className="px-2 py-0.5 rounded-full bg-[#F4F2EC] text-xs font-mono text-[#5A554D]">
            {providerVenues.length}
          </span>
          {activeTab === "venues" && (
            <div className="absolute bottom-0 left-0 right-0 h-0.5 bg-[#C85A32]" />
          )}
        </button>

        <button
          onClick={() => setActiveTab("bookings")}
          className={`pb-3 font-medium transition-colors relative flex items-center gap-2 shrink-0 ${
            activeTab === "bookings"
              ? "text-[#C85A32] font-semibold"
              : "text-[#6B665E] hover:text-[#191817]"
          }`}
        >
          <span>Approved Bookings & Events</span>
          <span className="px-2 py-0.5 rounded-full bg-[#F4F2EC] text-xs font-mono text-[#5A554D]">
            {providerEvents.length}
          </span>
          {activeTab === "bookings" && (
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
          <span>Booking History</span>
          {activeTab === "history" && (
            <div className="absolute bottom-0 left-0 right-0 h-0.5 bg-[#C85A32]" />
          )}
        </button>
      </div>

      {/* TAB: OPEN TALENT OPPORTUNITIES & APPLICATIONS */}
      {activeTab === "talent" && (
        <section className="space-y-8 animate-in fade-in duration-200">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div>
              <h2 className="font-editorial text-xl sm:text-2xl font-medium text-[#191817]">
                Open Talent Opportunities (Model 2)
              </h2>
              <p className="text-xs text-[#6B665E]">
                Publish free community showcases at your venues and review incoming performer applications.
              </p>
            </div>
            <button
              type="button"
              onClick={openCreateOpp}
              className="inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-full bg-[#191817] hover:bg-[#C85A32] text-white text-xs font-semibold transition-colors"
            >
              <PlusIcon size={14} />
              <span>Create Opportunity</span>
            </button>
          </div>

          {myOpportunities.length === 0 ? (
            <div className="bg-white rounded-3xl border border-[#E8E5DC] p-8 text-center text-xs text-[#6B665E]">
              No Open Talent opportunities published yet. Click &ldquo;Create Opportunity&rdquo; to launch one.
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {myOpportunities.map((opp) => (
                <div
                  key={opp.id}
                  className="bg-white rounded-2xl border border-[#E8E5DC] p-5 space-y-3 shadow-2xs"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <h3 className="font-editorial text-lg font-bold text-[#191817]">
                        {opp.title}
                      </h3>
                      <p className="text-xs text-[#6B665E]">
                        {opp.date} · {opp.time} · {opp.location.venueName} · {opp.seats.available}/{opp.seats.total} seats
                      </p>
                    </div>
                    <Badge
                      variant={
                        opp.status === "cancelled" || opp.status === "completed"
                          ? "outline"
                          : opp.status === "unpublished"
                          ? "terracotta"
                          : "status"
                      }
                    >
                      {opp.status}
                    </Badge>
                  </div>
                  <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-[#F4F2EC]">
                    <button
                      type="button"
                      onClick={() => openEditOpp(opp)}
                      disabled={opp.status === "cancelled"}
                      className="px-3 py-1.5 rounded-lg border border-[#E8E5DC] text-xs font-medium text-[#191817] hover:bg-[#F4F2EC] disabled:opacity-50"
                    >
                      Edit
                    </button>
                    {opp.status !== "cancelled" && opp.status !== "completed" && (
                      <>
                        <button
                          type="button"
                          onClick={() => handleToggleOppPublish(opp)}
                          className="px-3 py-1.5 rounded-lg border border-[#E8E5DC] text-xs font-medium text-[#191817] hover:bg-[#F4F2EC]"
                        >
                          {opp.status === "unpublished" ? "Publish" : "Unpublish"}
                        </button>
                        <button
                          type="button"
                          onClick={() => handleCloseOpportunity(opp)}
                          className="px-3 py-1.5 rounded-lg border border-red-200 text-xs font-medium text-red-700 hover:bg-red-50"
                        >
                          Close
                        </button>
                      </>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}

          <div className="space-y-3">
            <h3 className="font-editorial text-lg font-semibold text-[#191817]">
              Performer Applications ({incomingTalentApps.length})
            </h3>
            {incomingTalentApps.length === 0 ? (
              <div className="bg-white rounded-2xl border border-[#E8E5DC] p-6 text-xs text-[#6B665E]">
                No performer applications received for your opportunities yet.
              </div>
            ) : (
              <div className="space-y-3">
                {incomingTalentApps.map((app) => (
                  <div
                    key={app.id}
                    className="bg-white rounded-2xl border border-[#E8E5DC] p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
                  >
                    <div className="space-y-1">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="font-semibold text-sm text-[#191817]">
                          {app.performerName}
                        </span>
                        <span className="text-xs text-[#8E897F]">{app.performerHandle}</span>
                        <Badge
                          variant={
                            app.status === "accepted"
                              ? "status"
                              : app.status === "rejected" || app.status === "withdrawn"
                              ? "outline"
                              : "terracotta"
                          }
                        >
                          {app.status}
                        </Badge>
                      </div>
                      <p className="text-xs text-[#5A554D]">
                        Opportunity: <strong>{app.eventTitle || app.eventId}</strong> · Art Form: {app.artForm}
                      </p>
                      {app.statement && (
                        <p className="text-xs text-[#6B665E]">{app.statement}</p>
                      )}
                    </div>
                    {app.status !== "withdrawn" && (
                      <div className="flex items-center gap-2 shrink-0">
                        {app.status === "submitted" && (
                          <button
                            type="button"
                            onClick={() => handleTalentDecision(app, "under_review")}
                            className="px-3 py-1.5 rounded-lg border border-[#E8E5DC] text-xs font-medium text-[#191817] hover:bg-[#F4F2EC]"
                          >
                            Review
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => handleTalentDecision(app, "accepted")}
                          className="px-3 py-1.5 rounded-lg bg-[#2D6638] hover:bg-[#23512c] text-white text-xs font-semibold"
                        >
                          Accept
                        </button>
                        <button
                          type="button"
                          onClick={() => handleTalentDecision(app, "rejected")}
                          className="px-3 py-1.5 rounded-lg border border-red-200 text-xs font-medium text-red-700 hover:bg-red-50"
                        >
                          Reject
                        </button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </section>
      )}

      {/* TAB 1: INCOMING STAGE REQUESTS */}
      {activeTab === "pitches" && (
        <section id="incoming-pitches" className="space-y-4 animate-in fade-in duration-200">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div>
              <h2 className="font-editorial text-xl sm:text-2xl font-medium text-[#191817]">
                Incoming Stage Requests & Riders
              </h2>
              <p className="text-xs text-[#6B665E]">
                Review technical riders, approve dates, or request adjustments before clearing sound checks.
              </p>
            </div>

            {/* Filter Pills */}
            <div className="flex flex-wrap items-center gap-1.5 p-1 rounded-xl bg-white border border-[#E8E5DC] text-xs">
              <button
                onClick={() => setFilterStatus("all")}
                className={`px-3 py-1 rounded-lg transition-colors ${
                  filterStatus === "all"
                    ? "bg-[#191817] text-white font-semibold"
                    : "text-[#6B665E] hover:text-[#191817]"
                }`}
              >
                All ({incomingRequests.length})
              </button>
              <button
                onClick={() => setFilterStatus("pending")}
                className={`px-3 py-1 rounded-lg transition-colors ${
                  filterStatus === "pending"
                    ? "bg-[#C85A32] text-white font-semibold"
                    : "text-[#6B665E] hover:text-[#191817]"
                }`}
              >
                Pending ({pendingRequests.length})
              </button>
              <button
                onClick={() => setFilterStatus("returned")}
                className={`px-3 py-1 rounded-lg transition-colors ${
                  filterStatus === "returned"
                    ? "bg-[#6B21A8] text-white font-semibold"
                    : "text-[#6B665E] hover:text-[#191817]"
                }`}
              >
                Changes Requested ({incomingRequests.filter((r) => r.status === "returned").length})
              </button>
              <button
                onClick={() => setFilterStatus("approved")}
                className={`px-3 py-1 rounded-lg transition-colors ${
                  filterStatus === "approved"
                    ? "bg-[#2D6638] text-white font-semibold"
                    : "text-[#6B665E] hover:text-[#191817]"
                }`}
              >
                Approved ({incomingRequests.filter((r) => r.status === "approved").length})
              </button>
            </div>
          </div>

          {filteredRequests.length === 0 ? (
            <div className="p-12 text-center bg-white rounded-2xl border border-dashed border-[#D5D1C6] text-xs text-[#8E897F]">
              No pitches matching &lsquo;{filterStatus}&rsquo;.
            </div>
          ) : (
            <div className="space-y-3">
              {filteredRequests.map((req) => (
                <div
                  key={req.id}
                  className="bg-white p-5 rounded-2xl border border-[#E8E5DC] shadow-2xs hover:border-[#D5D1C6] transition-all flex flex-col md:flex-row md:items-center justify-between gap-4"
                >
                  <div className="space-y-1.5 flex-1 min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="font-semibold text-sm sm:text-base text-[#191817]">
                        {req.title}
                      </span>
                      <Badge variant="default" size="sm">
                        {req.artForm}
                      </Badge>
                      <span className="text-xs text-[#8E897F]">
                        by <strong className="text-[#191817]">{req.performerName}</strong>
                      </span>
                    </div>

                    <div className="flex flex-wrap items-center gap-3 text-xs text-[#6B665E]">
                      <span className="flex items-center gap-1 font-medium text-[#C85A32]">
                        <BuildingIcon size={12} />
                        Target: {req.venueName || "General Open Call"}
                      </span>
                      <span className="flex items-center gap-1">
                        <CalendarIcon size={12} />
                        {req.date} {req.time ? `· ${req.time}` : ""}
                      </span>
                      <span className="flex items-center gap-1">
                        <UsersIcon size={12} />
                        Expected: ~{req.expectedAudienceSize} guests
                      </span>
                      <span className="font-mono text-[11px] text-[#2D6638]">
                        Budget: {req.currency} {req.budget.toLocaleString()}
                      </span>
                    </div>

                    <p className="text-xs text-[#5A554D] italic line-clamp-1 pt-0.5">
                      Rider: &ldquo;{req.description}&rdquo;
                    </p>

                    {req.reviewNote && (
                      <div className="pt-1">
                        <span
                          className={`text-[11px] font-medium px-2.5 py-1 rounded-lg inline-block ${
                            req.status === "returned"
                              ? "bg-[#FAF5FF] text-[#6B21A8] border border-[#E9D5FF]"
                              : req.status === "approved"
                              ? "bg-[#EDF5ED] text-[#2D6638]"
                              : "bg-[#F4F2EC] text-[#5A554D]"
                          }`}
                        >
                          Feedback note: {req.reviewNote}
                        </span>
                      </div>
                    )}
                  </div>

                  {/* Actions or Status */}
                  <div className="shrink-0 flex items-center gap-2 self-start md:self-center">
                    <button
                      type="button"
                      onClick={() => setDetailsModalReq(req)}
                      className="px-3 py-1.5 rounded-full text-xs font-medium text-[#191817] bg-[#F4F2EC] hover:bg-[#ECEAE1] transition-colors"
                    >
                      View Details
                    </button>

                    {req.status === "pending" ? (
                      <>
                        <button
                          onClick={() => handleApprove(req.id, req.title)}
                          type="button"
                          className="inline-flex items-center gap-1 px-3.5 py-1.5 rounded-full text-xs font-semibold bg-[#2D6638] text-white hover:bg-[#23522c] transition-colors shadow-2xs"
                        >
                          <CheckIcon size={13} />
                          <span>Approve</span>
                        </button>
                        <button
                          onClick={() => setReturnModalReq(req)}
                          type="button"
                          className="inline-flex items-center gap-1 px-3 py-1.5 rounded-full text-xs font-semibold bg-[#FAF5FF] text-[#6B21A8] border border-[#E9D5FF] hover:bg-[#F3E8FF] transition-colors"
                        >
                          <ClockIcon size={13} />
                          <span>Request Changes</span>
                        </button>
                        <button
                          onClick={() => handleReject(req.id, req.title)}
                          type="button"
                          className="inline-flex items-center gap-1 px-3 py-1.5 rounded-full text-xs font-semibold bg-white text-[#C53030] border border-[#F8D2C9] hover:bg-[#FDF0ED] transition-colors"
                        >
                          <XIcon size={13} />
                          <span>Decline</span>
                        </button>
                      </>
                    ) : req.status === "returned" ? (
                      <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-[#F5F0FF] text-[#6B21A8] border border-[#E9D5FF]">
                        <ClockIcon size={13} /> Changes Requested
                      </span>
                    ) : req.status === "approved" ? (
                      <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-[#EDF5ED] text-[#2D6638] border border-[#CFE4CF]">
                        <CheckCircleIcon size={13} /> Approved
                      </span>
                    ) : req.status === "withdrawn" ? (
                      <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-[#F4F2EC] text-[#6B665E] border border-[#E8E5DC]">
                        <XIcon size={13} /> Withdrawn
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-[#FDF0ED] text-[#C53030] border border-[#F8D2C9]">
                        <XIcon size={13} /> Declined
                      </span>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {/* TAB 2: MY VENUES & SPACES */}
      {activeTab === "venues" && (
        <section id="listed-spaces" className="space-y-6 animate-in fade-in duration-200">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <div>
              <h2 className="font-editorial text-xl sm:text-2xl font-medium text-[#191817]">
                Managed Venues & Stage Listings
              </h2>
              <p className="text-xs text-[#6B665E]">
                Active performance locations available for artist discovery ({providerVenues.length} spaces listed).
              </p>
            </div>
            <button
              onClick={() => setIsAddVenueOpen(true)}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-full bg-[#191817] text-white hover:bg-[#C85A32] text-xs font-medium transition-colors"
            >
              <PlusIcon size={14} /> Add Space
            </button>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            {providerVenues.map((venue) => (
              <div
                key={venue.id}
                onClick={() => setSelectedVenueModal(venue)}
                className="bg-white rounded-2xl border border-[#E8E5DC] overflow-hidden shadow-2xs hover:border-[#C85A32]/60 hover:shadow-sm transition-all flex flex-col justify-between cursor-pointer group"
                title="Click to view space details, amenities & host policy"
              >
                <div>
                  <div className="relative aspect-[16/8] bg-[#191817]">
                    <VenueImage
                      src={venue.imageUrl}
                      alt={venue.name}
                      venueId={venue.id}
                      venueName={venue.name}
                      venueType={venue.venueType}
                      fill
                      className="object-cover"
                    />
                    <div className="absolute top-3 left-3 flex items-center gap-1.5">
                      <Badge variant="dark" size="sm">
                        {venue.venueType}
                      </Badge>
                      <Badge variant="status" size="sm">
                        Verified Space
                      </Badge>
                    </div>
                    <div className="absolute bottom-3 left-3 right-3 text-white flex items-center justify-between text-xs">
                      <span>{venue.location.neighborhood}, {venue.location.city}</span>
                      <span className="bg-black/50 px-2 py-0.5 rounded-full text-[11px]">
                        {venue.capacity.formatted}
                      </span>
                    </div>
                  </div>

                  <div className="p-5 space-y-3">
                    <h3 className="font-editorial text-xl font-medium text-[#191817]">
                      {venue.name}
                    </h3>

                    <div className="flex flex-wrap gap-1 text-[11px]">
                      {venue.amenities.map((amenity) => (
                        <span
                          key={amenity}
                          className="px-2 py-0.5 rounded bg-[#F4F2EC] text-[#5A554D]"
                        >
                          {amenity}
                        </span>
                      ))}
                    </div>

                    <div className="p-3 bg-[#FAF4EB] rounded-xl text-xs text-[#A66E2E]">
                      <span className="font-semibold">Host Policy: </span>
                      <span>{venue.host.policy}</span>
                    </div>
                  </div>
                </div>

                <div className="p-5 pt-0 border-t border-[#F4F2EC] mt-2">
                  <div className="pt-3 flex items-center justify-between text-xs">
                    <span className="text-[#2D6638] font-medium flex items-center gap-1">
                      <span className="w-1.5 h-1.5 rounded-full bg-[#48BB78] animate-pulse" />
                      {venue.availabilityNotice}
                    </span>
                    <span className="text-xs text-[#C85A32] font-medium hover:underline">
                      Manage Specifications →
                    </span>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* TAB 3: APPROVED BOOKINGS & UPCOMING SHOWCASES */}
      {activeTab === "bookings" && (
        <section className="bg-white p-6 sm:p-8 rounded-2xl border border-[#E8E5DC] shadow-2xs space-y-6 animate-in fade-in duration-200">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <div>
              <h2 className="font-editorial text-xl font-medium text-[#191817]">
                Approved Bookings & Scheduled Showcases
              </h2>
              <p className="text-xs text-[#6B665E]">
                Confirmed calendar of upcoming gigs scheduled at your spaces (all figures explicitly simulated).
              </p>
            </div>
            <Badge variant="outline" size="sm">
              Simulated Facility Share
            </Badge>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-[#E8E5DC] text-[#8E897F] font-mono uppercase text-[10px]">
                  <th className="py-2.5 font-medium">Date</th>
                  <th className="py-2.5 font-medium">Performance Title</th>
                  <th className="py-2.5 font-medium">Venue Space</th>
                  <th className="py-2.5 font-medium">Performer</th>
                  <th className="py-2.5 font-medium">Ticket Sales</th>
                  <th className="py-2.5 font-medium">Simulated Facility Share</th>
                  <th className="py-2.5 font-medium text-right">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F4F2EC] text-[#5A554D]">
                {providerEvents.map((evt) => {
                  const ticketsSold = evt.seats.total - evt.seats.available;
                  const simulatedFacilityShare = Math.round(ticketsSold * 150);
                  return (
                    <tr key={evt.id} className="hover:bg-[#F4F2EC]/40 transition-colors">
                      <td className="py-3 font-mono">{evt.date} · {evt.time}</td>
                      <td className="py-3 font-medium text-[#191817]">{evt.title}</td>
                      <td className="py-3">{evt.location.venueName}</td>
                      <td className="py-3">{evt.performer.name}</td>
                      <td className="py-3">{ticketsSold} / {evt.seats.total} seats</td>
                      <td className="py-3 font-semibold text-[#191817]">
                        ₹{simulatedFacilityShare.toLocaleString()} (Simulated)
                      </td>
                      <td className="py-3 text-right">
                        <div className="flex items-center justify-end gap-2">
                          <button
                            onClick={() => setSelectedEventModal(evt)}
                            className="text-xs text-[#C85A32] font-medium hover:underline"
                          >
                            Details
                          </button>
                          <button
                            onClick={() => setHistoryEvent(evt)}
                            className="text-[11px] text-[#8E897F] hover:text-[#191817] underline"
                          >
                            History
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {providerEvents.length === 0 && (
            <div className="p-12 text-center bg-white rounded-2xl border border-dashed border-[#E8E5DC] space-y-3">
              <CalendarIcon size={32} className="mx-auto text-[#8E897F]" />
              <h3 className="font-editorial text-lg text-[#191817]">No upcoming events at your stages</h3>
              <p className="text-xs text-[#6B665E]">
                Once performer pitches for your venues are approved, scheduled showcases will appear here.
              </p>
            </div>
          )}
        </section>
      )}

      {/* TAB 4: BOOKING HISTORY */}
      {activeTab === "history" && (
        <section className="bg-white p-6 sm:p-8 rounded-2xl border border-[#E8E5DC] shadow-2xs space-y-6 animate-in fade-in duration-200">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <div>
              <h2 className="font-editorial text-xl font-medium text-[#191817]">
                Venue Booking & Facility Payout History
              </h2>
              <p className="text-xs text-[#6B665E]">
                Historical record of performances hosted and facility fee transfers.
              </p>
            </div>
            <Badge variant="outline" size="sm">
              Historical Ledger
            </Badge>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-[#E8E5DC] text-[#8E897F] font-mono uppercase text-[10px]">
                  <th className="py-2.5 font-medium">Date</th>
                  <th className="py-2.5 font-medium">Showcase</th>
                  <th className="py-2.5 font-medium">Space</th>
                  <th className="py-2.5 font-medium">Attendance</th>
                  <th className="py-2.5 font-medium">Facility Payout</th>
                  <th className="py-2.5 font-medium text-right">Settlement</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F4F2EC] text-[#5A554D]">
                <tr>
                  <td className="py-3 font-mono">Nov 14, 2026</td>
                  <td className="py-3 font-medium text-[#191817]">Echoes of the Ghats</td>
                  <td className="py-3">The Vault Amphitheater</td>
                  <td className="py-3">120 guests</td>
                  <td className="py-3 font-semibold text-[#191817]">₹18,000 (Simulated)</td>
                  <td className="py-3 text-right text-[#2D6638] font-medium">Completed</td>
                </tr>
                <tr>
                  <td className="py-3 font-mono">Oct 22, 2026</td>
                  <td className="py-3 font-medium text-[#191817]">Shadows in Concrete</td>
                  <td className="py-3">The Heritage Mill Loft</td>
                  <td className="py-3">85 guests</td>
                  <td className="py-3 font-semibold text-[#191817]">₹12,750 (Simulated)</td>
                  <td className="py-3 text-right text-[#2D6638] font-medium">Completed</td>
                </tr>
                <tr>
                  <td className="py-3 font-mono">Sep 30, 2026</td>
                  <td className="py-3 font-medium text-[#191817]">Monsoon Chamber Strings</td>
                  <td className="py-3">The Heritage Mill Loft</td>
                  <td className="py-3">92 guests</td>
                  <td className="py-3 font-semibold text-[#191817]">₹13,800 (Simulated)</td>
                  <td className="py-3 text-right text-[#2D6638] font-medium">Completed</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* Add Venue Modal */}
      <AddVenueModal
        isOpen={isAddVenueOpen}
        onClose={() => setIsAddVenueOpen(false)}
        onSuccessToast={handleVenueAdded}
      />

      {/* Request Details Modal */}
      {detailsModalReq && (
        <RequestDetailsModal
          request={detailsModalReq}
          isOpen={true}
          onClose={() => setDetailsModalReq(null)}
          onApprove={() => {
            handleApprove(detailsModalReq.id, detailsModalReq.title);
            setDetailsModalReq(null);
          }}
          onDecline={() => {
            handleReject(detailsModalReq.id, detailsModalReq.title);
            setDetailsModalReq(null);
          }}
          onRequestChanges={() => {
            setReturnModalReq(detailsModalReq);
            setDetailsModalReq(null);
          }}
          viewerRole="provider"
        />
      )}

      {/* Return for Changes Modal */}
      {returnModalReq && (
        <ReturnRequestModal
          request={returnModalReq}
          isOpen={true}
          onClose={() => setReturnModalReq(null)}
          onReturned={(title) => setToastMessage(`Revision feedback sent for pitch '${title}'.`)}
        />
      )}

      {/* Venue Details Modal */}
      {selectedVenueModal && (
        <VenueDetailsModal
          venue={selectedVenueModal}
          isOpen={true}
          onClose={() => setSelectedVenueModal(null)}
          viewerRole="provider"
        />
      )}

      {/* Scheduled Event Details Modal */}
      {selectedEventModal && (
        <EventDetailsModal
          event={selectedEventModal}
          isOpen={true}
          onClose={() => setSelectedEventModal(null)}
        />
      )}

      {/* Event Change History Modal */}
      {historyEvent && (
        <EventHistoryModal
          eventId={historyEvent.id}
          eventTitle={historyEvent.title}
          isOpen={true}
          onClose={() => setHistoryEvent(null)}
        />
      )}

      {/* Create / Edit Open Talent Opportunity Modal */}
      {isCreateOppOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60 backdrop-blur-xs">
          <div className="bg-white rounded-3xl border border-[#E8E5DC] shadow-2xl max-w-lg w-full p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="font-editorial text-xl font-bold text-[#191817]">
                {editingOpp ? "Edit Open Talent Opportunity" : "Create Open Talent Opportunity"}
              </h3>
              <button
                type="button"
                onClick={() => setIsCreateOppOpen(false)}
                className="text-[#8E897F] hover:text-[#191817]"
              >
                <XIcon size={18} />
              </button>
            </div>
            <form onSubmit={handleSaveOpportunity} className="space-y-3 text-xs">
              <div>
                <label className="block font-medium text-[#5A554D] mb-1">Opportunity Title</label>
                <input
                  type="text"
                  required
                  value={oppForm.title}
                  onChange={(e) => setOppForm({ ...oppForm, title: e.target.value })}
                  placeholder="e.g. Friday Acoustic Open Mic"
                  className="w-full px-3 py-2 rounded-xl border border-[#E8E5DC]"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-medium text-[#5A554D] mb-1">Art Form</label>
                  <input
                    type="text"
                    required
                    value={oppForm.artForm}
                    onChange={(e) => setOppForm({ ...oppForm, artForm: e.target.value })}
                    className="w-full px-3 py-2 rounded-xl border border-[#E8E5DC]"
                  />
                </div>
                <div>
                  <label className="block font-medium text-[#5A554D] mb-1">Capacity (Seats)</label>
                  <input
                    type="number"
                    min={1}
                    required
                    value={oppForm.totalSeats}
                    onChange={(e) => setOppForm({ ...oppForm, totalSeats: Number(e.target.value) })}
                    className="w-full px-3 py-2 rounded-xl border border-[#E8E5DC]"
                  />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-medium text-[#5A554D] mb-1">Date</label>
                  <input
                    type="date"
                    required
                    value={oppForm.date}
                    onChange={(e) => setOppForm({ ...oppForm, date: e.target.value })}
                    className="w-full px-3 py-2 rounded-xl border border-[#E8E5DC]"
                  />
                </div>
                <div>
                  <label className="block font-medium text-[#5A554D] mb-1">Time</label>
                  <input
                    type="time"
                    required
                    value={oppForm.time}
                    onChange={(e) => setOppForm({ ...oppForm, time: e.target.value })}
                    className="w-full px-3 py-2 rounded-xl border border-[#E8E5DC]"
                  />
                </div>
              </div>
              {!editingOpp && (
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block font-medium text-[#5A554D] mb-1">Venue</label>
                    <select
                      value={oppForm.venueId}
                      onChange={(e) => setOppForm({ ...oppForm, venueId: e.target.value })}
                      className="w-full px-3 py-2 rounded-xl border border-[#E8E5DC] bg-white"
                    >
                      {providerVenues.map((v) => (
                        <option key={v.id} value={v.id}>
                          {v.name}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="block font-medium text-[#5A554D] mb-1">Entry Mode</label>
                    <select
                      value={oppForm.ticketingType}
                      onChange={(e) =>
                        setOppForm({
                          ...oppForm,
                          ticketingType: e.target.value as "free_rsvp" | "open_walkin",
                        })
                      }
                      className="w-full px-3 py-2 rounded-xl border border-[#E8E5DC] bg-white"
                    >
                      <option value="free_rsvp">Free RSVP</option>
                      <option value="open_walkin">Open Walk-in</option>
                    </select>
                  </div>
                </div>
              )}
              <div>
                <label className="block font-medium text-[#5A554D] mb-1">Description</label>
                <textarea
                  rows={3}
                  value={oppForm.description}
                  onChange={(e) => setOppForm({ ...oppForm, description: e.target.value })}
                  placeholder="Describe stage setup, slot duration, and performer guidelines..."
                  className="w-full px-3 py-2 rounded-xl border border-[#E8E5DC]"
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setIsCreateOppOpen(false)}
                  className="px-4 py-2 rounded-xl border border-[#E8E5DC] text-[#6B665E]"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={isSavingOpp}
                  className="px-4 py-2 rounded-xl bg-[#191817] hover:bg-[#C85A32] text-white font-semibold"
                >
                  {isSavingOpp ? "Saving..." : editingOpp ? "Save Changes" : "Publish Opportunity"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
