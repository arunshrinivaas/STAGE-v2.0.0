"use client";

import React, { useState } from "react";
import Image from "next/image";
import {
  CalendarIcon,
  MapPinIcon,
  TicketIcon,
  HeartIcon,
  HeartFilledIcon,
  SearchIcon,
  CheckCircleIcon,
  QrCodeIcon,
  ClockIcon,
  UsersIcon,
  ShieldCheckIcon,
} from "@/components/ui/Icons";
import { Badge } from "@/components/ui/Badge";
import { DigitalPassModal } from "@/components/dashboard/DigitalPassModal";
import { CancelBookingModal } from "@/components/dashboard/CancelBookingModal";
import { EventDetailsModal } from "@/components/dashboard/EventDetailsModal";
import { EventHistoryModal } from "@/components/dashboard/EventHistoryModal";
import { SharedEventCard } from "@/components/ui/SharedEventCard";
import { ReservationModal, ModalPayload } from "@/components/ui/ReservationModal";
import { AudienceAiConcierge } from "@/components/dashboard/AudienceAiConcierge";
import { QrCodeSvg } from "@/components/ui/QrCodeSvg";
import { useStageStore } from "@/context/StageStoreContext";
import { AudienceBooking, PerformanceEvent, DigitalPassItem } from "@/types";

export default function AudienceDashboardPage() {
  const { events, bookings, savedEventIds, toggleSaveEvent, causes, myPasses, currentUser } = useStageStore();
  const [activeTab, setActiveTab] = useState<"discover" | "bookings" | "passes" | "attended" | "history" | "saved">("discover");
  const [modelFilter, setModelFilter] = useState<"all" | "model_1_commercial" | "model_2_open_talent" | "model_3_cause_driven">("all");
  const [selectedPass, setSelectedPass] = useState<AudienceBooking | null>(null);
  const [selectedEventModal, setSelectedEventModal] = useState<PerformanceEvent | null>(null);
  const [historyEvent, setHistoryEvent] = useState<PerformanceEvent | null>(null);
  const [selectedPassItem, setSelectedPassItem] = useState<DigitalPassItem | null>(null);
  const [cancellingBooking, setCancellingBooking] = useState<AudienceBooking | null>(null);
  const [bookingModalPayload, setBookingModalPayload] = useState<ModalPayload>(null);
  const [toastMessage, setToastMessage] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState("");

  const savedEvents = events.filter((e) => savedEventIds.includes(e.id));

  // Determine individual passes: use myPasses from backend, or derive from bookings if offline fallback
  const displayPasses: DigitalPassItem[] = myPasses.length > 0
    ? myPasses
    : bookings.flatMap((b) =>
        Array.from({ length: b.ticketCount }).map((_, idx) => ({
          id: `pass-${b.id}-${idx + 1}`,
          passId: `pass-${b.id}-${idx + 1}`,
          bookingId: b.id,
          bookingCode: b.bookingCode,
          eventId: b.eventId,
          eventTitle: b.eventTitle,
          eventDate: b.eventDate,
          eventTime: b.eventTime,
          venueName: b.venueName,
          city: b.city,
          attendeeName: b.attendeeName || "Rhea Sen",
          attendeeEmail: b.attendeeEmail || "rhea.sen@example.com",
          ticketCount: 1,
          totalPaid: Math.round(b.totalPaid / b.ticketCount),
          bookedAt: b.bookedAt,
          status: (b.status === "cancelled"
            ? "cancelled"
            : idx === 0 && b.id === "book-02"
            ? "used"
            : "valid") as "valid" | "used" | "cancelled",
          verificationToken: `${b.qrCodePlaceholder}-${idx + 1}`,
          verificationUrl: `http://localhost:3000/verify-pass?token=${b.qrCodePlaceholder}-${idx + 1}`,
          issuedAt: b.bookedAt,
          usedAt: idx === 0 && b.id === "book-02" ? "2026-11-23T20:15:00" : undefined,
        }))
      );

  // Valid, active passes for door entry (excluding cancelled/used)
  const validPasses = displayPasses.filter((p) => p.status === "valid");
  // Attended passes (status === 'used' or has usedAt)
  const attendedPasses = displayPasses.filter((p) => p.status === "used" || p.usedAt);

  // Dynamic calculations based strictly on current verified bookings
  const totalPledged = bookings.reduce(
    (sum, b) => sum + (b.causeContributionAmount || 0),
    0
  );
  const distinctCausesSupported = new Set(
    bookings.map((b) => b.linkedCauseName).filter(Boolean)
  ).size;

  const filteredUpcoming = events.filter((evt) => {
    const matchesModel = modelFilter === "all" || evt.eventModel === modelFilter;
    const matchesQuery =
      evt.title.toLowerCase().includes(searchQuery.toLowerCase()) ||
      evt.performer.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
      evt.artForm.toLowerCase().includes(searchQuery.toLowerCase()) ||
      evt.location.city.toLowerCase().includes(searchQuery.toLowerCase());
    return matchesModel && matchesQuery;
  });

  const handleQuickBook = (event: PerformanceEvent) => {
    if (event.seats.available <= 0) {
      setToastMessage(`Performance '${event.title}' is completely sold out!`);
      setTimeout(() => setToastMessage(null), 4000);
      return;
    }
    setBookingModalPayload({ type: "event", data: event });
  };

  const handleOpenIndividualPassModal = (pass: DigitalPassItem) => {
    const passKey = pass.passId || pass.id || "pass";
    const bookingMatch = bookings.find((b) => b.id === pass.bookingId);
    if (bookingMatch) {
      setSelectedPass({
        ...bookingMatch,
        bookingCode: `${pass.bookingCode} (Pass #${passKey.slice(-4)})`,
        attendeeName: pass.attendeeName,
        ticketCount: 1,
        qrCodePlaceholder: pass.verificationToken,
      });
    } else {
      setSelectedPass({
        id: pass.bookingId,
        bookingCode: pass.bookingCode,
        eventId: pass.eventId,
        eventTitle: pass.eventTitle,
        eventArtForm: "Live Art",
        eventDate: pass.eventDate,
        eventTime: pass.eventTime,
        venueName: pass.venueName,
        city: pass.city,
        ticketCount: 1,
        totalPaid: 450,
        currency: "₹",
        attendeeName: pass.attendeeName,
        attendeeEmail: currentUser?.email || "rhea.sen@example.com",
        bookedAt: pass.issuedAt,
        qrCodePlaceholder: pass.verificationToken,
        status: pass.status === "used" ? "confirmed" : "confirmed",
      });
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

      {/* Audience Welcome Card */}
      <div className="bg-white rounded-2xl border border-[#E8E5DC] p-6 sm:p-8 shadow-2xs">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-6">
          <div className="space-y-1">
            <div className="flex items-center gap-2">
              <h1 className="font-editorial text-2xl sm:text-3xl font-medium text-[#191817]">
                Welcome back, {currentUser?.name?.split(" ")[0] || "Rhea"}
              </h1>
              <Badge variant="terracotta" size="sm">
                Culture Patron
              </Badge>
            </div>
            <p className="text-xs font-mono text-[#8E897F]">
              Passionate about classical acoustic fusion, indie spoken word, and waterfront lofts.
            </p>
            <p className="text-xs sm:text-sm text-[#5A554D] max-w-2xl leading-relaxed pt-1">
              Your ticket purchases have directly contributed to {distinctCausesSupported} grassroots social initiatives this season (simulated demonstration figures).
            </p>
          </div>

          <div className="flex items-center gap-3">
            <button
              onClick={() => setActiveTab("passes")}
              type="button"
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-full bg-[#191817] text-white hover:bg-[#C85A32] font-medium text-xs sm:text-sm transition-colors shadow-2xs"
            >
              <TicketIcon size={15} />
              <span>My Passes ({displayPasses.length})</span>
            </button>
          </div>
        </div>

        {/* Member Impact Numbers */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 pt-6 mt-6 border-t border-[#F4F2EC]">
          <button
            type="button"
            onClick={() => setActiveTab("passes")}
            className="text-left p-3 -m-3 rounded-xl hover:bg-[#F4F2EC]/60 transition-all focus:outline-none focus:ring-2 focus:ring-[#C85A32]/30 group cursor-pointer"
            title="View verified individual digital passes"
          >
            <div className="text-[11px] font-mono uppercase text-[#8E897F] group-hover:text-[#191817] flex items-center justify-between">
              <span>Digital Passes</span>
              <span className="text-[10px] text-[#C85A32] opacity-0 group-hover:opacity-100 transition-opacity">↓ View</span>
            </div>
            <div className="font-editorial text-2xl font-bold text-[#191817] mt-0.5">
              {displayPasses.length} Issued
            </div>
          </button>

          <button
            type="button"
            onClick={() => setActiveTab("bookings")}
            className="text-left p-3 -m-3 rounded-xl hover:bg-[#F4F2EC]/60 transition-all focus:outline-none focus:ring-2 focus:ring-[#C85A32]/30 group cursor-pointer"
            title="View booking orders"
          >
            <div className="text-[11px] font-mono uppercase text-[#8E897F] group-hover:text-[#C85A32] flex items-center justify-between">
              <span>Booking Orders</span>
              <span className="text-[10px] text-[#C85A32] opacity-0 group-hover:opacity-100 transition-opacity">↓ View</span>
            </div>
            <div className="font-editorial text-2xl font-bold text-[#C85A32] mt-0.5">
              {bookings.length} Orders
            </div>
          </button>

          <button
            type="button"
            onClick={() => setActiveTab("attended")}
            className="text-left p-3 -m-3 rounded-xl hover:bg-[#F4F2EC]/60 transition-all focus:outline-none focus:ring-2 focus:ring-[#C85A32]/30 group cursor-pointer"
            title="View attended events history"
          >
            <div className="text-[11px] font-mono uppercase text-[#8E897F] flex items-center justify-between">
              <span>Attended Events</span>
              <span className="text-[10px] text-[#2D6638] opacity-0 group-hover:opacity-100 transition-opacity">↓ View</span>
            </div>
            <div className="font-editorial text-2xl font-bold text-[#2D6638] mt-0.5">
              {attendedPasses.length} Verified
            </div>
          </button>

          <button
            type="button"
            onClick={() => setActiveTab("history")}
            className="text-left p-3 -m-3 rounded-xl hover:bg-[#F4F2EC]/60 transition-all focus:outline-none focus:ring-2 focus:ring-[#C85A32]/30 group cursor-pointer"
            title="Click to view pledged contribution summary"
          >
            <div className="text-[11px] font-mono uppercase text-[#8E897F] flex items-center justify-between">
              <span className="flex items-center gap-1">
                <span>Impact Pledged</span>
                <span className="text-[9px] lowercase text-[#8E897F]">(simulated)</span>
              </span>
              <span className="text-[10px] text-[#8E897F] opacity-0 group-hover:opacity-100 transition-opacity">ℹ Info</span>
            </div>
            <div className="font-editorial text-2xl font-bold text-[#191817] mt-0.5">
              ₹{totalPledged.toLocaleString()}
            </div>
          </button>
        </div>
      </div>

      {/* In-Workspace AI Capabilities: Concierge */}
      <AudienceAiConcierge
        onPassBookedSuccess={(code, title) => {
          setToastMessage(`Reserved pass for '${title}'! Reference: ${code}`);
          setTimeout(() => setToastMessage(null), 5000);
        }}
      />

      {/* Navigation Tabs */}
      <div id="audience-tabs" className="flex border-b border-[#E8E5DC] gap-6 text-sm overflow-x-auto">
        <button
          onClick={() => setActiveTab("discover")}
          className={`pb-3 font-medium transition-colors relative flex items-center gap-2 shrink-0 ${
            activeTab === "discover"
              ? "text-[#C85A32] font-semibold"
              : "text-[#6B665E] hover:text-[#191817]"
          }`}
        >
          <span>Discover Events</span>
          <span className="px-2 py-0.5 rounded-full bg-[#F4F2EC] text-xs font-mono text-[#5A554D]">
            {events.length}
          </span>
          {activeTab === "discover" && (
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
          <span>My Bookings</span>
          <span className="px-2 py-0.5 rounded-full bg-[#F4F2EC] text-xs font-mono text-[#5A554D]">
            {bookings.length}
          </span>
          {activeTab === "bookings" && (
            <div className="absolute bottom-0 left-0 right-0 h-0.5 bg-[#C85A32]" />
          )}
        </button>

        <button
          onClick={() => setActiveTab("passes")}
          className={`pb-3 font-medium transition-colors relative flex items-center gap-2 shrink-0 ${
            activeTab === "passes"
              ? "text-[#C85A32] font-semibold"
              : "text-[#6B665E] hover:text-[#191817]"
          }`}
        >
          <span>My Passes</span>
          <span className="px-2 py-0.5 rounded-full bg-[#FBF0EB] text-xs font-mono font-bold text-[#C85A32]">
            {validPasses.length}
          </span>
          {activeTab === "passes" && (
            <div className="absolute bottom-0 left-0 right-0 h-0.5 bg-[#C85A32]" />
          )}
        </button>

        <button
          onClick={() => setActiveTab("attended")}
          className={`pb-3 font-medium transition-colors relative flex items-center gap-2 shrink-0 ${
            activeTab === "attended"
              ? "text-[#C85A32] font-semibold"
              : "text-[#6B665E] hover:text-[#191817]"
          }`}
        >
          <span>Attended Events</span>
          <span className="px-2 py-0.5 rounded-full bg-[#EDF5ED] text-xs font-mono text-[#2D6638]">
            {attendedPasses.length}
          </span>
          {activeTab === "attended" && (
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
          <span>Contribution History</span>
          {activeTab === "history" && (
            <div className="absolute bottom-0 left-0 right-0 h-0.5 bg-[#C85A32]" />
          )}
        </button>

        <button
          onClick={() => setActiveTab("saved")}
          className={`pb-3 font-medium transition-colors relative flex items-center gap-2 shrink-0 ${
            activeTab === "saved"
              ? "text-[#C85A32] font-semibold"
              : "text-[#6B665E] hover:text-[#191817]"
          }`}
        >
          <span>Saved Favorites</span>
          <span className="px-2 py-0.5 rounded-full bg-[#F4F2EC] text-xs font-mono text-[#5A554D]">
            {savedEvents.length}
          </span>
          {activeTab === "saved" && (
            <div className="absolute bottom-0 left-0 right-0 h-0.5 bg-[#C85A32]" />
          )}
        </button>
      </div>

      {/* TAB 1: DISCOVER EVENTS */}
      {activeTab === "discover" && (
        <section className="space-y-6 animate-in fade-in duration-200">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <h2 className="font-editorial text-xl sm:text-2xl font-medium text-[#191817]">
                Discover Live Showcases
              </h2>
              <p className="text-xs text-[#6B665E]">
                Explore verified cultural performances across all 3 STAGE event models.
              </p>
            </div>

            <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3">
              {/* Model Filters */}
              <div className="flex items-center gap-1 bg-[#F4F2EC] p-1 rounded-xl text-xs">
                {[
                  { id: "all", label: "All" },
                  { id: "model_1_commercial", label: "Model 1" },
                  { id: "model_2_open_talent", label: "Model 2" },
                  { id: "model_3_cause_driven", label: "Model 3" },
                ].map((f) => (
                  <button
                    key={f.id}
                    onClick={() => setModelFilter(f.id as any)}
                    className={`px-2.5 py-1 rounded-lg transition-colors ${
                      modelFilter === f.id
                        ? "bg-white text-[#191817] font-semibold shadow-2xs"
                        : "text-[#6B665E] hover:text-[#191817]"
                    }`}
                  >
                    {f.label}
                  </button>
                ))}
              </div>

              {/* Search Bar */}
              <div className="relative min-w-[200px]">
                <SearchIcon size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-[#8E897F]" />
                <input
                  type="text"
                  placeholder="Search events, artists, cities..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  className="w-full pl-9 pr-3 py-1.5 text-xs rounded-full bg-white border border-[#E8E5DC] text-[#191817] placeholder-[#8E897F] focus:outline-none focus:border-[#C85A32]"
                />
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {filteredUpcoming.map((event) => (
              <SharedEventCard
                key={event.id}
                event={event}
                userRole="audience"
                isSaved={savedEventIds.includes(event.id)}
                onToggleSave={(id) => toggleSaveEvent(id)}
                onViewDetails={(e) => setSelectedEventModal(e)}
                onBook={(e) => handleQuickBook(e)}
                onViewHistory={(e) => setHistoryEvent(e)}
              />
            ))}
          </div>
        </section>
      )}

      {/* TAB 2: MY BOOKINGS (ORDERS) */}
      {activeTab === "bookings" && (
        <section className="space-y-4 animate-in fade-in duration-200">
          <div>
            <h2 className="font-editorial text-xl sm:text-2xl font-medium text-[#191817]">
              My Booking Orders
            </h2>
            <p className="text-xs text-[#6B665E]">
              Confirmed booking transactions and linked cause contributions.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            {bookings.map((booking) => {
              const isCancelled = booking.status === "cancelled";
              return (
                <div
                  key={booking.id}
                  className={`bg-white rounded-2xl border p-6 shadow-2xs flex flex-col justify-between space-y-4 transition-all ${
                    isCancelled ? "border-[#E8E5DC] bg-white/70" : "border-[#E8E5DC]"
                  }`}
                >
                <div className="space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-xs font-semibold text-[#C85A32]">
                      Order: {booking.bookingCode}
                    </span>
                    {isCancelled ? (
                      <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-[#C53030] bg-[#FDF0ED] border border-[#F8D2C9] px-2.5 py-0.5 rounded-full">
                        Cancelled
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-[#2D6638] bg-[#EDF5ED] px-2.5 py-0.5 rounded-full">
                        Confirmed
                      </span>
                    )}
                  </div>

                  <h3 className={`font-editorial text-xl font-medium ${isCancelled ? "text-[#5A554D] line-through decoration-[#8E897F]/60" : "text-[#191817]"}`}>
                    {booking.eventTitle}
                  </h3>

                  <div className="text-xs text-[#6B665E] space-y-1">
                    <div className="flex items-center gap-1.5">
                      <CalendarIcon size={13} className="text-[#C85A32]" />
                      <span>{booking.eventDate} · {booking.eventTime}</span>
                    </div>
                    <div className="flex items-center gap-1.5">
                      <MapPinIcon size={13} className="text-[#C85A32]" />
                      <span>{booking.venueName}, {booking.city}</span>
                    </div>
                  </div>

                  {booking.linkedCauseName && (
                    <div className="p-2.5 bg-[#FBF0EB] rounded-xl text-xs text-[#C85A32] flex items-center gap-1.5">
                      <HeartIcon size={14} className="shrink-0" />
                      <span className="truncate">
                        Pledged ₹{booking.causeContributionAmount} to {booking.linkedCauseName}
                      </span>
                    </div>
                  )}

                  {/* Cancellation & Refund State Banner */}
                  {isCancelled && (
                    <div className="p-3 rounded-xl bg-[#FAF4EB] border border-[#ECD9BA] text-xs text-[#854D0E] space-y-1">
                      <div className="flex items-center justify-between font-semibold">
                        <span>Refund Status:</span>
                        <span className={booking.refundStatus === "completed" ? "text-[#2D6638]" : booking.refundStatus === "pending" ? "text-[#C85A32]" : "text-[#5A554D]"}>
                          {booking.refundStatus === "completed"
                            ? `Completed: ₹${(booking.refundAmount ?? booking.totalPaid).toLocaleString()} (Simulated)`
                            : booking.refundStatus === "pending"
                            ? `Pending: ₹${(booking.refundAmount ?? booking.totalPaid).toLocaleString()}`
                            : "Released (₹0 Charged)"}
                        </span>
                      </div>
                      {booking.cancellationReason && (
                        <p className="text-[11px] text-[#A16207] italic pt-0.5 line-clamp-2">
                          Reason: {booking.cancellationReason}
                        </p>
                      )}
                    </div>
                  )}
                </div>

                <div className="pt-3 border-t border-[#F4F2EC] flex items-center justify-between gap-2">
                  <span className="text-xs text-[#8E897F]">
                    {booking.ticketCount} {booking.ticketCount === 1 ? "Pass" : "Passes"} · Paid ₹{booking.totalPaid} (Simulated)
                  </span>
                  <div className="flex items-center gap-2">
                    {!isCancelled && (
                      <button
                        onClick={() => setCancellingBooking(booking)}
                        type="button"
                        className="inline-flex items-center gap-1 px-3 py-1.5 rounded-full border border-[#D5D1C6] text-[#C53030] hover:bg-[#FDF0ED] hover:border-[#F8D2C9] text-xs font-medium transition-colors"
                      >
                        Cancel
                      </button>
                    )}
                    <button
                      onClick={() => setSelectedPass(booking)}
                      type="button"
                      className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full bg-[#191817] text-white hover:bg-[#C85A32] text-xs font-medium transition-colors"
                    >
                      <QrCodeIcon size={14} />
                      <span>{isCancelled ? "View Voided Pass" : "View Pass"}</span>
                    </button>
                  </div>
                </div>
              </div>
            );
          })}
          </div>
        </section>
      )}

      {/* TAB 3: MY PASSES (INDIVIDUAL DIGITAL PASSES) */}
      {activeTab === "passes" && (
        <section className="space-y-6 animate-in fade-in duration-200">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div>
              <h2 className="font-editorial text-xl sm:text-2xl font-medium text-[#191817]">
                My Verified Digital Passes ({displayPasses.length})
              </h2>
              <p className="text-xs text-[#6B665E]">
                Individual verified entry passes with distinct cryptographic tokens and QR codes for door admission.
              </p>
            </div>
            <Badge variant="status" size="sm">
              Cryptographic Passes
            </Badge>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {displayPasses.map((pass) => {
              const passKey = pass.passId || pass.id || "pass";
              return (
                <div
                  key={passKey}
                  className="bg-white rounded-2xl border border-[#E8E5DC] p-5 shadow-2xs flex flex-col justify-between space-y-4 hover:border-[#C85A32]/40 transition-all"
                >
                  <div className="space-y-3">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-[11px] font-semibold text-[#C85A32] bg-[#FBF0EB] px-2 py-0.5 rounded-md">
                        Pass #{passKey.slice(-6)}
                      </span>
                    <span
                      className={`text-[10px] font-semibold uppercase px-2 py-0.5 rounded-full border ${
                        pass.status === "valid"
                          ? "bg-[#EDF5ED] text-[#2D6638] border-[#CFE4CF]"
                          : pass.status === "cancelled" || pass.status === "revoked"
                          ? "bg-[#FDF0ED] text-[#C53030] border-[#F8D2C9]"
                          : "bg-amber-50 text-amber-800 border-amber-200"
                      }`}
                    >
                      {pass.status === "valid"
                        ? "Valid for Entry"
                        : pass.status === "cancelled" || pass.status === "revoked"
                        ? "Voided / Cancelled"
                        : "Used / Attended"}
                    </span>
                  </div>

                  <h3 className="font-editorial text-lg font-medium text-[#191817] line-clamp-1">
                    {pass.eventTitle}
                  </h3>

                  <div className="space-y-1 text-xs text-[#5A554D]">
                    <div className="flex items-center gap-2">
                      <UsersIcon size={12} className="text-[#8E897F]" />
                      <span>Attendee: <strong className="text-[#191817]">{pass.attendeeName}</strong></span>
                    </div>
                    <div className="flex items-center gap-2">
                      <CalendarIcon size={12} className="text-[#8E897F]" />
                      <span>{pass.eventDate} · {pass.eventTime}</span>
                    </div>
                    <div className="flex items-center gap-2">
                      <MapPinIcon size={12} className="text-[#8E897F]" />
                      <span>{pass.venueName}, {pass.city}</span>
                    </div>
                  </div>

                  {/* QR Mini Preview */}
                  <div className="p-3 rounded-xl bg-[#F4F2EC] flex items-center gap-3 border border-[#E8E5DC]">
                    <div className="w-12 h-12 bg-white rounded-lg p-1 shrink-0 shadow-2xs flex items-center justify-center">
                      <QrCodeSvg
                        value={pass.verificationUrl || `https://stage.live/verify?token=${pass.verificationToken}`}
                        size={40}
                      />
                    </div>
                    <div className="text-[11px] text-[#6B665E] min-w-0">
                      <div className="font-mono text-[10px] text-[#191817] truncate font-semibold">
                        {pass.verificationToken}
                      </div>
                      <div className="text-[10px] text-[#8E897F]">
                        Order Ref: {pass.bookingCode}
                      </div>
                    </div>
                  </div>
                </div>

                <div className="pt-3 border-t border-[#F4F2EC] flex items-center justify-between">
                  <span className="text-[11px] text-[#8E897F]">
                    {pass.status === "used" ? "Admitted at door" : "Ready for scan"}
                  </span>
                  <button
                    onClick={() => handleOpenIndividualPassModal(pass)}
                    type="button"
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-[#191817] text-white hover:bg-[#C85A32] text-xs font-medium transition-colors"
                  >
                    <QrCodeIcon size={13} />
                    <span>Show Pass</span>
                  </button>
                </div>
              </div>
            );
          })}
          </div>
        </section>
      )}

      {/* TAB 4: ATTENDED EVENTS */}
      {activeTab === "attended" && (
        <section className="space-y-6 animate-in fade-in duration-200">
          <div>
            <h2 className="font-editorial text-xl sm:text-2xl font-medium text-[#191817]">
              Attended Performance Events
            </h2>
            <p className="text-xs text-[#6B665E]">
              Showcases where your passes were verified at the venue doors.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            {attendedPasses.map((pass) => {
              const passKey = pass.passId || pass.id || "pass";
              return (
                <div
                  key={passKey}
                  className="bg-white rounded-2xl border border-[#E8E5DC] p-6 shadow-2xs space-y-4"
                >
                <div className="flex items-center justify-between">
                  <Badge variant="status" size="sm">
                    <CheckCircleIcon size={12} /> Verified Admission
                  </Badge>
                  <span className="text-xs font-mono text-[#8E897F]">
                    {pass.usedAt ? `Checked in: ${pass.usedAt.split("T")[0]}` : "Checked In"}
                  </span>
                </div>

                <div>
                  <h3 className="font-editorial text-xl font-medium text-[#191817]">
                    {pass.eventTitle}
                  </h3>
                  <div className="text-xs text-[#6B665E] space-y-1 pt-1">
                    <div className="flex items-center gap-1.5">
                      <CalendarIcon size={13} className="text-[#C85A32]" />
                      <span>{pass.eventDate} · {pass.eventTime}</span>
                    </div>
                    <div className="flex items-center gap-1.5">
                      <MapPinIcon size={13} className="text-[#C85A32]" />
                      <span>{pass.venueName}, {pass.city}</span>
                    </div>
                    <div className="flex items-center gap-1.5">
                      <UsersIcon size={13} className="text-[#C85A32]" />
                      <span>Attendee: <strong>{pass.attendeeName}</strong></span>
                    </div>
                  </div>
                </div>

                <div className="p-3 bg-[#EDF5ED] rounded-xl text-xs text-[#2D6638] flex items-center gap-2">
                  <ShieldCheckIcon size={14} />
                  <span>Pass Token {pass.verificationToken} successfully redeemed at door.</span>
                </div>
              </div>
            );
          })}

            {attendedPasses.length === 0 && (
              <div className="p-12 text-center bg-white rounded-2xl border border-dashed border-[#D5D1C6] text-xs text-[#8E897F] col-span-2">
                No past verified check-ins yet. Attended events will automatically record here after door check-in.
              </div>
            )}
          </div>
        </section>
      )}

      {/* TAB 5: CONTRIBUTION & IMPACT HISTORY */}
      {activeTab === "history" && (
        <section className="bg-white p-6 sm:p-8 rounded-2xl border border-[#E8E5DC] shadow-2xs space-y-6 animate-in fade-in duration-200">
          <div>
            <h2 className="font-editorial text-xl font-medium text-[#191817]">
              Participation & Social Impact History
            </h2>
            <p className="text-xs text-[#6B665E]">
              Every ticket on STAGE connects live art with verified grassroots community causes (simulated impact allocations).
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {causes.slice(0, 4).map((cause) => {
              const causePledged = bookings
                .filter((b) => b.linkedCauseName === cause.title)
                .reduce((sum, b) => sum + (b.causeContributionAmount || 0), 0);

              return (
                <div
                  key={cause.id}
                  className="p-5 rounded-2xl bg-[#F4F2EC]/60 border border-[#E8E5DC] space-y-2 text-xs flex flex-col justify-between"
                >
                  <div className="space-y-1.5">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-sm text-[#191817]">
                        {cause.title}
                      </span>
                      <Badge variant="terracotta" size="sm">
                        {cause.focusArea}
                      </Badge>
                    </div>
                    <p className="text-[#5A554D] leading-relaxed line-clamp-2">
                      {cause.tagline}
                    </p>
                  </div>

                  <div className="pt-2 border-t border-[#E8E5DC] text-[11px] text-[#2D6638] font-medium flex items-center gap-1.5">
                    <CheckCircleIcon size={13} />
                    <span>
                      {causePledged > 0
                        ? `Your passes contributed ₹${causePledged.toLocaleString()} (Simulated) to this pool.`
                        : "Eligible for ticket pledge contributions."}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      )}

      {/* TAB 6: SAVED FAVORITES */}
      {activeTab === "saved" && (
        <section className="space-y-4 animate-in fade-in duration-200">
          <div>
            <h2 className="font-editorial text-xl sm:text-2xl font-medium text-[#191817]">
              Saved Wishlist
            </h2>
            <p className="text-xs text-[#6B665E]">
              Performances you have bookmarked for upcoming weekends.
            </p>
          </div>

          {savedEvents.length === 0 ? (
            <div className="p-12 text-center bg-white rounded-2xl border border-dashed border-[#D5D1C6] text-xs text-[#8E897F]">
              No saved events yet. Click the heart icon on any performance to save it here.
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
              {savedEvents.map((event) => (
                <div
                  key={event.id}
                  onClick={() => setSelectedEventModal(event)}
                  className="bg-white rounded-2xl border border-[#E8E5DC] overflow-hidden shadow-2xs p-4 flex flex-col justify-between hover:border-[#C85A32]/60 hover:shadow-xs transition-all cursor-pointer group"
                  title="Click to view details & pass reservation"
                >
                  <div className="space-y-2">
                    <div className="flex items-center justify-between">
                      <Badge variant="default" size="sm">
                        {event.artForm}
                      </Badge>
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          toggleSaveEvent(event.id);
                        }}
                        className="text-[#C85A32] p-1 hover:scale-110 transition-transform"
                      >
                        <HeartFilledIcon size={16} />
                      </button>
                    </div>
                    <h4 className="font-editorial text-base font-medium text-[#191817]">
                      {event.title}
                    </h4>
                    <div className="text-xs text-[#6B665E]">
                      {event.performer.name} · {event.date}
                    </div>
                  </div>

                  <div className="pt-3 mt-3 border-t border-[#F4F2EC] flex items-center justify-between">
                    <span className="text-xs font-semibold">{event.seats.priceLabel}</span>
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        handleQuickBook(event);
                      }}
                      className="px-3 py-1 rounded-full bg-[#191817] text-white text-xs font-medium hover:bg-[#C85A32] transition-colors"
                    >
                      Book Now
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {/* Digital Pass Preview Modal */}
      <DigitalPassModal
        booking={selectedPass}
        onClose={() => setSelectedPass(null)}
        onCancelBooking={(b) => setCancellingBooking(b)}
      />

      {/* Cancel Booking Modal */}
      <CancelBookingModal
        booking={cancellingBooking}
        isOpen={Boolean(cancellingBooking)}
        onClose={() => setCancellingBooking(null)}
        onCancelled={(updated) => {
          setToastMessage(`Booking order ${updated.bookingCode} was successfully cancelled.`);
          setTimeout(() => setToastMessage(null), 5000);
        }}
      />

      {/* Event Details Modal */}
      {selectedEventModal && (
        <EventDetailsModal
          event={selectedEventModal}
          isOpen={true}
          onClose={() => setSelectedEventModal(null)}
          onReservePass={(evt) => handleQuickBook(evt)}
          isAlreadyBooked={bookings.some((b) => b.eventId === selectedEventModal.id)}
        />
      )}

      {/* Shared Booking Modal (Dynamic Attendee & Purchaser Form) */}
      <ReservationModal
        payload={bookingModalPayload}
        onClose={() => setBookingModalPayload(null)}
      />

      {historyEvent && (
        <EventHistoryModal
          eventId={historyEvent.id}
          eventTitle={historyEvent.title}
          isOpen={true}
          onClose={() => setHistoryEvent(null)}
        />
      )}
    </div>
  );
}
