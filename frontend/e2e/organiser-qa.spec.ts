import { test, expect } from "@playwright/test";

test("STAGE Phase 5.2 Isolated QA: Organiser ImpactFlow 70/15/15 & Municipal Draft Persistence", async ({
  page,
  request,
}) => {
  // Verify isolated QA backend health
  const h = await request.get("http://localhost:8001/health");
  expect(h.status()).toBe(200);

  // Sign in as Organiser via /login on isolated QA frontend (:3001)
  await page.goto("http://localhost:3001/login", { waitUntil: "networkidle" });
  await page.getByPlaceholder("name@example.com").fill("organizer@deltamelody.org");
  await page.getByPlaceholder("••••••••••••").fill("stage2026");
  await page.getByRole("button", { name: /Sign In to Workspace/i }).click();
  await page.waitForURL("http://localhost:3001/", { timeout: 15000 });

  // Navigate to Organiser dashboard
  await page.goto("http://localhost:3001/dashboard/organiser", { waitUntil: "networkidle" });
  await expect(page.getByText("ImpactFlow & Civic Co-Pilot")).toBeVisible();

  // 1. Verify 70/15/15 net distributable calculator (100,000 gross - 10,000 refunds = 90,000 net)
  await expect(page.getByText("₹63,000", { exact: true })).toBeVisible();
  await expect(page.getByText("₹13,500", { exact: true }).first()).toBeVisible();
  await page.getByRole("button", { name: /Preview Backend Allocation/i }).click();
  await expect(page.getByText("Simulated Allocation Preview Confirmed")).toBeVisible();

  // 2. Switch to Municipal Intimation (RAG) tab
  await page.getByRole("button", { name: /Municipal Intimation \(RAG\)/i }).click();
  await expect(page.getByText("Intimation Regarding Proposed Public-Benefit Cultural Event").first()).toBeVisible();

  // Generate v1 Draft on default evt-01 (incomplete 80% + missing recipient + missing attendanceMode)
  await page.getByRole("button", { name: /Generate Structured Draft/i }).click();
  await expect(page.getByText(/Not Submission-Ready — Action Required/i)).toBeVisible();
  await expect(page.getByRole("button", { name: /Regenerate Text from Updated Records/i })).toBeVisible({ timeout: 25000 });

  // Verify no Approve/Reject self-approval controls exist for organiser
  await expect(page.getByRole("button", { name: /^Approve$/i })).toHaveCount(0);
  await expect(page.getByRole("button", { name: /^Reject$/i })).toHaveCount(0);

  // 3. Reload page and verify Saved Municipal Intimation Drafts list persists & reloads
  await page.reload({ waitUntil: "networkidle" });
  await page.getByRole("button", { name: /Municipal Intimation \(RAG\)/i }).click();
  await expect(page.getByText(/Saved Municipal Intimation Drafts \([1-9]\d*\)/)).toBeVisible();
});
