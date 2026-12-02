"use client";

import React, { useState, useMemo, useEffect, useCallback } from "react";
import {
  SparklesIcon,
  CheckCircleIcon,
  AlertCircleIcon,
  ShieldCheckIcon,
  DownloadIcon,
  CheckIcon,
  CopyIcon,
  ArrowRightIcon,
} from "@/components/ui/Icons";
import { Badge } from "@/components/ui/Badge";
import { useStageStore } from "@/context/StageStoreContext";
import { api } from "@/services/api";
import {
  MunicipalDocumentStatus,
  MunicipalIntimationDocument,
} from "@/types";

interface OrganiserImpactFlowCopilotProps {
  onPreFillCampaignModal?: (title: string, focusArea: string, targetAmount: number, description: string) => void;
}

const DOCUMENT_TITLE = "Intimation Regarding Proposed Public-Benefit Cultural Event";

export function OrganiserImpactFlowCopilot({ onPreFillCampaignModal }: OrganiserImpactFlowCopilotProps) {
  const { causes, venues, events, bookings, ledger, refreshData, currentUser } = useStageStore();
  const [activeTab, setActiveTab] = useState<"allocation" | "permits" | "drafter">("allocation");

  // Tab 1: Model 1 70/15/15 Net Distributable Revenue Simulator State
  const [selectedCauseId, setSelectedCauseId] = useState(causes[0]?.id || "");
  const [contributionAmount, setContributionAmount] = useState(100000);
  const [refundsAndDeductions, setRefundsAndDeductions] = useState(10000);
  const [isExecutingSettlement, setIsExecutingSettlement] = useState(false);
  const [simulationError, setSimulationError] = useState<string | null>(null);
  const [settlementResult, setSettlementResult] = useState<{
    txId: string;
    campaignTitle: string;
    grossAmount: number;
    refundsAndDeductions: number;
    netDistributable: number;
    causeAmount: number;
    performerAmount: number;
    venueAmount: number;
    proofHash: string;
    timestamp: string;
  } | null>(null);

  const safeDeductions = Math.min(Math.max(0, refundsAndDeductions), contributionAmount);
  const netDistributable = Math.max(0, Math.round((contributionAmount - safeDeductions) * 100) / 100);
  const performerShare = Math.floor(netDistributable * 15) / 100;
  const venueShare = Math.floor(netDistributable * 15) / 100;
  const causeShare = Math.round((netDistributable - performerShare - venueShare) * 100) / 100;

  const selectedCause = causes.find((c) => c.id === selectedCauseId) || causes[0];

  const handleExecuteSimulatedSettlement = async () => {
    setIsExecutingSettlement(true);
    setSimulationError(null);
    try {
      let finalNet = netDistributable;
      let finalCause = causeShare;
      let finalPerf = performerShare;
      let finalVenue = venueShare;

      try {
        const res = await api.previewAllocation(
          contributionAmount,
          15.0,
          70.0,
          15.0,
          safeDeductions
        );
        if (res?.allocation) {
          finalNet = Number(res.allocation.net_distributable_amount);
          finalCause = Number(res.allocation.cause_share);
          finalPerf = Number(res.allocation.performer_share);
          finalVenue = Number(res.allocation.venue_share);
        }
      } catch {
        // Offline deterministic fallback using identical net-distributable formula
      }

      const randomHex = Array.from({ length: 32 }, () =>
        Math.floor(Math.random() * 16).toString(16)
      ).join("");

      setSettlementResult({
        txId: `SIM-PREVIEW-${Date.now().toString(36).toUpperCase()}`,
        campaignTitle: selectedCause?.title || "Youth Arts Education Initiative",
        grossAmount: contributionAmount,
        refundsAndDeductions: safeDeductions,
        netDistributable: finalNet,
        causeAmount: finalCause,
        performerAmount: finalPerf,
        venueAmount: finalVenue,
        proofHash: `0x${randomHex}`,
        timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" }),
      });
    } catch (err: any) {
      setSimulationError(err?.message || "Failed to calculate allocation preview.");
    } finally {
      setIsExecutingSettlement(false);
    }
  };

  // Tab 2: Structured Municipal Benefit Intimation Letter Workflow
  const [letterCauseId, setLetterCauseId] = useState(causes[0]?.id || "");
  const [letterEventId, setLetterEventId] = useState(events[0]?.id || "");
  const [civicVenueId, setCivicVenueId] = useState(venues[0]?.id || "");
  const [civicEventDate, setCivicEventDate] = useState(events[0]?.date || "2026-12-18");
  const [civicGuestCount, setCivicGuestCount] = useState(100);
  const [attendanceMode, setAttendanceMode] = useState<"" | "seated" | "standing" | "mixed">(
    events[0]?.attendanceMode || ""
  );
  const [seatedAttendanceInput, setSeatedAttendanceInput] = useState<number>(50);
  const [standingAttendanceInput, setStandingAttendanceInput] = useState<number>(50);
  const [mixedCapacityLimitInput, setMixedCapacityLimitInput] = useState<number>(100);
  const [recipientAuthority, setRecipientAuthority] = useState("");
  const [recipientDepartment, setRecipientDepartment] = useState("");
  const [recipientAddress, setRecipientAddress] = useState("");

  const [activeDoc, setActiveDoc] = useState<MunicipalIntimationDocument | null>(null);
  const [savedDocs, setSavedDocs] = useState<MunicipalIntimationDocument[]>([]);
  const [isLoadingSavedDocs, setIsLoadingSavedDocs] = useState(false);
  const [savedDocsError, setSavedDocsError] = useState<string | null>(null);
  const [editedLetterText, setEditedLetterText] = useState<string>("");
  const [hasManualTextEdit, setHasManualTextEdit] = useState(false);
  const [hasStructuredChanges, setHasStructuredChanges] = useState(false);
  const [acknowledgementNote, setAcknowledgementNote] = useState("");
  const [isPreviewMode, setIsPreviewMode] = useState(false);
  const [isGeneratingLetter, setIsGeneratingLetter] = useState(false);
  const [isSavingLetter, setIsSavingLetter] = useState(false);
  const [letterError, setLetterError] = useState<string | null>(null);
  const [letterNotice, setLetterNotice] = useState<string | null>(null);
  const [copiedCivicLetter, setCopiedCivicLetter] = useState(false);

  const selectedLetterCause = causes.find((c) => c.id === letterCauseId) || causes[0];
  const selectedLetterEvent = events.find((e) => e.id === letterEventId);
  const selectedCivicVenue = venues.find((v) => v.id === civicVenueId) || venues[0];

  const loadSavedDocs = useCallback(async () => {
    if (typeof window === "undefined") return;
    const token = localStorage.getItem("stage_auth_token");
    if (!token || !currentUser || !["organiser", "admin"].includes(currentUser.role)) return;
    setIsLoadingSavedDocs(true);
    setSavedDocsError(null);
    try {
      const list = await api.listMunicipalIntimations();
      setSavedDocs(Array.isArray(list) ? list : []);
    } catch (err: any) {
      setSavedDocsError(err?.message || "Failed to load saved municipal drafts.");
    } finally {
      setIsLoadingSavedDocs(false);
    }
  }, [currentUser]);

  useEffect(() => {
    loadSavedDocs();
  }, [loadSavedDocs]);

  const handleOpenSavedDoc = (doc: MunicipalIntimationDocument) => {
    const sRec = doc.structuredData?.recipient || {};
    const sEv = doc.structuredData?.event_and_venue || {};
    if (doc.causeId) setLetterCauseId(doc.causeId);
    if (doc.eventId) setLetterEventId(doc.eventId);
    if (doc.venueId) setCivicVenueId(doc.venueId);
    if (sEv.date) setCivicEventDate(sEv.date);
    if (sEv.expected_attendance != null) setCivicGuestCount(Number(sEv.expected_attendance));
    setAttendanceMode((sEv.attendance_mode as "" | "seated" | "standing" | "mixed") || "");
    if (sEv.seated_attendance != null) setSeatedAttendanceInput(Number(sEv.seated_attendance));
    if (sEv.standing_attendance != null) setStandingAttendanceInput(Number(sEv.standing_attendance));
    if (sEv.mixed_capacity_limit != null) setMixedCapacityLimitInput(Number(sEv.mixed_capacity_limit));
    setRecipientAuthority(sRec.authority_name || "");
    setRecipientDepartment(sRec.department || "");
    setRecipientAddress(sRec.address || "");
    setActiveDoc(doc);
    setEditedLetterText(doc.renderedText);
    setHasManualTextEdit(false);
    setHasStructuredChanges(false);
    setLetterError(null);
    setLetterNotice(`Loaded saved intimation v${doc.version} (${doc.status}).`);
  };

  // Mark structured changes if linked event record changes (e.g. via EditEventModal refresh)
  useEffect(() => {
    if (activeDoc && selectedLetterEvent && activeDoc.eventId === selectedLetterEvent.id) {
      setHasStructuredChanges(true);
    }
  }, [
    activeDoc?.id,
    activeDoc?.eventId,
    selectedLetterEvent?.causePercentage,
    selectedLetterEvent?.performerPercentage,
    selectedLetterEvent?.venuePercentage,
    selectedLetterEvent?.attendanceMode,
    selectedLetterEvent?.seats?.total,
  ]);

  const handleSelectLetterEvent = (newEventId: string) => {
    setLetterEventId(newEventId);
    const ev = events.find((e) => e.id === newEventId);
    if (ev) {
      if (ev.date) setCivicEventDate(ev.date);
      const matchedVenue = venues.find((v) => v.name === ev.location.venueName);
      if (matchedVenue) setCivicVenueId(matchedVenue.id);
      if (ev.linkedCause?.id) setLetterCauseId(ev.linkedCause.id);
      setAttendanceMode(ev.attendanceMode || "");
    } else {
      setAttendanceMode("");
    }
  };

  const localFinancialValidation = useMemo(() => {
    const evModel = selectedLetterEvent?.eventModel || selectedLetterEvent?.event_model || "model_1_commercial";
    if (evModel !== "model_1_commercial") {
      return {
        evModel,
        valid: true,
        isDefault: false,
        isLegacy: false,
        cPct: null as number | null,
        pPct: null as number | null,
        vPct: null as number | null,
        error: null as string | null,
      };
    }

    if (!selectedLetterEvent) {
      return {
        evModel,
        valid: true,
        isDefault: true,
        isLegacy: false,
        cPct: 70,
        pPct: 15,
        vPct: 15,
        error: null as string | null,
      };
    }

    const rawC = selectedLetterEvent.causePercentage ?? selectedLetterEvent.cause_percentage ?? null;
    const rawP = selectedLetterEvent.performerPercentage ?? selectedLetterEvent.performer_percentage ?? null;
    const rawV = selectedLetterEvent.venuePercentage ?? selectedLetterEvent.venue_percentage ?? null;

    if (rawC == null && rawP == null && rawV == null) {
      return {
        evModel,
        valid: true,
        isDefault: true,
        isLegacy: false,
        cPct: 70,
        pPct: 15,
        vPct: 15,
        error: null as string | null,
      };
    }

    if (rawC == null || rawP == null || rawV == null) {
      return {
        evModel,
        valid: false,
        isDefault: false,
        isLegacy: rawC != null,
        cPct: rawC,
        pPct: rawP,
        vPct: rawV,
        error: `Incomplete Model 1 financial allocation: Cause=${rawC != null ? `${rawC}%` : "Not set"}, Performer=${rawP != null ? `${rawP}%` : "Not set"}, Venue=${rawV != null ? `${rawV}%` : "Not set"}. Default 15% values cannot be substituted.`,
      };
    }

    const total = Math.round((rawC + rawP + rawV) * 100) / 100;
    if (total !== 100 || rawC <= rawP || rawC <= rawV) {
      return {
        evModel,
        valid: false,
        isDefault: false,
        isLegacy: false,
        cPct: rawC,
        pPct: rawP,
        vPct: rawV,
        error: `Inconsistent Model 1 allocation: Cause (${rawC}%) + Performer (${rawP}%) + Venue (${rawV}%) = ${total}% (must equal 100% with Cause largest and 0% platform fee).`,
      };
    }

    const isDefault = rawC === 70 && rawP === 15 && rawV === 15;
    return {
      evModel,
      valid: true,
      isDefault,
      isLegacy: !isDefault,
      cPct: rawC,
      pPct: rawP,
      vPct: rawV,
      error: null as string | null,
    };
  }, [selectedLetterEvent]);

  const localValidation = useMemo(() => {
    const missing: string[] = [];
    const contradictions: string[] = [];

    if (!recipientAuthority.trim()) {
      missing.push("Recipient municipal authority (organiser input required)");
    }
    if (!recipientAddress.trim()) {
      missing.push("Verified recipient office address (organiser input required)");
    }
    if (!selectedLetterCause) {
      missing.push("Campaign selection required");
    }

    if (!localFinancialValidation.valid && localFinancialValidation.error) {
      contradictions.push(localFinancialValidation.error);
    }

    const venueSeated = selectedCivicVenue?.capacity?.seated;
    const venueStanding = selectedCivicVenue?.capacity?.standing;
    const eventCap = selectedLetterEvent?.seats?.total;

    if (!attendanceMode) {
      missing.push("Attendance configuration mode ('seated', 'standing', or 'mixed' — organiser input required)");
    } else if (attendanceMode === "seated") {
      if (venueSeated != null && civicGuestCount > venueSeated) {
        contradictions.push(
          `Capacity contradiction: Expected seated attendance (${civicGuestCount}) exceeds venue seated capacity (${venueSeated}).`
        );
      } else if (eventCap != null && civicGuestCount > eventCap) {
        contradictions.push(
          `Capacity contradiction: Expected attendance (${civicGuestCount}) exceeds event seat capacity (${eventCap}).`
        );
      }
    } else if (attendanceMode === "standing") {
      if (venueStanding != null && civicGuestCount > venueStanding) {
        contradictions.push(
          `Capacity contradiction: Expected standing attendance (${civicGuestCount}) exceeds venue standing capacity (${venueStanding}).`
        );
      } else if (eventCap != null && civicGuestCount > eventCap) {
        contradictions.push(
          `Capacity contradiction: Expected attendance (${civicGuestCount}) exceeds event seat capacity (${eventCap}).`
        );
      }
    } else if (attendanceMode === "mixed") {
      const splitTotal = seatedAttendanceInput + standingAttendanceInput;
      if (splitTotal !== civicGuestCount) {
        contradictions.push(
          `Mixed attendance mismatch: seated (${seatedAttendanceInput}) + standing (${standingAttendanceInput}) = ${splitTotal}, expected total (${civicGuestCount}).`
        );
      }
      if (venueSeated != null && seatedAttendanceInput > venueSeated) {
        contradictions.push(
          `Capacity contradiction: Seated portion (${seatedAttendanceInput}) exceeds venue seated capacity (${venueSeated}).`
        );
      }
      if (venueStanding != null && mixedCapacityLimitInput > venueStanding) {
        contradictions.push(
          `Invalid mixed rule: mixed limit (${mixedCapacityLimitInput}) exceeds venue standing envelope (${venueStanding}).`
        );
      }
      if (splitTotal > mixedCapacityLimitInput) {
        contradictions.push(
          `Capacity contradiction: Combined mixed attendance (${splitTotal}) exceeds mixed capacity limit (${mixedCapacityLimitInput}).`
        );
      }
    }

    return {
      missing,
      contradictions,
      submissionReady: missing.length === 0 && contradictions.length === 0,
    };
  }, [
    recipientAuthority,
    recipientAddress,
    selectedLetterCause,
    selectedCivicVenue,
    selectedLetterEvent,
    civicGuestCount,
    attendanceMode,
    seatedAttendanceInput,
    standingAttendanceInput,
    mixedCapacityLimitInput,
    localFinancialValidation,
  ]);

  const buildLocalDraftText = () => {
    const evModel = localFinancialValidation.evModel;
    let financialSection = "";
    if (evModel === "model_2_open_talent") {
      financialSection = [
        "E. FINANCIAL TRANSPARENCY",
        "- Event Model: Model 2 — Open Talent Showcase",
        "- Admission & Financials: Free community admission / RSVP only. No paid-event revenue split applies.",
      ].join("\n");
    } else if (evModel === "model_3_cause_driven") {
      financialSection = [
        "E. FINANCIAL TRANSPARENCY",
        "- Event Model: Model 3 — Cause-Driven Community Performance",
        "- Voluntary Donations: Voluntary donations are separate from event admission and allocated 100% to the cause endowment with zero deductions.",
      ].join("\n");
    } else if (!localFinancialValidation.valid) {
      financialSection = [
        "E. FINANCIAL TRANSPARENCY",
        "- Event Model: Model 1 — Public-Benefit Fundraising Event",
        "- Allocation Validation Status: BLOCKED / INCONSISTENT ALLOCATION",
        `- Validation Error: ${localFinancialValidation.error}`,
      ].join("\n");
    } else {
      const policyLabel = localFinancialValidation.isDefault
        ? "Current Approved Model 1 Default (model_1_70_15_15_v1)"
        : "Legacy / Historical Event Allocation (distinct from current approved Model 1 default 70/15/15)";
      financialSection = [
        "E. FINANCIAL TRANSPARENCY",
        "- Event Model: Model 1 — Public-Benefit Fundraising Event",
        `- Allocation Classification: ${policyLabel}`,
        "- Revenue Base: Net distributable revenue (after applicable refunds and approved deductions)",
        `- Cause / Public Benefit: ${localFinancialValidation.cPct}%`,
        `- Performer: ${localFinancialValidation.pPct}%`,
        `- Venue Provider: ${localFinancialValidation.vPct}%`,
        "- Platform Fee / Unapproved Deductions: 0%",
        "- Total Allocated Percentage: 100%",
        "- Audit Status: Platform configuration (not independently audited)",
      ].join("\n");
    }

    const alerts: string[] = [];
    localValidation.contradictions.forEach((c) => alerts.push(`- [CONTRADICTION] ${c}`));
    localValidation.missing.forEach((m) => alerts.push(`- [MISSING INFORMATION] ${m}`));

    const capStatusText = !attendanceMode
      ? "MISSING CONFIGURATION — Organiser attendance mode required"
      : localValidation.contradictions.some((c) => c.toLowerCase().includes("capacity") || c.toLowerCase().includes("mixed"))
        ? "CONTRADICTION FLAGGED — Expected attendance exceeds applicable capacity"
        : "PASSED";

    return [
      DOCUMENT_TITLE,
      "=".repeat(DOCUMENT_TITLE.length),
      "",
      "NOTICE: Draft for Organiser Review. This intimation is not a permit, licence, approval, or statutory certification.",
      ...(alerts.length ? ["", "VALIDATION ALERTS (ACTION REQUIRED BEFORE SUBMISSION):", ...alerts] : []),
      "",
      "A. RECIPIENT DETAILS",
      `- Municipal Authority: ${recipientAuthority.trim() || "[ORGANISER INPUT REQUIRED: Relevant Municipal Authority]"}`,
      `- Department: ${recipientDepartment.trim() || "[Organiser input required if applicable]"}`,
      `- Office Address: ${recipientAddress.trim() || "[ORGANISER INPUT REQUIRED: Verified Office Address]"}`,
      "",
      "B. ORGANISER AND CAMPAIGN DETAILS",
      `- Organiser Representative: ${currentUser?.name || selectedLetterCause?.organizer.name || "[Missing organiser]"}`,
      `- Organisation: ${selectedLetterCause?.organizer.name || "[Missing organisation]"} (${selectedLetterCause?.organizer.type || "Unverified"})`,
      `- Platform Record Status: ${selectedLetterCause?.organizer.verified ? "Platform-vetted organiser profile" : "Pending verification"} (Note: 80G/12A statutory tax registration is NOT verified in platform records)`,
      `- Campaign Name: ${selectedLetterCause?.title || "[Missing campaign]"}`,
      `- Cause Objective: ${selectedLetterCause?.tagline || selectedLetterCause?.description || "[Not specified]"}`,
      "",
      "C. EVENT AND VENUE DETAILS",
      `- Event Name: ${selectedLetterEvent?.title || "[Select or link showcase]"}`,
      `- Date & Schedule: ${civicEventDate}${selectedLetterEvent?.time ? ` at ${selectedLetterEvent.time}` : ""}`,
      `- Venue Name: ${selectedCivicVenue?.name || "[Missing venue]"}`,
      `- Verified Venue Address: ${selectedCivicVenue?.location.address || "[Missing address]"}${selectedCivicVenue?.location.city ? `, ${selectedCivicVenue.location.city}` : ""}`,
      `- Venue Capacity: ${selectedCivicVenue ? `${selectedCivicVenue.capacity.seated} seated / ${selectedCivicVenue.capacity.standing} standing` : "Unknown"}`,
      `- Attendance Configuration Mode: ${attendanceMode ? attendanceMode.toUpperCase() : "[ORGANISER INPUT REQUIRED: seated / standing / mixed]"}`,
      `- Expected Attendance: ${civicGuestCount}${attendanceMode === "mixed" ? ` (Seated: ${seatedAttendanceInput}, Standing: ${standingAttendanceInput}, Mixed Limit: ${mixedCapacityLimitInput})` : ""}`,
      `- Capacity Validation: ${capStatusText}`,
      "",
      "D. COMPLIANCE AND CIVIC GUIDANCE",
      "- Verification Status: Only unverified sample planning guidance (UNVERIFIED_SAMPLE_GUIDANCE_FOR_SIMULATION_ONLY) is available locally. Generate via CivicAssist backend for RAG citations; all municipal/noise/curfew requirements require independent verification with local authorities.",
      "",
      financialSection,
      "",
      "F. AUTHORISED REPRESENTATIVE & PLATFORM IDENTITY",
      "Respectfully submitted for review/intimation only,",
      "",
      "_______________________________",
      `Name: ${currentUser?.name || selectedLetterCause?.organizer.name || "[Authorised Organiser Representative]"}`,
      "Role: Authorised Organiser Representative",
      `Organisation: ${selectedLetterCause?.organizer.name || "[Organising Body]"}`,
      "Workflow Facilitation: Prepared using STAGE as a coordination workflow platform; STAGE is not a government or certifying authority.",
    ].join("\n");
  };

  const displayedLetterText = editedLetterText || activeDoc?.renderedText || buildLocalDraftText();

  const handleGenerateBackendLetter = async () => {
    setIsGeneratingLetter(true);
    setLetterError(null);
    setLetterNotice(null);
    try {
      const doc = await api.generateMunicipalIntimation({
        causeId: letterCauseId || undefined,
        eventId: letterEventId || undefined,
        venueId: civicVenueId || undefined,
        eventDate: civicEventDate || undefined,
        expectedAttendance: civicGuestCount,
        attendanceMode: attendanceMode || undefined,
        seatedAttendance: attendanceMode === "mixed" ? seatedAttendanceInput : undefined,
        standingAttendance: attendanceMode === "mixed" ? standingAttendanceInput : undefined,
        mixedCapacityLimit: attendanceMode === "mixed" ? mixedCapacityLimitInput : undefined,
        recipient: {
          authorityName: recipientAuthority.trim() || undefined,
          department: recipientDepartment.trim() || undefined,
          address: recipientAddress.trim() || undefined,
        },
      });
      setActiveDoc(doc);
      setEditedLetterText(doc.renderedText);
      setHasManualTextEdit(false);
      setHasStructuredChanges(false);
      await loadSavedDocs();
      setLetterNotice(
        doc.validationReport.submission_ready
          ? `Structured draft v${doc.version} generated (${doc.status}).`
          : `Draft v${doc.version} generated with validation alerts requiring organiser resolution before submission.`
      );
    } catch (err: any) {
      // Fall back cleanly to factual local structured draft when offline or unauthenticated
      setEditedLetterText(buildLocalDraftText());
      setLetterError(
        err?.message
          ? `Backend document service unavailable (${err.message}). Showing factual local draft preview without server persistence.`
          : "Backend document service unavailable. Showing factual local draft preview."
      );
    } finally {
      setIsGeneratingLetter(false);
    }
  };

  const [isApplyingStandardAlloc, setIsApplyingStandardAlloc] = useState(false);
  const [confirmAllocReset, setConfirmAllocReset] = useState(false);

  const handleApplyStandardAllocation = async () => {
    if (!selectedLetterEvent) return;
    setIsApplyingStandardAlloc(true);
    setLetterError(null);
    setLetterNotice(null);
    try {
      await api.applyStandardAllocation(selectedLetterEvent.id);
      setConfirmAllocReset(false);
      await refreshData();
      await handleGenerateBackendLetter();
      setLetterNotice("Standard 70/15/15 Model 1 allocation applied and municipal draft refreshed.");
    } catch (err: any) {
      setLetterError(err?.message || "Failed to apply standard 70/15/15 allocation.");
    } finally {
      setIsApplyingStandardAlloc(false);
    }
  };

  const handleSaveEditedDraft = async (forceRegenerate = false) => {
    if (!activeDoc) return;
    setIsSavingLetter(true);
    setLetterError(null);
    setLetterNotice(null);
    try {
      const shouldRegenerateFromStructured = forceRegenerate || (hasStructuredChanges && !hasManualTextEdit);
      const updated = await api.updateMunicipalIntimation(activeDoc.id, {
        renderedText: shouldRegenerateFromStructured ? undefined : editedLetterText,
        recipient: {
          authorityName: recipientAuthority.trim() || undefined,
          department: recipientDepartment.trim() || undefined,
          address: recipientAddress.trim() || undefined,
        },
        expectedAttendance: civicGuestCount,
        attendanceMode: attendanceMode || undefined,
        seatedAttendance: attendanceMode === "mixed" ? seatedAttendanceInput : undefined,
        standingAttendance: attendanceMode === "mixed" ? standingAttendanceInput : undefined,
        mixedCapacityLimit: attendanceMode === "mixed" ? mixedCapacityLimitInput : undefined,
        eventDate: civicEventDate,
        reason: shouldRegenerateFromStructured
          ? "Regenerated from updated structured records in ImpactFlow & Civic Co-Pilot"
          : "Organiser edited draft in ImpactFlow & Civic Co-Pilot",
      });
      setActiveDoc(updated);
      setEditedLetterText(updated.renderedText);
      setHasManualTextEdit(false);
      setHasStructuredChanges(false);
      await loadSavedDocs();
      setLetterNotice(
        shouldRegenerateFromStructured
          ? `Regenerated revision v${updated.version} from updated authoritative records (${updated.status}).`
          : `Saved revision v${updated.version} as Draft.`
      );
    } catch (err: any) {
      setLetterError(err?.message || "Failed to save edited draft.");
    } finally {
      setIsSavingLetter(false);
    }
  };

  const handleTransitionStatus = async (status: MunicipalDocumentStatus, customNote?: string) => {
    if (!activeDoc) return;
    setIsSavingLetter(true);
    setLetterError(null);
    setLetterNotice(null);
    try {
      const updated = await api.transitionMunicipalIntimationStatus(
        activeDoc.id,
        status,
        customNote || `Organiser marked document '${status}'.`
      );
      setActiveDoc(updated);
      await loadSavedDocs();
      setLetterNotice(`Document status updated to '${updated.status}'.`);
    } catch (err: any) {
      setLetterError(err?.message || `Failed to transition status to '${status}'.`);
    } finally {
      setIsSavingLetter(false);
    }
  };

  const handleCopyCivicLetter = () => {
    navigator.clipboard.writeText(displayedLetterText);
    setCopiedCivicLetter(true);
    setTimeout(() => setCopiedCivicLetter(false), 3000);
  };

  const handleDownloadCivicLetter = () => {
    const blob = new Blob([displayedLetterText], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.setAttribute("download", `STAGE-Municipal-Intimation-${selectedLetterCause?.id || "draft"}.txt`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  };

  // Tab 3: Campaign Drafter state
  const [draftFocus, setDraftFocus] = useState("Youth Arts Education");
  const [draftGoal, setDraftGoal] = useState("₹5,00,000");
  const [draftBeneficiary] = useState("Underfunded rural school music programs in Sundarbans");
  const [generatedDraft, setGeneratedDraft] = useState<{
    title: string;
    tagline: string;
    description: string;
  }>({
    title: "Sundarbans Folk Strings Classroom Initiative",
    tagline: "Equipping 120 rural students with handmade dotara and harmonium kits through touring artist pledges.",
    description:
      "Every Model 1 fundraising event allocates net distributable revenue (after refunds and approved deductions) by default as 70% Cause / Public Benefit, 15% Performer, and 15% Venue Provider, while Model 3 voluntary donations flow 100% directly to the cause endowment.",
  });

  const handleGenerateDraft = () => {
    setGeneratedDraft({
      title: `${draftFocus}: ${draftBeneficiary.split(" ")[0]} Initiative`,
      tagline: `Mobilizing cultural fundraising for ${draftBeneficiary}.`,
      description: `Targeting ${draftGoal} to establish sustained community access. Under STAGE's Model 1 default framework, 70% of net distributable revenue funds the Cause / Public Benefit pool, 15% compensates Performers, and 15% supports Venue Providers (zero hidden platform deductions). Model 3 voluntary donations flow 100% to the cause.`,
    });
  };

  const civicDocuments = [
    {
      id: "DOC-CIVIC-001",
      title: "Coastal Zone & Heritage Open-Air Performance Guidelines (Chennai)",
      jurisdiction: "Greater Chennai Corporation & Heritage Conservation Committee (Sample Guidelines)",
      source: "backend/data/civic_guidelines/DOC-CIVIC-001_chennai_coastal_heritage_regulations.json",
      status: "UNVERIFIED_SAMPLE_GUIDANCE_FOR_SIMULATION_ONLY",
    },
    {
      id: "DOC-CIVIC-002",
      title: "Riverfront Cultural Heritage & Acoustic Guidelines (Kolkata)",
      jurisdiction: "Kolkata Municipal Corporation & Heritage Cell (Sample Guidelines)",
      source: "backend/data/civic_guidelines/DOC-CIVIC-002_kolkata_riverfront_heritage_precincts.json",
      status: "UNVERIFIED_SAMPLE_GUIDANCE_FOR_SIMULATION_ONLY",
    },
    {
      id: "DOC-CIVIC-003",
      title: "Municipal Botanical Parks & Civic Esplanades Protocols",
      jurisdiction: "Department of Parks & Urban Commons (Sample Planning Directives)",
      source: "backend/data/civic_guidelines/DOC-CIVIC-003_public_parks_sound_management.json",
      status: "UNVERIFIED_SAMPLE_GUIDANCE_FOR_SIMULATION_ONLY",
    },
    {
      id: "DOC-CIVIC-004",
      title: "Private Indoor Theatres & Acoustic Studios Standard Guide",
      jurisdiction: "STAGE Association of Independent Performing Spaces (Sample Operating Practice)",
      source: "backend/data/civic_guidelines/DOC-CIVIC-004_private_acoustic_venues_operating_procedures.json",
      status: "UNVERIFIED_SAMPLE_GUIDANCE_FOR_SIMULATION_ONLY",
    },
  ];

  const activeMissing = activeDoc ? activeDoc.validationReport.missing_fields : localValidation.missing;
  const activeContradictions = activeDoc
    ? activeDoc.validationReport.contradictions.map((c) => c.message)
    : localValidation.contradictions;
  const activeSubmissionReady = activeDoc ? activeDoc.validationReport.submission_ready : localValidation.submissionReady;

  return (
    <div className="bg-white rounded-2xl border border-[#E8E5DC] p-6 shadow-2xs space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-[#F4F2EC] pb-4">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-[#C85A32]/10 text-[#C85A32] flex items-center justify-center shrink-0">
            <SparklesIcon size={20} />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h2 className="font-editorial text-xl font-medium text-[#191817]">
                ImpactFlow & Civic Co-Pilot
              </h2>
              <Badge variant="terracotta" size="sm">
                Model 1: 70 / 15 / 15
              </Badge>
            </div>
            <p className="text-xs text-[#6B665E]">
              Deterministic net-distributable allocation calculator, structured municipal intimation drafting, and campaign assistant.
            </p>
          </div>
        </div>

        {/* Tab Selector */}
        <div className="flex items-center gap-1 p-1 bg-[#F4F2EC] rounded-xl text-xs font-medium shrink-0">
          <button
            onClick={() => setActiveTab("allocation")}
            className={`px-3 py-1.5 rounded-lg transition-colors ${
              activeTab === "allocation"
                ? "bg-white text-[#191817] shadow-2xs font-semibold"
                : "text-[#6B665E] hover:text-[#191817]"
            }`}
          >
            70/15/15 Allocation
          </button>
          <button
            onClick={() => setActiveTab("permits")}
            className={`px-3 py-1.5 rounded-lg transition-colors ${
              activeTab === "permits"
                ? "bg-white text-[#191817] shadow-2xs font-semibold"
                : "text-[#6B665E] hover:text-[#191817]"
            }`}
          >
            Municipal Intimation (RAG)
          </button>
          <button
            onClick={() => setActiveTab("drafter")}
            className={`px-3 py-1.5 rounded-lg transition-colors ${
              activeTab === "drafter"
                ? "bg-white text-[#191817] shadow-2xs font-semibold"
                : "text-[#6B665E] hover:text-[#191817]"
            }`}
          >
            Campaign Drafter
          </button>
        </div>
      </div>

      {/* Tab 1: Interactive 70/15/15 Model 1 Net Distributable Revenue Calculator */}
      {activeTab === "allocation" && (
        <div className="space-y-5">
          <div className="p-3.5 rounded-xl bg-[#FAF4EB] border border-[#ECD9BA] text-xs text-[#A66E2E] flex items-start gap-2.5">
            <ShieldCheckIcon size={18} className="shrink-0 mt-0.5" />
            <div className="space-y-1">
              <div className="flex items-center gap-2 flex-wrap">
                <strong>Model 1 Authoritative Default (70% / 15% / 15%):</strong>
                <Badge variant="status" size="sm">
                  Net Distributable Revenue · Simulated Preview
                </Badge>
              </div>
              <p className="text-[11px] leading-relaxed text-[#7A4B1A]">
                Default Model 1 events allocate 100% of <strong>net distributable revenue</strong> (Gross Ticket Sales minus applicable refunds and approved deductions) as <strong>70% Cause / Public Benefit</strong>, <strong>15% Performer</strong>, and <strong>15% Venue Provider</strong>, with zero hidden platform fee or unexplained statutory reserve.
              </p>
            </div>
          </div>

          {simulationError && (
            <div className="p-3 rounded-xl bg-[#FDF0ED] border border-[#F8D2C9] text-[#C53030] text-xs">
              {simulationError}
            </div>
          )}

          {/* Interactive Calculator Inputs */}
          <div className="p-4 rounded-xl border border-[#E8E5DC] bg-[#FAFAF7] space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div>
                <label className="block text-xs font-semibold text-[#191817] mb-1">
                  Target Cause Campaign
                </label>
                <select
                  value={selectedCauseId}
                  onChange={(e) => setSelectedCauseId(e.target.value)}
                  className="w-full text-xs p-2.5 rounded-xl border border-[#E8E5DC] bg-white text-[#191817] focus:outline-none focus:border-[#C85A32]"
                >
                  {causes.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.title} ({c.focusArea})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-xs font-semibold text-[#191817] mb-1">
                  Gross Ticket Sales (₹)
                </label>
                <input
                  type="number"
                  min={100}
                  step={100}
                  value={contributionAmount}
                  onChange={(e) => setContributionAmount(Math.max(100, parseInt(e.target.value, 10) || 100))}
                  className="w-full text-xs p-2.5 rounded-xl border border-[#E8E5DC] bg-white text-[#191817] focus:outline-none focus:border-[#C85A32]"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-[#191817] mb-1">
                  Refunds & Approved Deductions (₹)
                </label>
                <input
                  type="number"
                  min={0}
                  max={contributionAmount}
                  step={100}
                  value={refundsAndDeductions}
                  onChange={(e) =>
                    setRefundsAndDeductions(
                      Math.min(contributionAmount, Math.max(0, parseInt(e.target.value, 10) || 0))
                    )
                  }
                  className="w-full text-xs p-2.5 rounded-xl border border-[#E8E5DC] bg-white text-[#191817] focus:outline-none focus:border-[#C85A32]"
                />
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <div className="flex items-center gap-2 flex-wrap">
                <span className="text-[#8E897F] text-[11px] font-mono">Quick Gross Presets:</span>
                {[1000, 10000, 50000, 100000].map((amt) => (
                  <button
                    key={amt}
                    type="button"
                    onClick={() => setContributionAmount(amt)}
                    className={`px-2.5 py-1 rounded-lg border text-xs font-mono transition-colors ${
                      contributionAmount === amt
                        ? "bg-[#191817] text-white border-[#191817]"
                        : "bg-white text-[#5A554D] border-[#E8E5DC] hover:border-[#C85A32]"
                    }`}
                  >
                    ₹{amt.toLocaleString()}
                  </button>
                ))}
              </div>
              <div className="font-mono text-xs text-[#191817]">
                Net Distributable Revenue: <strong className="text-[#2D6638]">₹{netDistributable.toLocaleString()}</strong>
              </div>
            </div>

            {/* Live 70/15/15 Partition Breakdown Cards */}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3 pt-2">
              <div className="p-4 rounded-xl border border-[#CFE4CF] bg-white space-y-1.5 shadow-2xs">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-semibold text-[#191817]">70% Cause / Public Benefit</span>
                  <span className="px-2 py-0.5 rounded text-[10px] font-mono bg-[#EDF5ED] text-[#2D6638] font-bold">
                    Primary Cause
                  </span>
                </div>
                <div className="font-editorial text-2xl font-bold text-[#2D6638]">
                  ₹{causeShare.toLocaleString()}
                </div>
                <p className="text-[11px] text-[#6B665E] leading-relaxed">
                  70% of net distributable revenue allocated to the verified campaign pool (incl. cent remainder reconciliation).
                </p>
              </div>

              <div className="p-4 rounded-xl border border-[#F5DACD] bg-white space-y-1.5 shadow-2xs">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-semibold text-[#191817]">15% Performer Share</span>
                  <span className="px-2 py-0.5 rounded text-[10px] font-mono bg-[#FBF0EB] text-[#C85A32] font-bold">
                    Performer
                  </span>
                </div>
                <div className="font-editorial text-2xl font-bold text-[#C85A32]">
                  ₹{performerShare.toLocaleString()}
                </div>
                <p className="text-[11px] text-[#6B665E] leading-relaxed">
                  15% of net distributable revenue allocated to performing artists.
                </p>
              </div>

              <div className="p-4 rounded-xl border border-[#E8E5DC] bg-white space-y-1.5 shadow-2xs">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-semibold text-[#191817]">15% Venue Provider</span>
                  <span className="px-2 py-0.5 rounded text-[10px] font-mono bg-[#F4F2EC] text-[#191817] font-bold">
                    Venue Host
                  </span>
                </div>
                <div className="font-editorial text-2xl font-bold text-[#191817]">
                  ₹{venueShare.toLocaleString()}
                </div>
                <p className="text-[11px] text-[#6B665E] leading-relaxed">
                  15% of net distributable revenue allocated to stage/venue provider.
                </p>
              </div>
            </div>

            <div className="p-3 bg-white rounded-xl border border-[#E8E5DC] text-xs text-[#5A554D] flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div className="flex items-center gap-2">
                <CheckCircleIcon size={16} className="text-[#2D6638] shrink-0" />
                <span>
                  Exact reconciliation: ₹{causeShare.toLocaleString()} (70%) + ₹{performerShare.toLocaleString()} (15%) + ₹{venueShare.toLocaleString()} (15%) = <strong>₹{netDistributable.toLocaleString()} Net Distributable</strong>.
                </span>
              </div>

              <button
                type="button"
                onClick={handleExecuteSimulatedSettlement}
                disabled={isExecutingSettlement}
                className="inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-xl bg-[#191817] hover:bg-[#C85A32] text-white text-xs font-semibold transition-colors shrink-0 shadow-2xs disabled:opacity-50"
              >
                <SparklesIcon size={14} />
                <span>{isExecutingSettlement ? "Calculating Preview..." : "Preview Backend Allocation"}</span>
              </button>
            </div>
          </div>

          {settlementResult && (
            <div className="p-5 rounded-xl border border-[#CFE4CF] bg-[#EDF5ED]/40 space-y-3 animate-in fade-in">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-[#CFE4CF] pb-3">
                <div className="flex items-center gap-2">
                  <CheckCircleIcon size={18} className="text-[#2D6638]" />
                  <span className="font-editorial text-base font-semibold text-[#191817]">
                    Simulated Allocation Preview Confirmed
                  </span>
                  <Badge variant="status" size="sm">
                    SIMULATED_PREVIEW
                  </Badge>
                </div>
                <span className="text-[11px] font-mono text-[#6B665E]">
                  Timestamp: {settlementResult.timestamp}
                </span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
                <div>
                  <span className="text-[10px] font-mono uppercase text-[#8E897F] block">Preview ID</span>
                  <code className="font-bold text-[#191817]">{settlementResult.txId}</code>
                </div>
                <div>
                  <span className="text-[10px] font-mono uppercase text-[#8E897F] block">Net Distributable Base</span>
                  <span className="font-medium text-[#191817]">
                    ₹{settlementResult.netDistributable.toLocaleString()} (Gross ₹{settlementResult.grossAmount.toLocaleString()} - ₹{settlementResult.refundsAndDeductions.toLocaleString()})
                  </span>
                </div>
                <div>
                  <span className="text-[10px] font-mono uppercase text-[#8E897F] block">Cause / Performer / Venue</span>
                  <span className="font-mono text-[#2D6638] font-semibold">
                    ₹{settlementResult.causeAmount.toLocaleString()} / ₹{settlementResult.performerAmount.toLocaleString()} / ₹{settlementResult.venueAmount.toLocaleString()}
                  </span>
                </div>
                <div>
                  <span className="text-[10px] font-mono uppercase text-[#8E897F] block">Target Campaign</span>
                  <span className="text-[11px] text-[#191817] truncate block">{settlementResult.campaignTitle}</span>
                </div>
              </div>

              <div className="pt-2 border-t border-[#CFE4CF] flex justify-end">
                <button
                  type="button"
                  onClick={() => {
                    document.getElementById("settlement-ledger")?.scrollIntoView({ behavior: "smooth" });
                  }}
                  className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#2D6638] hover:underline"
                >
                  <span>View in Settlement Ledger</span>
                  <ArrowRightIcon size={12} />
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Tab 2: Structured Municipal Benefit Intimation Letter (CivicAssist Grounded) */}
      {activeTab === "permits" && (
        <div className="space-y-5">
          <div className="p-3.5 rounded-xl bg-[#FAF4EB] border border-[#ECD9BA] text-xs text-[#A66E2E] flex items-start gap-2.5">
            <ShieldCheckIcon size={18} className="shrink-0 mt-0.5" />
            <div className="space-y-1">
              <div className="flex items-center gap-2 flex-wrap">
                <strong>CivicAssist Source Transparency Notice:</strong>
                <Badge variant="status" size="sm">
                  UNVERIFIED_SAMPLE_GUIDANCE_FOR_SIMULATION_ONLY
                </Badge>
              </div>
              <p className="text-[11px] leading-relaxed text-[#7A4B1A]">
                Documents in the CivicAssist corpus are sample planning materials only. Applicable permissions, sound limits, curfews, and recipient departments require independent verification with local authorities. Generated letters are Draft intimations for organiser review and never constitute official permits or approvals.
              </p>
            </div>
          </div>

          {/* Corpus / Retrieved Citations */}
          <div className="space-y-3">
            <span className="text-xs font-mono uppercase text-[#8E897F] block">
              {activeDoc?.ragSources?.length
                ? `Retrieved CivicAssist Citations (${activeDoc.ragSources.length})`
                : "Sample Municipal Reference Corpus (Requires Local Verification)"}
            </span>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {(activeDoc?.ragSources?.length ? activeDoc.ragSources : civicDocuments).map((doc: any, idx: number) => (
                <div
                  key={`${doc.document_id || doc.id}-${idx}`}
                  className="p-3.5 rounded-xl border border-[#E8E5DC] bg-[#FAFAF7] space-y-1.5 text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-[#191817]">
                      {doc.document_title || doc.title}
                    </span>
                    <code className="text-[10px] font-mono bg-white px-1.5 py-0.5 rounded border border-[#E8E5DC] text-[#C85A32] shrink-0">
                      {doc.document_id || doc.id}
                    </code>
                  </div>
                  <div className="text-[11px] text-[#6B665E]">
                    <strong>Authority:</strong> {doc.issuing_authority || doc.jurisdiction}
                  </div>
                  {doc.excerpt && (
                    <p className="text-[11px] text-[#5A554D] leading-relaxed pt-1">
                      &ldquo;{doc.excerpt}&rdquo;
                    </p>
                  )}
                  <div className="pt-1 flex items-center justify-between text-[10px] font-mono text-[#8E897F] border-t border-[#E8E5DC]">
                    <span className="truncate">{doc.source_file || doc.source}</span>
                    <span className="text-[#A66E2E] shrink-0 ml-2">
                      {doc.is_verified_official ? "VERIFIED" : "UNVERIFIED SAMPLE"}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Structured Intimation Generator */}
          <div className="p-4 rounded-xl border border-[#E8E5DC] bg-white space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-[#F4F2EC] pb-3">
              <div>
                <div className="flex items-center gap-2 flex-wrap">
                  <h3 className="font-editorial text-base font-medium text-[#191817]">
                    {DOCUMENT_TITLE}
                  </h3>
                  {activeDoc && (
                    <>
                      <Badge variant="terracotta" size="sm">
                        {activeDoc.status}
                      </Badge>
                      <span className="text-[10px] font-mono text-[#8E897F]">
                        v{activeDoc.version} · {activeDoc.generationMode}
                      </span>
                    </>
                  )}
                </div>
                <p className="text-xs text-[#6B665E]">
                  Factual intimation assembled from verified campaign, event, venue, and Model 1/2/3 financial records.
                </p>
              </div>
              <div className="flex items-center flex-wrap gap-2">
                <button
                  type="button"
                  onClick={handleGenerateBackendLetter}
                  disabled={isGeneratingLetter}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#C85A32] text-white hover:bg-[#B34D28] text-xs font-medium transition-colors disabled:opacity-50"
                >
                  <SparklesIcon size={13} />
                  <span>{isGeneratingLetter ? "Generating..." : "Generate Structured Draft"}</span>
                </button>
                <button
                  type="button"
                  onClick={handleCopyCivicLetter}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-[#E8E5DC] bg-white hover:bg-[#F4F2EC] text-xs font-medium text-[#191817] transition-colors"
                >
                  {copiedCivicLetter ? <CheckIcon size={13} className="text-[#2D6638]" /> : <CopyIcon size={13} />}
                  <span>{copiedCivicLetter ? "Copied!" : "Copy"}</span>
                </button>
                <button
                  type="button"
                  onClick={handleDownloadCivicLetter}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#191817] text-white hover:bg-[#C85A32] text-xs font-medium transition-colors shadow-2xs"
                >
                  <DownloadIcon size={13} />
                  <span>Export (.txt)</span>
                </button>
              </div>
            </div>

            {/* Structured Inputs */}
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div>
                <label className="block text-xs font-medium text-[#191817] mb-1">Campaign</label>
                <select
                  value={letterCauseId}
                  onChange={(e) => setLetterCauseId(e.target.value)}
                  className="w-full text-xs p-2 rounded-lg border border-[#E8E5DC] bg-white text-[#191817]"
                >
                  {causes.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.title}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-[#191817] mb-1">Linked Event</label>
                <select
                  value={letterEventId}
                  onChange={(e) => handleSelectLetterEvent(e.target.value)}
                  className="w-full text-xs p-2 rounded-lg border border-[#E8E5DC] bg-white text-[#191817]"
                >
                  <option value="">No specific event linked</option>
                  {events.map((ev) => (
                    <option key={ev.id} value={ev.id}>
                      {ev.title} ({ev.eventModel || ev.event_model || "model_1"})
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-[#191817] mb-1">Target Venue</label>
                <select
                  value={civicVenueId}
                  onChange={(e) => setCivicVenueId(e.target.value)}
                  className="w-full text-xs p-2 rounded-lg border border-[#E8E5DC] bg-white text-[#191817]"
                >
                  {venues.map((v) => (
                    <option key={v.id} value={v.id}>
                      {v.name} ({v.location.city} · {v.capacity.seated} seated / {v.capacity.standing} standing)
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
              <div>
                <label className="block text-xs font-medium text-[#191817] mb-1">Event Date</label>
                <input
                  type="text"
                  value={civicEventDate}
                  onChange={(e) => {
                    setCivicEventDate(e.target.value);
                    setHasStructuredChanges(true);
                  }}
                  className="w-full text-xs p-2 rounded-lg border border-[#E8E5DC] bg-white text-[#191817]"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-[#191817] mb-1">Attendance Mode *</label>
                <select
                  value={attendanceMode}
                  onChange={(e) => {
                    setAttendanceMode(e.target.value as "" | "seated" | "standing" | "mixed");
                    setHasStructuredChanges(true);
                  }}
                  className="w-full text-xs p-2 rounded-lg border border-[#E8E5DC] bg-white text-[#191817]"
                >
                  <option value="">Select seated / standing / mixed...</option>
                  <option value="seated">Seated ({selectedCivicVenue?.capacity?.seated ?? "?"} cap)</option>
                  <option value="standing">Standing ({selectedCivicVenue?.capacity?.standing ?? "?"} cap)</option>
                  <option value="mixed">Mixed (explicit rule)</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-[#191817] mb-1">Expected Attendance</label>
                <input
                  type="number"
                  min={1}
                  value={civicGuestCount}
                  onChange={(e) => {
                    setCivicGuestCount(Math.max(1, parseInt(e.target.value, 10) || 1));
                    setHasStructuredChanges(true);
                  }}
                  className="w-full text-xs p-2 rounded-lg border border-[#E8E5DC] bg-white text-[#191817]"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-[#191817] mb-1">
                  Municipal Authority (Single Recipient) *
                </label>
                <input
                  type="text"
                  placeholder="e.g. Municipal Corporation Cultural Cell"
                  value={recipientAuthority}
                  onChange={(e) => {
                    setRecipientAuthority(e.target.value);
                    setHasStructuredChanges(true);
                  }}
                  className="w-full text-xs p-2 rounded-lg border border-[#E8E5DC] bg-white text-[#191817]"
                />
              </div>
            </div>

            {attendanceMode === "mixed" && (
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 p-3 rounded-lg bg-[#FAFAF7] border border-[#E8E5DC]">
                <div>
                  <label className="block text-xs font-medium text-[#191817] mb-1">Seated Count</label>
                  <input
                    type="number"
                    min={0}
                    value={seatedAttendanceInput}
                    onChange={(e) => {
                      setSeatedAttendanceInput(Math.max(0, parseInt(e.target.value, 10) || 0));
                      setHasStructuredChanges(true);
                    }}
                    className="w-full text-xs p-2 rounded-lg border border-[#E8E5DC] bg-white text-[#191817]"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-[#191817] mb-1">Standing Count</label>
                  <input
                    type="number"
                    min={0}
                    value={standingAttendanceInput}
                    onChange={(e) => {
                      setStandingAttendanceInput(Math.max(0, parseInt(e.target.value, 10) || 0));
                      setHasStructuredChanges(true);
                    }}
                    className="w-full text-xs p-2 rounded-lg border border-[#E8E5DC] bg-white text-[#191817]"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-[#191817] mb-1">Mixed Capacity Limit</label>
                  <input
                    type="number"
                    min={1}
                    value={mixedCapacityLimitInput}
                    onChange={(e) => {
                      setMixedCapacityLimitInput(Math.max(1, parseInt(e.target.value, 10) || 1));
                      setHasStructuredChanges(true);
                    }}
                    className="w-full text-xs p-2 rounded-lg border border-[#E8E5DC] bg-white text-[#191817]"
                  />
                </div>
              </div>
            )}

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-medium text-[#191817] mb-1">
                  Department (Where Known)
                </label>
                <input
                  type="text"
                  placeholder="e.g. Department of Public Events & Parks"
                  value={recipientDepartment}
                  onChange={(e) => {
                    setRecipientDepartment(e.target.value);
                    setHasStructuredChanges(true);
                  }}
                  className="w-full text-xs p-2 rounded-lg border border-[#E8E5DC] bg-white text-[#191817]"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-[#191817] mb-1">
                  Verified Recipient Address *
                </label>
                <input
                  type="text"
                  placeholder="Enter verified municipal office address"
                  value={recipientAddress}
                  onChange={(e) => {
                    setRecipientAddress(e.target.value);
                    setHasStructuredChanges(true);
                  }}
                  className="w-full text-xs p-2 rounded-lg border border-[#E8E5DC] bg-white text-[#191817]"
                />
              </div>
            </div>

            {/* Authoritative Allocation Breakdown (Cases 1, 2, 3) */}
            {selectedLetterEvent && (() => {
              const docMatchesEvent = activeDoc?.structuredData?.event_and_venue?.event_id === selectedLetterEvent.id;
              const fa = docMatchesEvent ? activeDoc?.structuredData?.financial_transparency : null;
              const evModel = fa?.event_model || selectedLetterEvent.event_model || "model_1_commercial";
              const cPct = fa?.cause_percentage ?? selectedLetterEvent.causePercentage;
              const pPct = fa?.performer_percentage ?? selectedLetterEvent.performerPercentage;
              const vPct = fa?.venue_percentage ?? selectedLetterEvent.venuePercentage;
              const isIncompleteModel1 =
                evModel === "model_1_commercial" &&
                (fa ? fa.allocation_complete === false : (selectedLetterEvent.allocation_complete === false || cPct == null || pPct == null || vPct == null));

              if (!isIncompleteModel1) {
                // Case 3: Valid allocation — read-only, no warning or correction action
                return (
                  <div className="p-3 rounded-xl bg-[#FAFAF7] border border-[#E8E5DC] text-xs space-y-1">
                    <div className="font-mono uppercase text-[10px] text-[#8E897F]">
                      Authoritative Allocation Record (Read-Only)
                    </div>
                    <div className="flex flex-wrap gap-3 text-[#191817] font-medium">
                      <span>Cause: <strong>{cPct ?? 100}%</strong></span>
                      <span>Performer: <strong>{pPct ?? 0}%</strong></span>
                      <span>Venue: <strong>{vPct ?? 0}%</strong></span>
                      <span className="text-[#6B665E]">Platform Fee: 0% · Statutory Reserve: 0%</span>
                    </div>
                  </div>
                );
              }

              const isUnpublished = selectedLetterEvent.status === "unpublished" || selectedLetterEvent.status === "draft";
              const hasBookings =
                bookings.some((b) => b.eventId === selectedLetterEvent.id) ||
                (selectedLetterEvent.seats.total - selectedLetterEvent.seats.available) > 0;
              const hasFinancials =
                ledger.some((l) => l.eventId === selectedLetterEvent.id) ||
                Boolean(fa?.settlement_totals && fa.settlement_totals.settlement_count > 0);
              const isEligibleForCorrection = isUnpublished && !hasBookings && !hasFinancials;

              if (isEligibleForCorrection) {
                // Case 1: Unpublished legacy event with zero financial activity
                return (
                  <div className="p-3.5 rounded-xl bg-[#FFFBEB] border border-[#FDE68A] text-[#92400E] text-xs space-y-2">
                    <div className="font-semibold flex items-center gap-1.5">
                      <AlertCircleIcon size={15} />
                      <span>Incomplete Legacy Allocation (Eligible for Standard Rule)</span>
                    </div>
                    <div className="flex flex-wrap gap-3 font-medium">
                      <span>Cause: <strong>{cPct ?? "Not configured"}%</strong></span>
                      <span>Performer: <strong>{pPct ?? "Not configured"}</strong></span>
                      <span>Venue: <strong>{vPct ?? "Not configured"}</strong></span>
                    </div>
                    <p>
                      This unpublished event has no bookings, contributions, or settlements. Applying the standard rule replaces this incomplete allocation with the current platform standard (<strong>70% Cause / 15% Performer / 15% Venue Provider</strong>).
                    </p>
                    {!confirmAllocReset ? (
                      <button
                        type="button"
                        onClick={() => setConfirmAllocReset(true)}
                        className="px-3 py-1.5 rounded-lg bg-[#191817] hover:bg-[#C85A32] text-white font-semibold"
                      >
                        Apply Standard 70/15/15 Allocation
                      </button>
                    ) : (
                      <div className="flex items-center gap-2 flex-wrap pt-1">
                        <span className="font-semibold">Confirm replacing incomplete allocation with 70/15/15?</span>
                        <button
                          type="button"
                          disabled={isApplyingStandardAlloc}
                          onClick={handleApplyStandardAllocation}
                          className="px-3 py-1.5 rounded-lg bg-[#2D6638] hover:bg-[#23512c] text-white font-semibold disabled:opacity-50"
                        >
                          {isApplyingStandardAlloc ? "Applying..." : "Confirm Apply 70/15/15"}
                        </button>
                        <button
                          type="button"
                          disabled={isApplyingStandardAlloc}
                          onClick={() => setConfirmAllocReset(false)}
                          className="px-3 py-1.5 rounded-lg border border-[#E8E5DC] bg-white text-[#191817]"
                        >
                          Cancel
                        </button>
                      </div>
                    )}
                  </div>
                );
              }

              // Case 2: Financially active or published legacy event — protected, no correction button
              return (
                <div className="p-3.5 rounded-xl bg-[#FDF0ED] border border-[#F8D2C9] text-[#C53030] text-xs space-y-1.5">
                  <div className="font-semibold flex items-center gap-1.5">
                    <AlertCircleIcon size={15} />
                    <span>Protected Legacy Allocation — Administrative Resolution Required</span>
                  </div>
                  <div className="flex flex-wrap gap-3 font-medium">
                    <span>Cause: <strong>{cPct ?? "Not configured"}%</strong></span>
                    <span>Performer: <strong>{pPct ?? "Not configured"}</strong></span>
                    <span>Venue: <strong>{vPct ?? "Not configured"}</strong></span>
                  </div>
                  <p>
                    The existing allocation is protected because this event is published or has financial activity / historical records. STAGE will never silently substitute 70/15/15. Please resolve this allocation through an authorised administrative process.
                  </p>
                </div>
              );
            })()}

            {/* Validation Alerts */}
            {(activeContradictions.length > 0 || activeMissing.length > 0) && (
              <div className="p-3.5 rounded-xl bg-[#FDF0ED] border border-[#F8D2C9] text-[#C53030] text-xs space-y-1.5">
                <div className="flex items-center gap-1.5 font-semibold">
                  <AlertCircleIcon size={15} />
                  <span>Not Submission-Ready — Action Required</span>
                </div>
                {activeContradictions.map((c, idx) => (
                  <div key={`c-${idx}`}>• {c}</div>
                ))}
                {activeMissing.map((m, idx) => (
                  <div key={`m-${idx}`}>• Missing input: {m}</div>
                ))}
              </div>
            )}

            {letterError && (
              <div className="p-3 rounded-xl bg-[#FFFBEB] border border-[#FDE68A] text-[#92400E] text-xs">
                {letterError}
              </div>
            )}

            {letterNotice && (
              <div className="p-3 rounded-xl bg-[#EDF5ED] border border-[#CFE4CF] text-[#2D6638] text-xs">
                {letterNotice}
              </div>
            )}

            {/* Editable Draft / Preview Toggle */}
            <div className="space-y-2 pt-1">
              <div className="flex items-center justify-between flex-wrap gap-2">
                <label className="block text-[11px] font-mono uppercase text-[#8E897F]">
                  Organiser Intimation Draft (Review -&gt; Submission Only; Approval Requires Municipal Authority)
                </label>
                <div className="flex items-center flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => setIsPreviewMode(!isPreviewMode)}
                    className="text-xs font-medium text-[#C85A32] hover:underline"
                  >
                    {isPreviewMode ? "Switch to Edit Mode" : "Switch to Preview"}
                  </button>
                  {activeDoc && !["Submitted", "Acknowledged", "Approved"].includes(activeDoc.status) && (
                    <>
                      <button
                        type="button"
                        onClick={() => handleSaveEditedDraft(true)}
                        disabled={isSavingLetter}
                        className="px-2.5 py-1 rounded-lg border border-[#C85A32]/40 bg-[#FBF0EB] hover:bg-[#F5E0D6] text-xs font-medium text-[#C85A32] disabled:opacity-50"
                      >
                        Regenerate Text from Updated Records
                      </button>
                      <button
                        type="button"
                        onClick={() => handleSaveEditedDraft(false)}
                        disabled={isSavingLetter}
                        className="px-2.5 py-1 rounded-lg border border-[#E8E5DC] bg-white hover:bg-[#F4F2EC] text-xs font-medium text-[#191817] disabled:opacity-50"
                      >
                        Save Edit (v{activeDoc.version + 1})
                      </button>
                    </>
                  )}
                  {activeDoc?.status === "Draft" && (
                    <button
                      type="button"
                      onClick={() => handleTransitionStatus("Reviewed by organiser")}
                      disabled={isSavingLetter}
                      className="px-2.5 py-1 rounded-lg bg-[#2D6638] text-white hover:bg-[#23522C] text-xs font-medium disabled:opacity-50"
                    >
                      Mark Reviewed
                    </button>
                  )}
                  {activeDoc?.status === "Reviewed by organiser" && (
                    <button
                      type="button"
                      onClick={() => handleTransitionStatus("Submitted")}
                      disabled={isSavingLetter || !activeSubmissionReady}
                      className="px-2.5 py-1 rounded-lg bg-[#191817] text-white hover:bg-[#C85A32] text-xs font-medium disabled:opacity-40"
                    >
                      Mark Submitted
                    </button>
                  )}
                </div>
              </div>

              {/* Distinct Status Pipeline & Receipt Acknowledgement */}
              {activeDoc && (
                <div className="p-3 rounded-xl border border-[#E8E5DC] bg-[#FAFAF7] space-y-2.5">
                  <div className="flex flex-wrap items-center gap-1.5 text-[10px] font-mono">
                    {(["Draft", "Reviewed by organiser", "Submitted", "Acknowledged", "Approved", "Rejected"] as MunicipalDocumentStatus[]).map((st) => (
                      <span
                        key={st}
                        className={`px-2 py-0.5 rounded-full border ${
                          activeDoc.status === st
                            ? st === "Rejected"
                              ? "bg-[#FDF0ED] border-[#F8D2C9] text-[#C53030] font-bold"
                              : st === "Approved"
                              ? "bg-[#EDF5ED] border-[#CFE4CF] text-[#2D6638] font-bold"
                              : "bg-[#191817] border-[#191817] text-white font-bold"
                            : "bg-white border-[#E8E5DC] text-[#8E897F]"
                        }`}
                      >
                        {st === "Acknowledged" ? "Acknowledged (Receipt Only)" : st}
                      </span>
                    ))}
                  </div>
                  <p className="text-[11px] text-[#6B665E]">
                    <strong>Safeguard:</strong> Organisers can review, submit, and record municipal filing receipts (<em>Acknowledged</em>). Approval/Rejection is restricted strictly to an authorised municipal authority with external evidence.
                  </p>
                  {activeDoc.status === "Submitted" && (
                    <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2 pt-1">
                      <input
                        type="text"
                        value={acknowledgementNote}
                        onChange={(e) => setAcknowledgementNote(e.target.value)}
                        placeholder="Receipt reference (e.g. Ward office receipt #441)"
                        className="flex-1 text-xs px-2.5 py-1.5 rounded-lg border border-[#E8E5DC] bg-white text-[#191817]"
                      />
                      <button
                        type="button"
                        onClick={() =>
                          handleTransitionStatus(
                            "Acknowledged",
                            acknowledgementNote.trim() || "Filing receipt acknowledged"
                          )
                        }
                        disabled={isSavingLetter}
                        className="px-3 py-1.5 rounded-lg bg-[#A66E2E] text-white hover:bg-[#8A5A22] text-xs font-medium shrink-0 disabled:opacity-50"
                      >
                        Record Acknowledgement Receipt
                      </button>
                    </div>
                  )}
                </div>
              )}

              {isPreviewMode ? (
                <pre className="w-full text-xs font-mono p-4 rounded-xl border border-[#E8E5DC] bg-[#FAFAF7] text-[#191817] whitespace-pre-wrap leading-relaxed">
                  {displayedLetterText}
                </pre>
              ) : (
                <textarea
                  value={displayedLetterText}
                  onChange={(e) => {
                    setEditedLetterText(e.target.value);
                    setHasManualTextEdit(true);
                  }}
                  rows={14}
                  className="w-full text-xs font-mono p-3 rounded-xl border border-[#E8E5DC] bg-[#FAFAF7] text-[#191817] focus:outline-none focus:border-[#C85A32] leading-relaxed"
                />
              )}
            </div>

            {/* Saved Municipal Drafts List (Persistence & Reload) */}
            <div className="pt-3 border-t border-[#F4F2EC] space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-mono uppercase text-[#8E897F]">
                  Saved Municipal Intimation Drafts ({savedDocs.length})
                </span>
                <button
                  type="button"
                  onClick={loadSavedDocs}
                  disabled={isLoadingSavedDocs}
                  className="text-xs font-medium text-[#C85A32] hover:underline disabled:opacity-50"
                >
                  {isLoadingSavedDocs ? "Refreshing..." : "Refresh Drafts"}
                </button>
              </div>
              {savedDocsError && (
                <div className="text-xs text-[#C53030] bg-[#FDF0ED] p-2.5 rounded-lg border border-[#F8D2C9]">
                  {savedDocsError}
                </div>
              )}
              {!isLoadingSavedDocs && !savedDocsError && savedDocs.length === 0 && (
                <p className="text-xs text-[#8E897F]">
                  No saved municipal drafts yet. Generate a structured draft above to persist it.
                </p>
              )}
              {savedDocs.length > 0 && (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                  {savedDocs.map((d) => (
                    <div
                      key={d.id}
                      className={`p-3 rounded-xl border text-xs flex items-center justify-between gap-2 ${
                        activeDoc?.id === d.id
                          ? "border-[#C85A32] bg-[#FBF0EB]/50"
                          : "border-[#E8E5DC] bg-[#FAFAF7]"
                      }`}
                    >
                      <div className="min-w-0">
                        <div className="font-semibold text-[#191817] truncate">
                          {d.structuredData?.event_and_venue?.event_title || d.title}
                        </div>
                        <div className="text-[11px] text-[#6B665E] truncate">
                          {d.structuredData?.organiser_and_campaign?.campaign_title || "No campaign"} · v{d.version} · {d.status}
                        </div>
                      </div>
                      <button
                        type="button"
                        onClick={() => handleOpenSavedDoc(d)}
                        className="px-2.5 py-1 rounded-lg bg-white border border-[#E8E5DC] hover:border-[#C85A32] text-[#191817] font-medium shrink-0"
                      >
                        Open
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Tab 3: Campaign Drafter */}
      {activeTab === "drafter" && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-medium text-[#191817] mb-1">Focus Area</label>
              <select
                value={draftFocus}
                onChange={(e) => setDraftFocus(e.target.value)}
                className="w-full text-xs p-2.5 rounded-xl border border-[#E8E5DC] bg-white text-[#191817]"
              >
                <option value="Youth Arts Education">Youth Arts Education</option>
                <option value="Heritage Folk Preservation">Heritage Folk Preservation</option>
                <option value="Artisan Health & Wellbeing">Artisan Health & Wellbeing</option>
                <option value="Eco-Acoustic Stage Infrastructure">Eco-Acoustic Stage Infrastructure</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-[#191817] mb-1">Target Goal</label>
              <input
                type="text"
                value={draftGoal}
                onChange={(e) => setDraftGoal(e.target.value)}
                className="w-full text-xs p-2.5 rounded-xl border border-[#E8E5DC] bg-white text-[#191817]"
              />
            </div>
            <div className="flex items-end">
              <button
                type="button"
                onClick={handleGenerateDraft}
                className="w-full py-2.5 px-4 rounded-xl bg-[#191817] text-white hover:bg-[#C85A32] text-xs font-semibold flex items-center justify-center gap-2 transition-colors shadow-2xs"
              >
                <SparklesIcon size={14} />
                <span>Generate Campaign Copy</span>
              </button>
            </div>
          </div>

          <div className="p-4 rounded-xl border border-[#E8E5DC] bg-[#FAFAF7] space-y-3">
            <div>
              <span className="text-[10px] font-mono uppercase text-[#8E897F]">AI Drafted Campaign Title</span>
              <h4 className="font-editorial text-lg font-medium text-[#191817]">
                {generatedDraft.title}
              </h4>
            </div>
            <div>
              <span className="text-[10px] font-mono uppercase text-[#8E897F]">Tagline</span>
              <p className="text-xs text-[#5A554D] italic">{generatedDraft.tagline}</p>
            </div>
            <div>
              <span className="text-[10px] font-mono uppercase text-[#8E897F]">Full Description & Allocation Clause</span>
              <p className="text-xs text-[#5A554D] leading-relaxed pt-0.5">{generatedDraft.description}</p>
            </div>

            <div className="pt-2 border-t border-[#E8E5DC] flex justify-end">
              <button
                type="button"
                onClick={() => {
                  onPreFillCampaignModal?.(
                    generatedDraft.title,
                    draftFocus,
                    parseInt(draftGoal.replace(/[^\d]/g, ""), 10) || 400000,
                    generatedDraft.description
                  );
                }}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#191817] text-white hover:bg-[#C85A32] text-xs font-semibold transition-colors shadow-2xs"
              >
                <CheckIcon size={14} />
                <span>Use Copy in New Campaign</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
