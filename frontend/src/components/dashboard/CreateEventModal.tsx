"use client";

import React, { useState } from "react";
import {
  XIcon,
  CheckIcon,
  CalendarIcon,
  TicketIcon,
  HeartIcon,
  SparklesIcon,
  UsersIcon,
  ShieldCheckIcon,
  BuildingIcon,
} from "@/components/ui/Icons";
import { Badge } from "@/components/ui/Badge";
import { useStageStore } from "@/context/StageStoreContext";
import { ArtCategory } from "@/types";

interface CreateEventModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSuccessToast?: (title: string) => void;
  initialModel?: "model_1_commercial" | "model_2_open_talent" | "model_3_cause_driven";
}

const ART_FORMS: Array<Exclude<ArtCategory, "All">> = [
  "Music",
  "Dance",
  "Theatre",
  "Spoken Word",
  "Street Performance",
];

export function CreateEventModal({
  isOpen,
  onClose,
  onSuccessToast,
  initialModel,
}: CreateEventModalProps) {
  const { venues, causes, createEvent } = useStageStore();

  // Model selection: Model 1 (Fundraising), Model 2 (Open Talent), Model 3 (Cause-Driven)
  const [selectedModel, setSelectedModel] = useState<
    "model_1_commercial" | "model_2_open_talent" | "model_3_cause_driven"
  >(initialModel || "model_1_commercial");

  React.useEffect(() => {
    if (initialModel) {
      setSelectedModel(initialModel);
    }
  }, [initialModel]);

  // Common Fields
  const [title, setTitle] = useState("");
  const [artForm, setArtForm] = useState<Exclude<ArtCategory, "All">>("Music");
  const [subGenre, setSubGenre] = useState("");
  const [date, setDate] = useState("2026-12-22");
  const [time, setTime] = useState("7:30 PM");
  const [selectedVenueId, setSelectedVenueId] = useState("");
  const [totalSeats, setTotalSeats] = useState(120);
  const [attendanceMode, setAttendanceMode] = useState<"" | "seated" | "standing" | "mixed">("");
  const [seatedAttendance, setSeatedAttendance] = useState<number>(50);
  const [standingAttendance, setStandingAttendance] = useState<number>(70);
  const [mixedCapacityLimit, setMixedCapacityLimit] = useState<number>(120);
  const [description, setDescription] = useState("");

  // Model 1 Specific: Fundraising & Transparent Revenue Split (Default 70% Cause / 15% Performer / 15% Venue)
  const [ticketPrice, setTicketPrice] = useState(500);
  const [selectedCauseId, setSelectedCauseId] = useState("");
  const [causePercentage, setCausePercentage] = useState(70);
  const [performerPercentage, setPerformerPercentage] = useState(15);
  const [venuePercentage, setVenuePercentage] = useState(15);

  // Model 2 Specific: Ticketing Type (Free RSVP vs Open Walk-in)
  const [model2Ticketing, setModel2Ticketing] = useState<"free_rsvp" | "open_walkin">("free_rsvp");

  // Model 3 Specific: Beneficiary & Verification
  const [beneficiaryName, setBeneficiaryName] = useState("");
  const [verificationTier, setVerificationTier] = useState<
    "verified_ngo_led" | "ngo_partnered" | "individual_under_verification"
  >("verified_ngo_led");

  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  if (!isOpen) return null;

  const currentAllocationTotal = causePercentage + performerPercentage + venuePercentage;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);

    if (!title.trim()) {
      setErrorMsg("Please provide an event title.");
      return;
    }

    const venue = venues.find((v) => v.id === selectedVenueId) || venues[0];
    const cause = causes.find((c) => c.id === selectedCauseId);

    // Explicit Attendance & Capacity Validation (never inferred from indoor/outdoor)
    if (!attendanceMode) {
      setErrorMsg("Please select an explicit attendance mode (Seated, Standing, or Mixed).");
      return;
    }
    if (attendanceMode === "seated" && venue?.capacity?.seated != null && Number(totalSeats) > venue.capacity.seated) {
      setErrorMsg(`Seated capacity exceeded: total capacity (${totalSeats}) exceeds venue seated limit (${venue.capacity.seated}).`);
      return;
    }
    if (attendanceMode === "standing" && venue?.capacity?.standing != null && Number(totalSeats) > venue.capacity.standing) {
      setErrorMsg(`Standing capacity exceeded: total capacity (${totalSeats}) exceeds venue standing limit (${venue.capacity.standing}).`);
      return;
    }
    if (attendanceMode === "mixed") {
      if (seatedAttendance + standingAttendance !== Number(totalSeats)) {
        setErrorMsg(`Mixed attendance split (${seatedAttendance} seated + ${standingAttendance} standing) must equal total capacity (${totalSeats}).`);
        return;
      }
      if (venue?.capacity?.seated != null && seatedAttendance > venue.capacity.seated) {
        setErrorMsg(`Seated portion (${seatedAttendance}) exceeds venue seated limit (${venue.capacity.seated}).`);
        return;
      }
      if (venue?.capacity?.standing != null && mixedCapacityLimit > venue.capacity.standing) {
        setErrorMsg(`Mixed capacity limit (${mixedCapacityLimit}) cannot exceed venue standing limit (${venue.capacity.standing}).`);
        return;
      }
      if (Number(totalSeats) > mixedCapacityLimit) {
        setErrorMsg(`Total mixed attendance (${totalSeats}) exceeds mixed capacity limit (${mixedCapacityLimit}).`);
        return;
      }
    }

    // Model 1 Validation
    if (selectedModel === "model_1_commercial") {
      if (currentAllocationTotal !== 100) {
        setErrorMsg(`Revenue allocations must sum to exactly 100%. Currently: ${currentAllocationTotal}%`);
        return;
      }
      if (causePercentage <= performerPercentage || causePercentage <= venuePercentage) {
        setErrorMsg("Under Model 1 Fundraising rules, the verified cause must receive the largest individual allocation.");
        return;
      }
    }

    // Model 3 Validation
    if (selectedModel === "model_3_cause_driven" && !selectedCauseId && !beneficiaryName.trim()) {
      setErrorMsg("Model 3 community events must identify an active campaign or beneficiary.");
      return;
    }

    setIsSubmitting(true);
    try {
      const ticketingType =
        selectedModel === "model_1_commercial"
          ? "paid_pass"
          : selectedModel === "model_2_open_talent"
          ? model2Ticketing
          : "free_rsvp";

      const priceLabel =
        selectedModel === "model_1_commercial"
          ? `₹${ticketPrice}`
          : selectedModel === "model_2_open_talent"
          ? (model2Ticketing === "free_rsvp" ? "Free entry / RSVP required" : "Open Walk-in · Free Entry")
          : "Free entry · Voluntary contributions";

      await createEvent({
        title,
        artForm,
        subGenre: subGenre || "Classical",
        date,
        time,
        venueId: venue?.id,
        venueName: venue?.name || "The Vault Amphitheater",
        city: venue?.location?.city || "Kolkata",
        totalSeats: Number(totalSeats),
        priceLabel,
        description:
          description ||
          "Curated live performance bringing communities together through acoustic cultural experiences.",
        imageUrl:
          selectedModel === "model_1_commercial"
            ? "https://images.unsplash.com/photo-1511192336575-5a79af67a629?w=900"
            : selectedModel === "model_2_open_talent"
            ? "https://images.unsplash.com/photo-1514525253161-7a46d19cd819?w=900"
            : "https://images.unsplash.com/photo-1533105079780-92b9be482077?w=900",
        eventModel: selectedModel,
        ticketingType,
        performerName: "Aarav Mehta & Ensemble",
        performerHandle: "@mehta.ensemble",
        ticketPrice: selectedModel === "model_1_commercial" ? Number(ticketPrice) : 0,
        causeId: cause?.id || (selectedModel === "model_1_commercial" ? "cause-01" : undefined),
        causeName: cause?.title || (selectedModel === "model_1_commercial" ? "Instruments for Riverbank Classrooms" : undefined),
        causePercentage: selectedModel === "model_1_commercial" ? Number(causePercentage) : 100,
        performerPercentage: selectedModel === "model_1_commercial" ? Number(performerPercentage) : 0,
        venuePercentage: selectedModel === "model_1_commercial" ? Number(venuePercentage) : 0,
        beneficiaryName: beneficiaryName || cause?.title,
        verificationTier: selectedModel === "model_3_cause_driven" ? verificationTier : undefined,
        attendanceMode: attendanceMode || undefined,
        seatedAttendance: attendanceMode === "mixed" ? Number(seatedAttendance) : undefined,
        standingAttendance: attendanceMode === "mixed" ? Number(standingAttendance) : undefined,
        mixedCapacityLimit: attendanceMode === "mixed" ? Number(mixedCapacityLimit) : undefined,
      });

      onSuccessToast?.(title);
      onClose();
    } catch (err: any) {
      setErrorMsg(err.message || "Failed to create performance event.");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-6 overflow-y-auto">
      <div
        className="fixed inset-0 bg-[#191817]/65 backdrop-blur-sm transition-opacity"
        onClick={onClose}
      />

      <div className="relative w-full max-w-2xl bg-[#FAFAF7] rounded-3xl border border-[#E8E5DC] shadow-2xl p-6 sm:p-8 z-10 my-8 max-h-[92vh] overflow-y-auto text-[#191817]">
        <button
          onClick={onClose}
          className="absolute top-5 right-5 p-2 rounded-full text-[#6B665E] hover:text-[#191817] hover:bg-[#F4F2EC] transition-colors"
          aria-label="Close dialog"
        >
          <XIcon size={20} />
        </button>

        <div className="mb-6">
          <Badge variant="terracotta" size="sm">
            STAGE Authoritative Event Wizard
          </Badge>
          <h2 className="font-editorial text-2xl sm:text-3xl font-medium mt-1">
            Launch Performance Event
          </h2>
          <p className="text-xs sm:text-sm text-[#6B665E] mt-1">
            Explicitly configure one of STAGE&apos;s three distinct event models with transparent economics.
          </p>
        </div>

        {errorMsg && (
          <div className="mb-5 p-3 rounded-xl bg-[#FDEEEC] border border-[#F5C2BC] text-[#B83226] text-xs font-medium">
            {errorMsg}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-6">
          {/* STEP 1: MODEL SELECTION */}
          <div>
            <label className="block text-xs font-mono uppercase text-[#8E897F] mb-2 font-semibold">
              Select Event Model
            </label>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              {/* Model 1 */}
              <button
                type="button"
                onClick={() => setSelectedModel("model_1_commercial")}
                className={`p-4 rounded-2xl border text-left transition-all ${
                  selectedModel === "model_1_commercial"
                    ? "bg-[#FAF4EB] border-[#C85A32] shadow-sm ring-1 ring-[#C85A32]"
                    : "bg-white border-[#E8E5DC] hover:border-[#D5D1C6]"
                }`}
              >
                <div className="flex items-center justify-between mb-2">
                  <Badge variant="terracotta" size="sm">Model 1</Badge>
                  <TicketIcon size={16} className="text-[#C85A32]" />
                </div>
                <div className="font-semibold text-xs text-[#191817]">
                  Fundraising Concert
                </div>
                <div className="text-[11px] text-[#6B665E] mt-1 leading-snug">
                  Paid passes, transparent multi-party allocation with largest share to cause.
                </div>
              </button>

              {/* Model 2 */}
              <button
                type="button"
                onClick={() => setSelectedModel("model_2_open_talent")}
                className={`p-4 rounded-2xl border text-left transition-all ${
                  selectedModel === "model_2_open_talent"
                    ? "bg-[#FAF4EB] border-[#C85A32] shadow-sm ring-1 ring-[#C85A32]"
                    : "bg-white border-[#E8E5DC] hover:border-[#D5D1C6]"
                }`}
              >
                <div className="flex items-center justify-between mb-2">
                  <Badge variant="outline" size="sm">Model 2</Badge>
                  <SparklesIcon size={16} className="text-[#C85A32]" />
                </div>
                <div className="font-semibold text-xs text-[#191817]">
                  Open Talent Platform
                </div>
                <div className="text-[11px] text-[#6B665E] mt-1 leading-snug">
                  Free entry default, capacity RSVP or open walk-in. No fake payments.
                </div>
              </button>

              {/* Model 3 */}
              <button
                type="button"
                onClick={() => setSelectedModel("model_3_cause_driven")}
                className={`p-4 rounded-2xl border text-left transition-all ${
                  selectedModel === "model_3_cause_driven"
                    ? "bg-[#FAF4EB] border-[#C85A32] shadow-sm ring-1 ring-[#C85A32]"
                    : "bg-white border-[#E8E5DC] hover:border-[#D5D1C6]"
                }`}
              >
                <div className="flex items-center justify-between mb-2">
                  <Badge variant="status" size="sm">Model 3</Badge>
                  <HeartIcon size={16} className="text-[#2D6638]" />
                </div>
                <div className="font-semibold text-xs text-[#191817]">
                  Cause Community Art
                </div>
                <div className="text-[11px] text-[#6B665E] mt-1 leading-snug">
                  Free entry default + verified voluntary contributions without deductions.
                </div>
              </button>
            </div>
          </div>

          {/* STEP 2: CORE DETAILS */}
          <div className="space-y-4 pt-2">
            <div>
              <label className="block text-xs font-semibold text-[#191817] mb-1">
                Event Title *
              </label>
              <input
                type="text"
                required
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder={
                  selectedModel === "model_1_commercial"
                    ? "e.g., Ragas for Riverbank Schools: Sitar & Cello Recital"
                    : selectedModel === "model_2_open_talent"
                    ? "e.g., Acoustic Open Mic & Emerging Songwriter Showcase"
                    : "e.g., Street Harmonies: Low-Carbon Public Art Gathering"
                }
                className="w-full px-3.5 py-2.5 bg-white border border-[#E8E5DC] rounded-xl text-xs sm:text-sm focus:outline-none focus:border-[#C85A32]"
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-[#191817] mb-1">
                  Art Form
                </label>
                <select
                  value={artForm}
                  onChange={(e) => setArtForm(e.target.value as any)}
                  className="w-full px-3 py-2 bg-white border border-[#E8E5DC] rounded-xl text-xs sm:text-sm focus:outline-none focus:border-[#C85A32]"
                >
                  {ART_FORMS.map((form) => (
                    <option key={form} value={form}>
                      {form}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-xs font-semibold text-[#191817] mb-1">
                  Sub-Genre / Tagline
                </label>
                <input
                  type="text"
                  value={subGenre}
                  onChange={(e) => setSubGenre(e.target.value)}
                  placeholder="e.g., Indo-Baroque Fusion"
                  className="w-full px-3.5 py-2 bg-white border border-[#E8E5DC] rounded-xl text-xs sm:text-sm focus:outline-none focus:border-[#C85A32]"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div>
                <label className="block text-xs font-semibold text-[#191817] mb-1">
                  Schedule Date
                </label>
                <input
                  type="text"
                  value={date}
                  onChange={(e) => setDate(e.target.value)}
                  className="w-full px-3 py-2 bg-white border border-[#E8E5DC] rounded-xl text-xs sm:text-sm focus:outline-none focus:border-[#C85A32]"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-[#191817] mb-1">
                  Start Time
                </label>
                <input
                  type="text"
                  value={time}
                  onChange={(e) => setTime(e.target.value)}
                  className="w-full px-3 py-2 bg-white border border-[#E8E5DC] rounded-xl text-xs sm:text-sm focus:outline-none focus:border-[#C85A32]"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-[#191817] mb-1">
                  Total Capacity
                </label>
                <input
                  type="number"
                  min="10"
                  max="500"
                  value={totalSeats}
                  onChange={(e) => setTotalSeats(Number(e.target.value))}
                  className="w-full px-3 py-2 bg-white border border-[#E8E5DC] rounded-xl text-xs sm:text-sm focus:outline-none focus:border-[#C85A32]"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-[#191817] mb-1">
                Venue Partner
              </label>
              <select
                value={selectedVenueId}
                onChange={(e) => setSelectedVenueId(e.target.value)}
                className="w-full px-3 py-2 bg-white border border-[#E8E5DC] rounded-xl text-xs sm:text-sm focus:outline-none focus:border-[#C85A32]"
              >
                <option value="">Select a verified stage partner...</option>
                {venues.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.name} ({v.location.city} · {v.capacity?.seated ?? "?"} seated / {v.capacity?.standing ?? "?"} standing)
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-3 pt-1">
              <div>
                <label className="block text-xs font-semibold text-[#191817] mb-1">
                  Attendance Mode *
                </label>
                <select
                  value={attendanceMode}
                  onChange={(e) => setAttendanceMode(e.target.value as "" | "seated" | "standing" | "mixed")}
                  className="w-full px-3 py-2 bg-white border border-[#E8E5DC] rounded-xl text-xs sm:text-sm focus:outline-none focus:border-[#C85A32]"
                >
                  <option value="">Select attendance mode (Seated / Standing / Mixed)...</option>
                  <option value="seated">Seated</option>
                  <option value="standing">Standing</option>
                  <option value="mixed">Mixed (explicit seated + standing split)</option>
                </select>
              </div>

              {attendanceMode === "mixed" && (
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 p-3 rounded-xl bg-[#F4F2EC] border border-[#E8E5DC]">
                  <div>
                    <label className="block text-[11px] font-semibold text-[#191817] mb-1">Seated Count</label>
                    <input
                      type="number"
                      min={0}
                      value={seatedAttendance}
                      onChange={(e) => setSeatedAttendance(Math.max(0, Number(e.target.value)))}
                      className="w-full px-2.5 py-1.5 bg-white border border-[#E8E5DC] rounded-lg text-xs"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-semibold text-[#191817] mb-1">Standing Count</label>
                    <input
                      type="number"
                      min={0}
                      value={standingAttendance}
                      onChange={(e) => setStandingAttendance(Math.max(0, Number(e.target.value)))}
                      className="w-full px-2.5 py-1.5 bg-white border border-[#E8E5DC] rounded-lg text-xs"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-semibold text-[#191817] mb-1">Mixed Cap Limit</label>
                    <input
                      type="number"
                      min={1}
                      value={mixedCapacityLimit}
                      onChange={(e) => setMixedCapacityLimit(Math.max(1, Number(e.target.value)))}
                      className="w-full px-2.5 py-1.5 bg-white border border-[#E8E5DC] rounded-lg text-xs"
                    />
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* STEP 3: MODEL-SPECIFIC ECONOMIC LOGIC */}
          {selectedModel === "model_1_commercial" && (
            <div className="p-4 bg-white border border-[#ECD9BA] rounded-2xl space-y-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold text-[#A66E2E] uppercase font-mono">
                  Model 1 Transparent Revenue Allocation
                </span>
                <span
                  className={`text-xs font-mono font-bold ${
                    currentAllocationTotal === 100 ? "text-[#2D6638]" : "text-[#B83226]"
                  }`}
                >
                  Total: {currentAllocationTotal}% / 100%
                </span>
              </div>

              <div>
                <label className="block text-xs font-semibold text-[#191817] mb-1">
                  Pass Price (₹)
                </label>
                <input
                  type="number"
                  min="100"
                  max="5000"
                  step="50"
                  value={ticketPrice}
                  onChange={(e) => setTicketPrice(Number(e.target.value))}
                  className="w-full px-3.5 py-2 bg-[#FAFAF7] border border-[#E8E5DC] rounded-xl text-xs sm:text-sm"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-[#191817] mb-1">
                  Beneficiary Cause *
                </label>
                <select
                  value={selectedCauseId}
                  onChange={(e) => setSelectedCauseId(e.target.value)}
                  className="w-full px-3 py-2 bg-[#FAFAF7] border border-[#E8E5DC] rounded-xl text-xs sm:text-sm"
                >
                  <option value="">Select verified cause campaign...</option>
                  {causes.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.title} (Target ₹{c.targetAmount.toLocaleString("en-IN")})
                    </option>
                  ))}
                </select>
              </div>

              <div className="grid grid-cols-3 gap-3 text-xs">
                <div className="p-2.5 bg-[#EDF5ED] border border-[#CFE4CF] rounded-lg">
                  <div className="text-[11px] font-medium text-[#2D6638]">Cause Share</div>
                  <div className="font-mono font-bold text-sm text-[#2D6638]">70%</div>
                  <span className="text-[10px] text-[#2D6638]">Platform standard</span>
                </div>
                <div className="p-2.5 bg-[#FAFAF7] border border-[#E8E5DC] rounded-lg">
                  <div className="text-[11px] font-medium text-[#191817]">Performers Pool</div>
                  <div className="font-mono font-bold text-sm text-[#191817]">15%</div>
                  <span className="text-[10px] text-[#6B665E]">Fixed standard</span>
                </div>
                <div className="p-2.5 bg-[#FAFAF7] border border-[#E8E5DC] rounded-lg">
                  <div className="text-[11px] font-medium text-[#191817]">Venues Pool</div>
                  <div className="font-mono font-bold text-sm text-[#191817]">15%</div>
                  <span className="text-[10px] text-[#6B665E]">Fixed standard</span>
                </div>
              </div>

              <div className="p-2.5 bg-[#FAF4EB] border border-[#ECD9BA] rounded-xl text-[11px] text-[#A66E2E] leading-relaxed">
                <strong>Net Distributable Revenue Allocation:</strong> Default Model 1 split allocates 70% to Cause / Public Benefit, 15% to Performer, and 15% to Venue Provider from authoritative net distributable revenue (after applicable refunds and approved deductions), with 0% hidden platform fee or statutory reserve.
              </div>
            </div>
          )}

          {selectedModel === "model_2_open_talent" && (
            <div className="p-4 bg-white border border-[#E8E5DC] rounded-2xl space-y-3">
              <span className="text-xs font-bold text-[#6B665E] uppercase font-mono">
                Model 2 Open Talent Terms
              </span>
              <div className="flex gap-4">
                <label className="flex items-center gap-2 text-xs font-medium cursor-pointer">
                  <input
                    type="radio"
                    name="model2Ticketing"
                    checked={model2Ticketing === "free_rsvp"}
                    onChange={() => setModel2Ticketing("free_rsvp")}
                    className="accent-[#C85A32]"
                  />
                  <span>Free RSVP Required (Guaranteed Seat Pass)</span>
                </label>
                <label className="flex items-center gap-2 text-xs font-medium cursor-pointer">
                  <input
                    type="radio"
                    name="model2Ticketing"
                    checked={model2Ticketing === "open_walkin"}
                    onChange={() => setModel2Ticketing("open_walkin")}
                    className="accent-[#C85A32]"
                  />
                  <span>Open Walk-in (No Pre-registration)</span>
                </label>
              </div>
              <p className="text-[11px] text-[#6B665E] leading-relaxed">
                Emerging talent showcases are free of charge. STAGE strictly enforces zero payment transactions for community reservations.
              </p>
            </div>
          )}

          {selectedModel === "model_3_cause_driven" && (
            <div className="p-4 bg-[#EDF5ED]/60 border border-[#CFE4CF] rounded-2xl space-y-3">
              <div className="flex items-center gap-1.5 text-xs font-bold text-[#2D6638] uppercase font-mono">
                <ShieldCheckIcon size={14} />
                <span>Model 3 Verification & Beneficiary</span>
              </div>

              <div>
                <label className="block text-xs font-semibold text-[#191817] mb-1">
                  Beneficiary NGO / Community Initiative *
                </label>
                <select
                  value={selectedCauseId}
                  onChange={(e) => setSelectedCauseId(e.target.value)}
                  className="w-full px-3 py-2 bg-white border border-[#CFE4CF] rounded-xl text-xs sm:text-sm"
                >
                  <option value="">Select registered beneficiary...</option>
                  {causes.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.title} ({c.organizer?.verified ? "Verified NGO Partner" : "Under Review"})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-xs font-semibold text-[#191817] mb-1">
                  Verification Classification
                </label>
                <select
                  value={verificationTier}
                  onChange={(e) => setVerificationTier(e.target.value as any)}
                  className="w-full px-3 py-2 bg-white border border-[#CFE4CF] rounded-xl text-xs sm:text-sm"
                >
                  <option value="verified_ngo_led">Verified NGO-Led Campaign</option>
                  <option value="ngo_partnered">NGO-Partnered Artist Initiative</option>
                  <option value="individual_under_verification">Individual Organizer (Verification Pending)</option>
                </select>
              </div>

              <div className="text-[11px] text-[#2D6638] leading-relaxed">
                Free community admission is default. Voluntary donations are credited 100% to the verified cause endowment with zero deductions.
              </div>

              <div className="p-2 bg-[#F4F6F8] border border-[#D5DCE2] rounded-xl text-[10px] text-[#425466] leading-relaxed">
                <strong>Credential Scope:</strong> Classification reflects platform organizer identity vetting. It does not represent statutory tax-exemption certification or independent external financial audit.
              </div>
            </div>
          )}

          <div>
            <label className="block text-xs font-semibold text-[#191817] mb-1">
              Event Description & Production Notes
            </label>
            <textarea
              rows={2}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Provide context regarding acoustics, technical rider, community purpose..."
              className="w-full px-3.5 py-2 bg-white border border-[#E8E5DC] rounded-xl text-xs sm:text-sm focus:outline-none focus:border-[#C85A32]"
            />
          </div>

          <div className="pt-2 flex items-center justify-end gap-3 border-t border-[#E8E5DC]">
            <button
              type="button"
              onClick={onClose}
              className="px-5 py-2.5 rounded-full border border-[#E8E5DC] text-xs font-medium text-[#6B665E] hover:text-[#191817] hover:bg-[#F4F2EC] transition-colors"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isSubmitting}
              className="px-6 py-2.5 rounded-full bg-[#191817] text-white hover:bg-[#C85A32] text-xs font-medium transition-colors shadow-sm disabled:opacity-50"
            >
              {isSubmitting ? "Publishing Event..." : "Publish Event on STAGE →"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
