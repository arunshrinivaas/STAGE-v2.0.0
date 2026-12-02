import { test, expect, Page } from "@playwright/test";

const QA_UI = "http://localhost:3001";
const QA_API = "http://localhost:8001";

async function uiLogin(page: Page, email: string) {
  await page.goto(`${QA_UI}/login`, { waitUntil: "networkidle" });
  await page.evaluate(() => localStorage.clear());
  await page.goto(`${QA_UI}/login`, { waitUntil: "networkidle" });
  await page.getByPlaceholder("name@example.com").fill(email);
  await page.getByPlaceholder("••••••••••••").fill("stage2026");
  await page.getByRole("button", { name: /Sign In to Workspace/i }).click();
  await page.waitForURL(`${QA_UI}/`, { timeout: 15000 });
}

test("STAGE Phase 5.4 Open Talent, Settlement Consistency & Admin Municipal Approval", async ({
  page,
  request,
}) => {
  test.setTimeout(120000);
  const stamp = Date.now().toString().slice(-6);

  // =========================================================================
  // 1. VENUE PROVIDER CREATES, EDITS, UNPUBLISHES & REPUBLISHES OPPORTUNITY (P0.2)
  // =========================================================================
  await uiLogin(page, "priya@heritagestages.live");
  const provToken = await page.evaluate(() => localStorage.getItem("stage_auth_token"));
  expect(provToken).toBeTruthy();

  await page.goto(`${QA_UI}/dashboard/provider`, { waitUntil: "networkidle" });
  await page.getByRole("button", { name: /Open Talent/i }).click();
  await page.getByRole("button", { name: /Create Opportunity/i }).click();

  const oppTitle = `QA Provider Open Stage ${stamp}`;
  await page.getByPlaceholder(/Friday Acoustic Open Mic/i).fill(oppTitle);
  await page.getByPlaceholder(/Describe stage setup/i).fill("Open acoustic showcase at Heritage Mill Loft.");
  await page.getByRole("button", { name: /Publish Opportunity/i }).click();

  await expect(page.getByRole("heading", { name: oppTitle })).toBeVisible({ timeout: 10000 });

  // Edit title -> verify update
  const updatedTitle = `${oppTitle} Edited`;
  const oppCard = page.locator("div.bg-white.rounded-2xl", { hasText: oppTitle }).first();
  await oppCard.getByRole("button", { name: "Edit" }).click();
  await page.getByPlaceholder(/Friday Acoustic Open Mic/i).fill(updatedTitle);
  await page.getByRole("button", { name: /Save Changes/i }).click();
  await expect(page.getByRole("heading", { name: updatedTitle })).toBeVisible({ timeout: 10000 });

  // Unpublish then Republish -> verify status transitions
  const editedCard = page.locator("div.bg-white.rounded-2xl", { hasText: updatedTitle }).first();
  await editedCard.getByRole("button", { name: "Unpublish" }).click();
  await expect(editedCard.getByText("unpublished")).toBeVisible({ timeout: 10000 });
  await editedCard.getByRole("button", { name: "Publish" }).click();
  await expect(editedCard.getByText("scheduled")).toBeVisible({ timeout: 10000 });
  console.log("P02_PROVIDER_OPPORTUNITY_LIFECYCLE_VERIFIED:", updatedTitle);

  // =========================================================================
  // 2. PERFORMER OPEN TALENT UI: BROWSE, VIEW DETAILS, APPLY, PREVENT DUP, MY APPS (P0.1)
  // =========================================================================
  await uiLogin(page, "aarav@stage.live");
  const perfToken = await page.evaluate(() => localStorage.getItem("stage_auth_token"));
  expect(perfToken).toBeTruthy();

  await page.goto(`${QA_UI}/dashboard/performer`, { waitUntil: "networkidle" });
  await page.getByRole("button", { name: /Open Talent/i }).click();
  await expect(page.getByText(updatedTitle)).toBeVisible({ timeout: 10000 });

  const perfOppCard = page.locator("div.bg-white.rounded-2xl", { hasText: updatedTitle }).first();
  await perfOppCard.getByRole("button", { name: /View Details/i }).click();
  await expect(page.getByRole("button", { name: /Apply for This Showcase/i })).toBeVisible({ timeout: 10000 });
  await page.getByRole("button", { name: /Apply for This Showcase/i }).click();

  await page
    .getByPlaceholder(/Describe what you plan to perform/i)
    .fill("Classical sitar and acoustic fusion set (15 min).");
  await page.getByRole("button", { name: /Submit Application/i }).click();

  // Duplicate application prevented in UI (button shows Applied (submitted))
  await expect(perfOppCard.getByText(/Applied \(submitted\)/i)).toBeVisible({ timeout: 10000 });

  // Verify My Applications tab shows status
  await page.getByRole("button", { name: /My Applications/i }).click();
  await expect(page.getByRole("heading", { name: updatedTitle })).toBeVisible({ timeout: 10000 });
  console.log("P01_PERFORMER_OPEN_TALENT_UI_VERIFIED:", updatedTitle);

  // =========================================================================
  // 3. PROVIDER PROCESSES APPLICATION IN UI & CLOSES OPPORTUNITY (P0.2 & P0.3)
  // =========================================================================
  await uiLogin(page, "priya@heritagestages.live");
  await page.goto(`${QA_UI}/dashboard/provider`, { waitUntil: "networkidle" });
  await page.getByRole("button", { name: /Open Talent/i }).click();

  const appCard = page.locator("div.bg-white.rounded-2xl", { hasText: updatedTitle }).filter({ hasText: "Aarav Mehta" }).first();
  await expect(appCard).toBeVisible({ timeout: 10000 });
  await appCard.getByRole("button", { name: "Accept" }).click();
  await expect(appCard.getByText("accepted")).toBeVisible({ timeout: 10000 });

  // Close the opportunity
  const closeCard = page.locator("div.bg-white.rounded-2xl", { hasText: updatedTitle }).first();
  await closeCard.getByRole("button", { name: "Close" }).click();
  await expect(closeCard.getByText("cancelled")).toBeVisible({ timeout: 10000 });
  console.log("P02_P03_PROVIDER_DECISION_AND_CLOSE_VERIFIED");

  // =========================================================================
  // 4. SETTLEMENT LIST/DETAIL CONSISTENCY (P1.1)
  // =========================================================================
  await uiLogin(page, "organizer@deltamelody.org");
  const orgToken = await page.evaluate(() => localStorage.getItem("stage_auth_token"));
  const stlList = await (
    await request.get(`${QA_API}/api/settlements`, {
      headers: { Authorization: `Bearer ${orgToken}` },
    })
  ).json();
  expect(stlList.length).toBeGreaterThan(0);
  const sample = stlList.find((s: any) => Number(s.venue_share) > 0) || stlList[0];
  expect(sample).toHaveProperty("cause_share");
  expect(sample).toHaveProperty("performer_share");
  expect(sample).toHaveProperty("venue_share");

  const detail = await (
    await request.get(`${QA_API}/api/settlements/${sample.id}`, {
      headers: { Authorization: `Bearer ${orgToken}` },
    })
  ).json();
  expect(detail.settlement.cause_share).toBe(detail.reconciliation.cause_share);
  expect(detail.settlement.performer_share).toBe(detail.reconciliation.performer_share);
  expect(detail.settlement.venue_share).toBe(detail.reconciliation.venue_share);
  console.log("P11_SETTLEMENT_HYDRATION_VERIFIED:", sample.id, "venue_share:", detail.settlement.venue_share);

  // =========================================================================
  // 5. ADMIN MUNICIPAL APPROVAL WITH EXTERNAL EVIDENCE & ORGANISER 403 (P1.2)
  // =========================================================================
  // Find an Acknowledged municipal document owned by usr-delta (from Phase 5.3 or create one)
  const muniList = await (
    await request.get(`${QA_API}/api/civic/intimation-letters`, {
      headers: { Authorization: `Bearer ${orgToken}` },
    })
  ).json();
  const ackDoc = muniList.find((d: any) => d.status === "Acknowledged");
  expect(ackDoc).toBeTruthy();

  // Organiser self-approval must remain 403
  const orgSelfApprove = await request.post(`${QA_API}/api/civic/intimation-letters/${ackDoc.id}/status`, {
    headers: { Authorization: `Bearer ${orgToken}` },
    data: {
      status: "Approved",
      approvalReference: "ORG-FORGED-001",
      approvalAuthority: "Organiser",
    },
  });
  expect(orgSelfApprove.status()).toBe(403);

  // QA Admin logs in via standard /login UI
  await uiLogin(page, "qa-admin@stage.local");
  const adminToken = await page.evaluate(() => localStorage.getItem("stage_auth_token"));
  expect(adminToken).toBeTruthy();

  // Admin approval WITHOUT external evidence must fail (400)
  const adminNoEv = await request.post(`${QA_API}/api/civic/intimation-letters/${ackDoc.id}/status`, {
    headers: { Authorization: `Bearer ${adminToken}` },
    data: { status: "Approved" },
  });
  expect(adminNoEv.status()).toBe(400);

  // Admin approval WITH external evidence succeeds (200)
  const adminOk = await request.post(`${QA_API}/api/civic/intimation-letters/${ackDoc.id}/status`, {
    headers: { Authorization: `Bearer ${adminToken}` },
    data: {
      status: "Approved",
      approvalReference: `KMC-PERMIT-QA-${stamp}`,
      approvalAuthority: "Kolkata Municipal Corporation Cultural Cell",
      note: "Verified official KMC NOC receipt and stamp.",
    },
  });
  expect(adminOk.status()).toBe(200);
  const approvedDoc = await adminOk.json();
  expect(approvedDoc.status).toBe("Approved");
  console.log("P12_ADMIN_APPROVAL_VERIFIED:", approvedDoc.id, approvedDoc.status, "org_self_403:", orgSelfApprove.status(), "no_evidence_400:", adminNoEv.status());
});
