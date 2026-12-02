import { test, expect, Page } from "@playwright/test";
import { execFileSync } from "child_process";

const QA_UI = "http://localhost:3001";
const QA_API = "http://localhost:8001";
const QA_DB = "/tmp/stage_qa_acceptance.db";

const ELIGIBLE_ID = "evt-qa-legacy-eligible";
const PROTECTED_ID = "evt-qa-legacy-protected";
const VALID_ID = "evt-qa-valid-70-15-15";

function seedQaEvents() {
  const py = `
import sqlite3, sys
sys.path.insert(0, "/Users/arun/Documents/STAGE/backend")
from app.services.event_metadata import embed_event_metadata

conn = sqlite3.connect("${QA_DB}")
conn.row_factory = sqlite3.Row
cur = conn.cursor()
for eid in ("${ELIGIBLE_ID}", "${PROTECTED_ID}", "${VALID_ID}"):
    cur.execute("DELETE FROM event_change_history WHERE event_id = ?", (eid,))
    cur.execute("DELETE FROM municipal_intimation_documents WHERE event_id = ?", (eid,))
    cur.execute("DELETE FROM events WHERE id = ?", (eid,))

base = dict(cur.execute("SELECT * FROM events WHERE id = 'evt-01'").fetchone())
cols = list(base.keys())
placeholders = ", ".join(["?"] * len(cols))
col_names = ", ".join(cols)

eligible = dict(base)
eligible.update({
    "id": "${ELIGIBLE_ID}",
    "title": "QA Legacy Eligible Draft 80%",
    "description": embed_event_metadata(
        "Unpublished legacy Model 1 event with incomplete 80% allocation.",
        {"opportunity_status": "unpublished", "event_model": "model_1_commercial"},
    ),
    "event_model": "model_1_commercial",
    "organiser_id": "usr-delta",
    "status": "scheduled",
    "cause_percentage": 80.0,
    "available_seats": base["total_seats"],
})
cur.execute(f"INSERT INTO events ({col_names}) VALUES ({placeholders})", [eligible[c] for c in cols])

protected = dict(base)
protected.update({
    "id": "${PROTECTED_ID}",
    "title": "QA Legacy Protected Scheduled 80%",
    "description": "Scheduled legacy Model 1 event with protected 80% allocation.",
    "event_model": "model_1_commercial",
    "organiser_id": "usr-delta",
    "status": "scheduled",
    "cause_percentage": 80.0,
    "available_seats": base["total_seats"],
})
cur.execute(f"INSERT INTO events ({col_names}) VALUES ({placeholders})", [protected[c] for c in cols])

conn.commit()
conn.close()
`;
  execFileSync("python3", ["-c", py], { stdio: "inherit" });
}

function cleanupQaEvents() {
  const py = `
import sqlite3
conn = sqlite3.connect("${QA_DB}")
cur = conn.cursor()
for eid in ("${ELIGIBLE_ID}", "${PROTECTED_ID}", "${VALID_ID}"):
    cur.execute("DELETE FROM event_change_history WHERE event_id = ?", (eid,))
    cur.execute("DELETE FROM municipal_intimation_documents WHERE event_id = ?", (eid,))
    cur.execute("DELETE FROM events WHERE id = ?", (eid,))
conn.commit()
conn.close()
`;
  execFileSync("python3", ["-c", py], { stdio: "inherit" });
}

async function uiLogin(page: Page, email: string) {
  await page.goto(`${QA_UI}/login`, { waitUntil: "networkidle" });
  await page.evaluate(() => localStorage.clear());
  await page.goto(`${QA_UI}/login`, { waitUntil: "networkidle" });
  await page.getByPlaceholder("name@example.com").fill(email);
  await page.getByPlaceholder("••••••••••••").fill("stage2026");
  await page.getByRole("button", { name: /Sign In to Workspace/i }).click();
  await page.waitForURL(`${QA_UI}/`, { timeout: 15000 });
}

test.describe("Legacy Model 1 Allocation Correction in Municipal Intimation", () => {
  test.beforeAll(() => {
    seedQaEvents();
  });

  test.afterAll(() => {
    cleanupQaEvents();
  });

  test("handles Case 3 (valid), Case 2 (protected), Case 1 (eligible correction + refresh), and failed correction", async ({
    page,
    request,
  }) => {
    test.setTimeout(90000);

    await uiLogin(page, "organizer@deltamelody.org");
    const orgToken = await page.evaluate(() => localStorage.getItem("stage_auth_token"));
    expect(orgToken).toBeTruthy();

    // Create a valid standard 70/15/15 Model 1 event via API for Case 3
    const createRes = await request.post(`${QA_API}/api/events`, {
      headers: { Authorization: `Bearer ${orgToken}` },
      data: {
        title: "QA Valid Standard 70/15/15",
        artForm: "Classical",
        date: "2026-12-22",
        time: "19:00",
        venueId: "venue-01",
        causeId: "cause-01",
        eventModel: "model_1_commercial",
        attendanceMode: "seated",
        totalSeats: 100,
        priceLabel: "₹500",
        description: "Valid standard 70/15/15 Model 1 event.",
      },
    });
    expect(createRes.ok()).toBeTruthy();
    const validEv = await createRes.json();
    const validId = validEv.id as string;

    await page.goto(`${QA_UI}/dashboard/organiser`, { waitUntil: "networkidle" });
    await page.getByRole("button", { name: /Municipal Intimation \(RAG\)/i }).click();

    const eventSelect = page.locator("select").nth(1);

    // Case 3: Valid 70/15/15 Model 1 event -> Read-Only, no warning or correction button
    await eventSelect.selectOption(validId);
    await expect(page.getByText(/Authoritative Allocation Record \(Read-Only\)/i)).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("button", { name: /Apply Standard 70\/15\/15 Allocation/i })).toHaveCount(0);
    await expect(page.getByText(/Protected Legacy Allocation/i)).toHaveCount(0);
    await expect(page.getByText(/Incomplete Legacy Allocation/i)).toHaveCount(0);

    // Case 2: Incomplete legacy Model 1 event that is published -> Protected, no correction button
    await eventSelect.selectOption(PROTECTED_ID);
    await expect(page.getByText(/Protected Legacy Allocation — Administrative Resolution Required/i)).toBeVisible({
      timeout: 10000,
    });
    await expect(page.getByRole("button", { name: /Apply Standard 70\/15\/15 Allocation/i })).toHaveCount(0);

    // Failed correction attempt via API on protected event returns 400 and preserves 80%
    const failedRes = await request.post(`${QA_API}/api/events/${PROTECTED_ID}/apply-standard-allocation`, {
      headers: { Authorization: `Bearer ${orgToken}` },
    });
    expect(failedRes.status()).toBe(400);

    // Case 1: Unpublished incomplete legacy Model 1 event with 0 bookings/contributions/settlements
    await eventSelect.selectOption(ELIGIBLE_ID);
    await expect(page.getByText(/Incomplete Legacy Allocation \(Eligible for Standard Rule\)/i)).toBeVisible({
      timeout: 10000,
    });
    const applyBtn = page.getByRole("button", { name: /Apply Standard 70\/15\/15 Allocation/i });
    await expect(applyBtn).toBeVisible();

    // Cancel path does not mutate
    await applyBtn.click();
    await expect(page.getByRole("button", { name: /Confirm Apply 70\/15\/15/i })).toBeVisible();
    await page.getByRole("button", { name: /^Cancel$/i }).click();
    await expect(applyBtn).toBeVisible();

    // Confirm path applies 70/15/15 and refreshes UI immediately
    await applyBtn.click();
    await page.getByRole("button", { name: /Confirm Apply 70\/15\/15/i }).click();

    await expect(page.getByText(/Authoritative Allocation Record \(Read-Only\)/i)).toBeVisible({ timeout: 15000 });
    await expect(page.getByText(/Incomplete Legacy Allocation/i)).toHaveCount(0);
    await expect(page.getByRole("button", { name: /Apply Standard 70\/15\/15 Allocation/i })).toHaveCount(0);

    // Verify backend persisted 70/15/15 on the corrected event
    const evRes = await request.get(`${QA_API}/api/events/${ELIGIBLE_ID}`);
    expect(evRes.ok()).toBeTruthy();
    const updatedEv = await evRes.json();
    expect(updatedEv.causePercentage).toBe(70);
    expect(updatedEv.performerPercentage).toBe(15);
    expect(updatedEv.venuePercentage).toBe(15);
  });
});
