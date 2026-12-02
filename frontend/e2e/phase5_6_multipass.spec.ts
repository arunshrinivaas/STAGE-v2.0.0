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

test("STAGE Phase 5.6 Multi-Attendee Digital Passes & My Passes UI", async ({
  page,
  request,
}) => {
  test.setTimeout(90000);
  const stamp = Date.now().toString().slice(-6);

  // Organiser creates a clean 70/15/15 paid Model 1 event
  await uiLogin(page, "organizer@deltamelody.org");
  const orgToken = await page.evaluate(() => localStorage.getItem("stage_auth_token"));
  const evTitle = `QA MultiPass UI ${stamp}`;
  const evRes = await request.post(`${QA_API}/api/events`, {
    headers: { Authorization: `Bearer ${orgToken}` },
    data: {
      title: evTitle,
      artForm: "Music",
      date: "2027-10-15",
      time: "19:30",
      venueId: "venue-01",
      venueName: "The Vault Amphitheater",
      city: "Kolkata",
      totalSeats: 40,
      eventModel: "model_1_commercial",
      ticketingType: "paid_pass",
      causeId: "cause-01",
      ticketPrice: 500,
      causePercentage: 70,
      performerPercentage: 15,
      venuePercentage: 15,
      attendanceMode: "standing",
    },
  });
  expect(evRes.status()).toBe(201);
  const ev = await evRes.json();

  // Audience logs in, books 2 passes with 2 individual attendees via ReservationModal
  await uiLogin(page, "rhea.sen@example.com");
  const audToken = await page.evaluate(() => localStorage.getItem("stage_auth_token"));

  await page.goto(`${QA_UI}/`, { waitUntil: "networkidle" });
  const card = page.locator("article").filter({ hasText: evTitle }).first();
  await card.scrollIntoViewIfNeeded();
  await card.getByRole("button", { name: /Reserve Pass/i }).click();

  await page.getByRole("button", { name: "2 Passes" }).click();
  await page.getByLabel("Purchaser Phone Number").fill("+91 9876543210");
  const att1Name = `Rhea QA ${stamp}`;
  const att2Name = `Kabir QA ${stamp}`;
  await page.getByLabel("Attendee 1 Full Name").fill(att1Name);
  await page.getByLabel("Attendee 1 Age").fill("28");
  await page.getByLabel("Attendee 2 Full Name").fill(att2Name);
  await page.getByLabel("Attendee 2 Age").fill("31");
  await page.getByRole("button", { name: /Continue to Order Summary/i }).click();
  await page.getByRole("button", { name: /Proceed to Payment Method/i }).click();
  await page.getByRole("button", { name: /Confirm Payment/i }).click();
  await expect(page.getByText("Payment Confirmed & Digital Pass Issued")).toBeVisible({ timeout: 10000 });
  await page.getByRole("button", { name: /Done|Close/i }).first().click();

  // Navigate to Audience Dashboard -> My Passes and verify both individual passes appear
  await page.goto(`${QA_UI}/dashboard/audience`, { waitUntil: "networkidle" });
  await page.getByRole("button", { name: /My Passes/i }).first().click();
  await expect(page.getByText(att1Name)).toBeVisible({ timeout: 10000 });
  await expect(page.getByText(att2Name)).toBeVisible({ timeout: 10000 });

  // Verify API /api/passes/my-passes returns 2 distinct passes with unique tokens for this event
  const myPasses = await (
    await request.get(`${QA_API}/api/passes/my-passes`, {
      headers: { Authorization: `Bearer ${audToken}` },
    })
  ).json();
  const evPasses = myPasses.filter((p: any) => p.eventId === ev.id);
  expect(evPasses.length).toBe(2);
  expect(new Set(evPasses.map((p: any) => p.verificationToken)).size).toBe(2);

  // Cancel booking from My Bookings -> verify both passes become cancelled
  await page.getByRole("button", { name: /My Bookings/i }).first().click();
  const bookingRow = page.getByText(evPasses[0].bookingCode).locator("xpath=ancestor::div[contains(@class,'rounded-2xl')][1]");
  await bookingRow.getByRole("button", { name: "Cancel", exact: true }).click();
  await page.getByRole("button", { name: /Confirm Cancellation/i }).click();
  await expect(page.getByText(/Cancellation Confirmed/i)).toBeVisible({ timeout: 10000 });

  const myPassesAfter = await (
    await request.get(`${QA_API}/api/passes/my-passes`, {
      headers: { Authorization: `Bearer ${audToken}` },
    })
  ).json();
  const evPassesAfter = myPassesAfter.filter((p: any) => p.eventId === ev.id);
  expect(evPassesAfter.length).toBe(2);
  expect(evPassesAfter.every((p: any) => p.status === "cancelled")).toBe(true);
  console.log("P56_MULTIPASS_UI_VERIFIED:", ev.id, "passes:", evPassesAfter.length, "all_cancelled: true");
});
