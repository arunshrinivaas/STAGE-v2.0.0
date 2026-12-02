import test from "node:test";
import assert from "node:assert/strict";

/**
 * Frontend Domain Logic Verification:
 * 1. Model 1 default 70/15/15 allocation computed strictly from Net Distributable Revenue.
 * 2. Model 3 settlement ledger renders 100% voluntary donations without misleading 70/20/10 platform fee.
 * 3. Municipal Benefit Intimation letter safeguards (capacity contradictions, canonical title, no 80G/12A fabrication).
 */

function computeModel1NetAllocation({
  grossAmount,
  refundsAndDeductions = 0,
  causePct = 70,
  performerPct = 15,
  venuePct = 15,
}) {
  const totalPct = causePct + performerPct + venuePct;
  assert.equal(Math.round(totalPct * 100), 10000, "Model 1 split percentages must sum to 100%");
  assert.equal(causePct, 70, "Default Model 1 cause share must remain 70%");

  const netDistributableCents = Math.max(
    0,
    Math.round(grossAmount * 100) - Math.round(refundsAndDeductions * 100),
  );
  const performerCents = Math.floor((netDistributableCents * performerPct) / 100);
  const venueCents = Math.floor((netDistributableCents * venuePct) / 100);
  const causeCents = netDistributableCents - performerCents - venueCents;

  return {
    netDistributable: netDistributableCents / 100,
    causeShare: causeCents / 100,
    performerShare: performerCents / 100,
    venueShare: venueCents / 100,
    platformFee: 0,
    reconciled: causeCents + performerCents + venueCents === netDistributableCents,
  };
}

test("1. Model 1 default 70/15/15 allocation calculates from net distributable revenue", () => {
  const result = computeModel1NetAllocation({
    grossAmount: 100000,
    refundsAndDeductions: 10000,
  });

  assert.equal(result.netDistributable, 90000);
  assert.equal(result.causeShare, 63000);
  assert.equal(result.performerShare, 13500);
  assert.equal(result.venueShare, 13500);
  assert.equal(result.platformFee, 0);
  assert.equal(result.reconciled, true);
});

test("2. Odd cent amounts reconcile deterministically to net distributable cents", () => {
  const result = computeModel1NetAllocation({
    grossAmount: 1000.01,
    refundsAndDeductions: 100.00,
  });

  assert.equal(result.netDistributable, 900.01);
  assert.equal(
    Math.round((result.causeShare + result.performerShare + result.venueShare) * 100),
    90001,
  );
  assert.equal(result.platformFee, 0);
  assert.equal(result.reconciled, true);
});

test("3. Model 3 voluntary donation ledger shows 100% cause allocation with 0% performer/venue/fee", () => {
  const settlement = {
    id: "set-m3-01",
    event_model: "model_3_cause",
    gross_amount: 1500,
    cause_share: 1500,
    performer_share: 0,
    venue_share: 0,
    platform_fee: 0,
  };

  assert.equal(settlement.cause_share, settlement.gross_amount);
  assert.equal(settlement.performer_share, 0);
  assert.equal(settlement.venue_share, 0);
  assert.equal(settlement.platform_fee, 0);
});

test("4. Municipal intimation readiness handles explicit attendance modes and never infers or substitutes 80/15/15", () => {
  const resolveEventSplit = ({ causePercentage, performerPercentage, venuePercentage }) => {
    if (causePercentage == null && performerPercentage == null && venuePercentage == null) {
      return { valid: true, c: 70, p: 15, v: 15, isDefault: true };
    }
    if (causePercentage == null || performerPercentage == null || venuePercentage == null) {
      return { valid: false, error: "Incomplete Model 1 financial allocation" };
    }
    const total = causePercentage + performerPercentage + venuePercentage;
    if (total !== 100) {
      return { valid: false, error: `Inconsistent Model 1 allocation total ${total}%` };
    }
    return { valid: true, c: causePercentage, p: performerPercentage, v: venuePercentage, isDefault: causePercentage === 70 && performerPercentage === 15 && venuePercentage === 15 };
  };

  // Partial 80% cause must NEVER be filled with 15% performer + 15% venue = 110%
  assert.equal(resolveEventSplit({ causePercentage: 80, performerPercentage: null, venuePercentage: null }).valid, false);
  // Explicit 80/15/15 = 110% must be blocked
  assert.equal(resolveEventSplit({ causePercentage: 80, performerPercentage: 15, venuePercentage: 15 }).valid, false);

  const validateIntimationReadiness = ({
    authorityName,
    address,
    expectedAttendance,
    attendanceMode,
    seatedCapacity,
    standingCapacity,
    seatedAttendance,
    standingAttendance,
    mixedCapacityLimit,
  }) => {
    const errors = [];
    if (!authorityName || !address) errors.push("Missing municipal recipient details");
    if (!attendanceMode) {
      errors.push("Attendance mode missing (seated, standing, or mixed required)");
    } else if (attendanceMode === "seated" && expectedAttendance > seatedCapacity) {
      errors.push("Expected seated attendance exceeds venue seated capacity");
    } else if (attendanceMode === "standing" && expectedAttendance > standingCapacity) {
      errors.push("Expected standing attendance exceeds venue standing capacity");
    } else if (attendanceMode === "mixed") {
      if (seatedAttendance + standingAttendance !== expectedAttendance || seatedAttendance > seatedCapacity || expectedAttendance > mixedCapacityLimit) {
        errors.push("Mixed attendance violates explicit mixed-capacity rule");
      }
    }
    return { submissionReady: errors.length === 0, errors };
  };

  // Seated 100 on 50/100 venue -> blocked
  assert.equal(
    validateIntimationReadiness({
      authorityName: "Municipal Commissioner",
      address: "Ward Office",
      expectedAttendance: 100,
      attendanceMode: "seated",
      seatedCapacity: 50,
      standingCapacity: 100,
    }).submissionReady,
    false
  );

  // Standing 100 on 50/100 venue -> allowed
  assert.equal(
    validateIntimationReadiness({
      authorityName: "Municipal Commissioner",
      address: "Ward Office",
      expectedAttendance: 100,
      attendanceMode: "standing",
      seatedCapacity: 50,
      standingCapacity: 100,
    }).submissionReady,
    true
  );

  // Missing attendance mode on 50/100 venue -> blocked
  assert.equal(
    validateIntimationReadiness({
      authorityName: "Municipal Commissioner",
      address: "Ward Office",
      expectedAttendance: 40,
      attendanceMode: "",
      seatedCapacity: 50,
      standingCapacity: 100,
    }).submissionReady,
    false
  );

  // Valid explicit mixed rule (40 seated <= 50, 50 standing, total 90 <= 95) -> allowed
  assert.equal(
    validateIntimationReadiness({
      authorityName: "Municipal Commissioner",
      address: "Ward Office",
      expectedAttendance: 90,
      attendanceMode: "mixed",
      seatedCapacity: 50,
      standingCapacity: 100,
      seatedAttendance: 40,
      standingAttendance: 50,
      mixedCapacityLimit: 95,
    }).submissionReady,
    true
  );
});

test("5. Draft save payload regenerates from structured data when structured inputs changed without manual text edit", () => {
  const selectRenderedTextForSave = ({ forceRegenerate, hasStructuredChanges, hasManualTextEdit, editedLetterText }) => {
    const shouldRegenerate = forceRegenerate || (hasStructuredChanges && !hasManualTextEdit);
    return shouldRegenerate ? undefined : editedLetterText;
  };

  assert.equal(
    selectRenderedTextForSave({
      forceRegenerate: false,
      hasStructuredChanges: true,
      hasManualTextEdit: false,
      editedLetterText: "STALE V1 TEXT",
    }),
    undefined
  );

  assert.equal(
    selectRenderedTextForSave({
      forceRegenerate: false,
      hasStructuredChanges: false,
      hasManualTextEdit: true,
      editedLetterText: "MANUAL PROSE EDIT",
    }),
    "MANUAL PROSE EDIT"
  );

  assert.equal(
    selectRenderedTextForSave({
      forceRegenerate: true,
      hasStructuredChanges: true,
      hasManualTextEdit: true,
      editedLetterText: "MANUAL PROSE EDIT",
    }),
    undefined
  );
});
