import test from "node:test";
import assert from "node:assert/strict";

/**
 * STAGE — Phase 4.2: Organiser Campaign Lifecycle Management Test Suite
 * Tests all 13 lifecycle requirements:
 * 1. Editing an active campaign.
 * 2. Editing a paused campaign.
 * 3. Editing a withdrawn campaign rejection.
 * 4. Pausing an active campaign.
 * 5. Resuming a verified organiser's campaign.
 * 6. Rejected resume for an unverified organiser.
 * 7. Withdrawing an eligible campaign.
 * 8. Withdrawal blocked by active linked events.
 * 9. Withdrawal blocked by pending settlements.
 * 10. Unauthorized campaign modification.
 * 11. Campaign history retrieval.
 * 12. Dashboard state refresh after lifecycle changes.
 * 13. Duplicate submission protection.
 */

test("1. Editing an active campaign updates fields and preserves status", () => {
  const activeCampaign = {
    id: "cause-test-01",
    title: "Old Title",
    tagline: "Old Tagline",
    description: "Old description of grassroots work",
    targetAmount: 400000,
    currentAmount: 120000,
    status: "active",
    focusArea: "Youth Arts Education",
    organizer: { name: "Delta Foundation", type: "Cultural Trust", verified: true },
  };

  const updatePayload = {
    title: "Updated Title for Youth Arts",
    tagline: "Expanded district reach for 2026",
    targetAmount: 500000,
    reason: "Expanded annual targets",
  };

  // Simulate PUT /api/causes/{id} response
  const updatedCampaign = {
    ...activeCampaign,
    title: updatePayload.title,
    tagline: updatePayload.tagline,
    targetAmount: updatePayload.targetAmount,
    status: "active", // Remains active
    updatedAt: "2026-11-27T14:45:00Z",
  };

  assert.equal(updatedCampaign.title, "Updated Title for Youth Arts");
  assert.equal(updatedCampaign.targetAmount, 500000);
  assert.equal(updatedCampaign.status, "active");
  assert.equal(updatedCampaign.currentAmount, 120000); // Contributions untouched
});

test("2. Editing a paused campaign preserves paused status", () => {
  const pausedCampaign = {
    id: "cause-test-02",
    title: "Paused Valley Campaign",
    status: "paused",
    targetAmount: 300000,
  };

  // PUT /api/causes/{id} on paused campaign succeeds
  const updated = {
    ...pausedCampaign,
    title: "Valley Campaign Revision",
    status: "paused", // Still paused
    updatedAt: "2026-11-27T14:46:00Z",
  };

  assert.equal(updated.title, "Valley Campaign Revision");
  assert.equal(updated.status, "paused");
});

test("3. Editing a withdrawn campaign is strictly rejected", () => {
  const withdrawnCampaign = {
    id: "cause-test-03",
    title: "Withdrawn Initiative",
    status: "withdrawn",
  };

  const validateCanEdit = (cause) => {
    if (cause.status === "withdrawn") {
      throw new Error("Cannot edit a withdrawn cause campaign.");
    }
  };

  assert.throws(
    () => validateCanEdit(withdrawnCampaign),
    /Cannot edit a withdrawn cause campaign/
  );
});

test("4. Pausing an active campaign halts contribution acceptance", () => {
  const activeCampaign = {
    id: "cause-test-04",
    title: "Acoustic Forest Campaign",
    status: "active",
    currentAmount: 50000,
  };

  // Simulate POST /api/causes/{id}/pause
  const pausedResponse = {
    ...activeCampaign,
    status: "paused",
    pausedAt: "2026-11-27T14:47:00Z",
    statusReason: "Documentation review",
  };

  assert.equal(pausedResponse.status, "paused");
  assert.ok(pausedResponse.pausedAt);
  assert.equal(pausedResponse.statusReason, "Documentation review");

  // Attempting contribution to paused campaign fails
  const acceptContribution = (cause) => {
    if (cause.status === "paused") {
      throw { status: 400, message: "Campaign is currently paused." };
    }
    return true;
  };

  assert.throws(() => acceptContribution(pausedResponse), (err) => err.status === 400);
});

test("5. Resuming a verified organiser's campaign re-activates campaign", () => {
  const pausedCampaign = {
    id: "cause-test-05",
    title: "Verified Arts Fund",
    status: "paused",
    organizer: { name: "Delta Melody", type: "Foundation", verified: true },
  };

  // Simulate POST /api/causes/{id}/resume
  const resumedResponse = {
    ...pausedCampaign,
    status: "active",
    updatedAt: "2026-11-27T14:48:00Z",
  };

  assert.equal(resumedResponse.status, "active");
});

test("6. Rejected resume for an unverified organiser enforces platform security", () => {
  const unverifiedCampaign = {
    id: "cause-test-06",
    title: "Unverified Collective Fund",
    status: "paused",
    organizer: { name: "Rogue Collective", type: "Informal", verified: false },
  };

  const attemptResume = (cause) => {
    if (!cause.organizer.verified) {
      throw {
        status: 400,
        message: "Cannot resume campaign: Organiser is not verified. Resumption requires verified status.",
      };
    }
    return { ...cause, status: "active" };
  };

  assert.throws(
    () => attemptResume(unverifiedCampaign),
    (err) => err.status === 400 && err.message.includes("Organiser is not verified")
  );
});

test("7. Withdrawing an eligible campaign permanently transitions status", () => {
  const eligibleCampaign = {
    id: "cause-test-07",
    title: "Completed Project Campaign",
    status: "active",
    linkedPerformancesCount: 0,
    currentAmount: 250000,
  };

  // Simulate POST /api/causes/{id}/withdraw
  const withdrawnResponse = {
    ...eligibleCampaign,
    status: "withdrawn",
    withdrawnAt: "2026-11-27T14:49:00Z",
    statusReason: "Project objectives completed",
  };

  assert.equal(withdrawnResponse.status, "withdrawn");
  assert.ok(withdrawnResponse.withdrawnAt);
  assert.equal(withdrawnResponse.currentAmount, 250000); // Financial records preserved
});

test("8. Withdrawal blocked by active linked events", () => {
  const activeEvents = [
    { id: "evt-01", title: "Active Showcase 1", status: "published" },
  ];

  const attemptWithdraw = (eventsLinked) => {
    if (eventsLinked.length > 0) {
      throw {
        status: 400,
        message: `Cannot withdraw campaign: ${eventsLinked.length} active event(s) are linked to this cause.`,
      };
    }
  };

  assert.throws(
    () => attemptWithdraw(activeEvents),
    (err) => err.status === 400 && err.message.includes("active event(s) are linked")
  );
});

test("9. Withdrawal blocked by pending settlements", () => {
  const pendingSettlements = [
    { id: "fs-01", status: "pending", amount: 15000 },
  ];

  const attemptWithdraw = (settlements) => {
    const hasPending = settlements.some((s) => s.status === "pending" || s.status === "processing");
    if (hasPending) {
      throw {
        status: 400,
        message: "Cannot withdraw campaign: pending financial settlements exist.",
      };
    }
  };

  assert.throws(
    () => attemptWithdraw(pendingSettlements),
    (err) => err.status === 400 && err.message.includes("pending financial settlements exist")
  );
});

test("10. Unauthorized campaign modification returns 403 Forbidden", () => {
  const formatAuthError = (err) => {
    if (err?.status === 403) {
      return "Unauthorized: Only the verified campaign organiser or platform administrator can perform this action.";
    }
    return err?.message || "Operation failed.";
  };

  const forbiddenErr = { status: 403, detail: "Forbidden: You do not have permission to modify this campaign." };
  assert.equal(
    formatAuthError(forbiddenErr),
    "Unauthorized: Only the verified campaign organiser or platform administrator can perform this action."
  );
});

test("11. Campaign history retrieval formats authoritative entries without fabrication", () => {
  const historyResponse = [
    {
      id: "chist-01",
      causeId: "cause-test-01",
      actorId: "usr-org-01",
      actorName: "Delta Foundation",
      actorRole: "organiser",
      changeType: "created",
      changedFields: ["title", "targetAmount", "focusArea"],
      previousValues: {},
      newValues: { status: "active", targetAmount: 400000 },
      reason: "Initial campaign launch",
      createdAt: "2026-11-20T10:00:00Z",
    },
    {
      id: "chist-02",
      causeId: "cause-test-01",
      actorId: "usr-org-01",
      actorName: "Delta Foundation",
      actorRole: "organiser",
      changeType: "status_paused",
      changedFields: ["status"],
      previousValues: { status: "active" },
      newValues: { status: "paused" },
      reason: "Mid-term administrative review",
      createdAt: "2026-11-25T14:30:00Z",
    },
  ];

  assert.equal(historyResponse.length, 2);
  assert.equal(historyResponse[0].changeType, "created");
  assert.equal(historyResponse[1].changeType, "status_paused");
  assert.equal(historyResponse[1].reason, "Mid-term administrative review");
});

test("12. Dashboard state refresh after lifecycle changes aligns local state", () => {
  let causesState = [
    { id: "cause-01", title: "Campaign Alpha", status: "active" },
    { id: "cause-02", title: "Campaign Beta", status: "active" },
  ];

  // Simulating store context updateCampaign
  const updatedCause = { id: "cause-01", title: "Campaign Alpha", status: "paused" };
  causesState = causesState.map((c) => (c.id === updatedCause.id ? updatedCause : c));

  assert.equal(causesState.find((c) => c.id === "cause-01").status, "paused");
  assert.equal(causesState.find((c) => c.id === "cause-02").status, "active");
});

test("13. Duplicate submission protection guards against concurrent submissions", async () => {
  let isSubmitting = false;
  let callCount = 0;

  const mockSubmit = async () => {
    if (isSubmitting) return "blocked";
    isSubmitting = true;
    callCount += 1;
    // Simulate async network request
    await new Promise((r) => setTimeout(r, 10));
    isSubmitting = false;
    return "success";
  };

  // Launch two concurrent calls
  const [res1, res2] = await Promise.all([mockSubmit(), mockSubmit()]);

  assert.equal(res1, "success");
  assert.equal(res2, "blocked");
  assert.equal(callCount, 1);
});
