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

test("STAGE Phase 5.3 Full Multi-Role Acceptance Suite (Models 1, 2, 3 & Municipal)", async ({
  page,
  request,
}) => {
  test.setTimeout(120000);
  const stamp = Date.now().toString().slice(-6);

  // =========================================================================
  // MODEL 1 — FUNDRAISING EVENT (Organiser creates 70/15/15 -> Audience books 2 -> Cancel & Reverse)
  // =========================================================================
  await uiLogin(page, "organizer@deltamelody.org");
  await page.goto(`${QA_UI}/dashboard/organiser`, { waitUntil: "networkidle" });

  // Open CreateEventModal via Launch Event button
  await page.getByRole("button", { name: /Launch Event/i }).click();
  const m1Title = `QA Model 1 Fundraising ${stamp}`;
  await page.locator('form input[type="text"]').first().fill(m1Title);

  // Select venue-01 (140 seated / 200 standing) & standing mode
  const modalSelects = page.locator("form select");
  await modalSelects.nth(1).selectOption("venue-01");
  await modalSelects.nth(2).selectOption("standing");

  // Confirm defaults are 70 / 15 / 15 and select cause-01
  await modalSelects.nth(3).selectOption("cause-01");
  await page.getByRole("button", { name: /Publish Event on STAGE/i }).click();
  await page.waitForTimeout(1000);

  // Reload and verify 70/15/15 + standing persisted
  await page.reload({ waitUntil: "networkidle" });
  const m1EvRes = await request.get(`${QA_API}/api/events`);
  const allEvents = await m1EvRes.json();
  const m1Event = allEvents.find((e: any) => e.title === m1Title);
  expect(m1Event).toBeTruthy();
  expect(m1Event.causePercentage).toBe(70);
  expect(m1Event.performerPercentage).toBe(15);
  expect(m1Event.venuePercentage).toBe(15);
  expect(m1Event.attendanceMode).toBe("standing");
  console.log("M1_CREATED_EVENT:", m1Event.id, "70/15/15", m1Event.attendanceMode);

  // Audience purchases 2 passes via ReservationModal UI
  await uiLogin(page, "rhea.sen@example.com");
  const audToken = await page.evaluate(() => localStorage.getItem("stage_auth_token"));
  await page.goto(`${QA_UI}/`, { waitUntil: "networkidle" });

  // Click Reserve Pass on our newly created Model 1 event article card
  const m1Card = page.locator("article").filter({ hasText: m1Title }).first();
  await m1Card.scrollIntoViewIfNeeded();
  await m1Card.getByRole("button", { name: /Reserve Pass/i }).click();

  // Select 2 passes, fill purchaser phone & 2 attendee details, proceed to payment
  await page.getByRole("button", { name: "2 Passes" }).click();
  await page.getByLabel("Purchaser Phone Number").fill("+91 9876543210");
  await page.getByLabel("Attendee 1 Full Name").fill("Rhea Sen");
  await page.getByLabel("Attendee 1 Age").fill("28");
  await page.getByLabel("Attendee 2 Full Name").fill("Arjun Sen");
  await page.getByLabel("Attendee 2 Age").fill("30");
  await page.getByRole("button", { name: /Continue to Order Summary/i }).click();
  await page.getByRole("button", { name: /Proceed to Payment Method/i }).click();
  await page.getByRole("button", { name: /Confirm Payment/i }).click();
  await expect(page.getByText("Payment Confirmed & Digital Pass Issued")).toBeVisible({ timeout: 10000 });
  await page.getByRole("button", { name: /Done|Close/i }).first().click();

  // Verify booking & settlement via API
  const audBookings = await (
    await request.get(`${QA_API}/api/bookings`, {
      headers: { Authorization: `Bearer ${audToken}` },
    })
  ).json();
  const m1Booking = audBookings.find((b: any) => b.eventId === m1Event.id);
  expect(m1Booking).toBeTruthy();
  expect(m1Booking.ticketCount).toBe(2);
  expect(m1Booking.totalPaid).toBe(1000);

  // Check organiser settlements & reconciliation
  const orgLoginRes = await (
    await request.post(`${QA_API}/api/auth/login`, {
      data: { email: "organizer@deltamelody.org", password: "x", demoRole: "organiser" },
    })
  ).json();
  const orgToken = orgLoginRes.token;
  const settlements = await (
    await request.get(`${QA_API}/api/settlements`, {
      headers: { Authorization: `Bearer ${orgToken}` },
    })
  ).json();
  const m1Stl = settlements.find((s: any) => s.event_id === m1Event.id);
  expect(m1Stl).toBeTruthy();
  expect(Number(m1Stl.gross_amount)).toBe(1000);
  const m1StlDetail = await (
    await request.get(`${QA_API}/api/settlements/${m1Stl.id}`, {
      headers: { Authorization: `Bearer ${orgToken}` },
    })
  ).json();
  expect(Number(m1StlDetail.settlement.cause_share)).toBe(700);
  expect(Number(m1StlDetail.settlement.performer_share)).toBe(150);
  expect(Number(m1StlDetail.settlement.platform_fee)).toBe(0);
  expect(Number(m1StlDetail.reconciliation.venue_share)).toBe(150);
  expect(Number(m1StlDetail.reconciliation.net_distributable_amount)).toBe(1000);
  expect(m1StlDetail.reconciliation.reconciled).toBe(true);
  expect(m1StlDetail.reconciliation.ledger_balanced).toBe(true);
  console.log("M1_SETTLEMENT_VERIFIED:", m1Stl.id, "700/150/150 reconciled:", m1StlDetail.reconciliation.reconciled);

  // Audience cancels booking in /dashboard/audience UI -> verifies settlement reversal
  await page.goto(`${QA_UI}/dashboard/audience`, { waitUntil: "networkidle" });
  await page.getByRole("button", { name: /My Bookings|Bookings/i }).first().click();
  const bookingRow = page.getByText(m1Booking.bookingCode).locator("xpath=ancestor::div[contains(@class,'rounded-2xl')][1]");
  await bookingRow.getByRole("button", { name: "Cancel", exact: true }).click();
  await page.getByRole("button", { name: /Confirm Cancellation/i }).click();
  await expect(page.getByText(/Cancellation Confirmed/i)).toBeVisible({ timeout: 10000 });

  const settlementsAfterCancel = await (
    await request.get(`${QA_API}/api/settlements`, {
      headers: { Authorization: `Bearer ${orgToken}` },
    })
  ).json();
  const m1StlAfter = settlementsAfterCancel.find((s: any) => s.id === m1Stl.id);
  expect(m1StlAfter.status).toBe("reversed");
  console.log("M1_CANCELLATION_REVERSED:", m1StlAfter.id, m1StlAfter.status);

  // =========================================================================
  // MODEL 2 — OPEN TALENT (Provider dashboard + Performer Apply + Organiser Review + Audience RSVP)
  // =========================================================================
  await uiLogin(page, "priya@heritagestages.live");
  await page.goto(`${QA_UI}/dashboard/provider`, { waitUntil: "networkidle" });
  await expect(page.getByText(/Venue Provider|Priya Sanghavi/i).first()).toBeVisible();

  // Create Model 2 opportunity (Organiser creates so Organiser can accept application per talent.py:352)
  const m2Title = `QA Model 2 Open Talent ${stamp}`;
  const m2EvRes = await request.post(`${QA_API}/api/events`, {
    headers: { Authorization: `Bearer ${orgToken}` },
    data: {
      title: m2Title,
      artForm: "Music",
      date: "2027-05-10",
      time: "18:00",
      venueId: "venue-01",
      venueName: "The Vault Amphitheater",
      city: "Kolkata",
      totalSeats: 1,
      eventModel: "model_2_open_talent",
      ticketingType: "free_rsvp",
      attendanceMode: "standing",
    },
  });
  expect(m2EvRes.status()).toBe(201);
  const m2Event = await m2EvRes.json();

  // Performer logs in and verifies /dashboard/performer renders (note: Open Talent tab button absent in performer/page.tsx UI)
  await uiLogin(page, "aarav@stage.live");
  const perfToken = await page.evaluate(() => localStorage.getItem("stage_auth_token"));
  await page.goto(`${QA_UI}/dashboard/performer`, { waitUntil: "networkidle" });
  await expect(page.getByText(/My Stage Pitches/i)).toBeVisible();
  const hasOpenTalentTab = await page.getByRole("button", { name: /Open Talent/i }).count();
  console.log("PERFORMER_OPEN_TALENT_TAB_COUNT:", hasOpenTalentTab);

  // Verify Performer applies via backend API /api/talent/opportunities/{id}/apply
  const applyRes = await request.post(`${QA_API}/api/talent/opportunities/${m2Event.id}/apply`, {
    headers: { Authorization: `Bearer ${perfToken}` },
    data: {
      artForm: "Music",
      statement: "Acoustic sitar duet ready for open showcase.",
      technicalRequirements: "2 condenser mics",
    },
  });
  expect(applyRes.status()).toBe(201);

  // Organiser accepts application
  const myApps = await (
    await request.get(`${QA_API}/api/talent/applications/my`, {
      headers: { Authorization: `Bearer ${perfToken}` },
    })
  ).json();
  const m2App = myApps.find((a: any) => a.eventId === m2Event.id);
  expect(m2App).toBeTruthy();
  const accRes = await request.patch(`${QA_API}/api/talent/applications/${m2App.id}/status`, {
    headers: { Authorization: `Bearer ${orgToken}` },
    data: { status: "accepted", reason: "Confirmed for Open Talent showcase" },
  });
  expect(accRes.status()).toBe(200);

  // Audience performs free RSVP & tests duplicate RSVP block
  const rsvp1 = await request.post(`${QA_API}/api/bookings`, {
    headers: { Authorization: `Bearer ${audToken}` },
    data: {
      eventId: m2Event.id,
      ticketCount: 1,
      attendeeName: "Rhea Sen",
      attendeeEmail: "rhea.sen@example.com",
    },
  });
  expect(rsvp1.status()).toBe(201);
  expect((await rsvp1.json()).totalPaid).toBe(0);

  const rsvpDup = await request.post(`${QA_API}/api/bookings`, {
    headers: { Authorization: `Bearer ${audToken}` },
    data: {
      eventId: m2Event.id,
      ticketCount: 1,
      attendeeName: "Rhea Sen",
      attendeeEmail: "rhea.sen@example.com",
    },
  });
  expect(rsvpDup.status()).toBe(409);

  // Second existing audience user attempts RSVP when capacity is full (1/1) -> blocked (400)
  await uiLogin(page, "phone_919876543210@stage.phone");
  const aud2Token = await page.evaluate(() => localStorage.getItem("stage_auth_token"));
  expect(aud2Token).toBeTruthy();

  const rsvpFull = await request.post(`${QA_API}/api/bookings`, {
    headers: { Authorization: `Bearer ${aud2Token}` },
    data: {
      eventId: m2Event.id,
      ticketCount: 1,
      attendeeName: "STAGE Patron",
      attendeeEmail: "phone_919876543210@stage.phone",
    },
  });
  expect(rsvpFull.status()).toBe(400);
  console.log("M2_VERIFIED:", m2Event.id, "app:", m2App.id, "dup_rsvp_status:", rsvpDup.status(), "full_rsvp_status:", rsvpFull.status());

  // =========================================================================
  // MODEL 3 — COMMUNITY PERFORMANCE (Free pass skipping donation + optional 100% donation)
  // =========================================================================
  const m3Title = `QA Model 3 Community ${stamp}`;
  const m3EvRes = await request.post(`${QA_API}/api/events`, {
    headers: { Authorization: `Bearer ${orgToken}` },
    data: {
      title: m3Title,
      artForm: "Folk",
      date: "2027-05-15",
      time: "17:30",
      venueId: "venue-01",
      venueName: "The Vault Amphitheater",
      city: "Kolkata",
      totalSeats: 50,
      eventModel: "model_3_cause_driven",
      ticketingType: "free_rsvp",
      causeId: "cause-01",
      causeName: "Nurturing Rural Musical Heritage",
      attendanceMode: "standing",
    },
  });
  expect(m3EvRes.status()).toBe(201);
  const m3Event = await m3EvRes.json();

  // Audience gets free pass without donating
  const m3PassRes = await request.post(`${QA_API}/api/bookings`, {
    headers: { Authorization: `Bearer ${audToken}` },
    data: {
      eventId: m3Event.id,
      ticketCount: 1,
      attendeeName: "Rhea Sen",
      attendeeEmail: "rhea.sen@example.com",
    },
  });
  expect(m3PassRes.status()).toBe(201);
  expect((await m3PassRes.json()).totalPaid).toBe(0);

  // Optional ₹250 donation -> 100% to cause
  const donRes = await request.post(`${QA_API}/api/causes/cause-01/contribute`, {
    headers: { Authorization: `Bearer ${audToken}` },
    data: {
      amount: 250,
      eventId: m3Event.id,
      donorName: "Rhea Sen",
      donorEmail: "rhea.sen@example.com",
      paymentMethod: "upi",
      paymentAmount: 250,
      idempotencyKey: `qa-m3-${stamp}`,
    },
  });
  expect(donRes.status()).toBe(201);
  const donSettlements = await (
    await request.get(`${QA_API}/api/settlements`, {
      headers: { Authorization: `Bearer ${orgToken}` },
    })
  ).json();
  const m3Stl = donSettlements.find((s: any) => s.event_id === m3Event.id);
  expect(m3Stl).toBeTruthy();
  expect(Number(m3Stl.cause_share)).toBe(250);
  expect(Number(m3Stl.performer_share)).toBe(0);
  expect(Number(m3Stl.venue_share || 0)).toBe(0);
  expect(Number(m3Stl.platform_fee)).toBe(0);
  console.log("M3_VERIFIED:", m3Event.id, "donation_cause_share:", m3Stl.cause_share);

  // =========================================================================
  // MUNICIPAL WORKFLOW (Organiser submits valid letter, cannot self-approve; Admin missing check)
  // =========================================================================
  await uiLogin(page, "organizer@deltamelody.org");
  await page.goto(`${QA_UI}/dashboard/organiser`, { waitUntil: "networkidle" });
  await page.getByRole("button", { name: /Municipal Intimation \(RAG\)/i }).click();

  // Select our new clean 70/15/15 standing Model 1 event
  const eventSelect = page.locator("select").nth(1);
  await eventSelect.selectOption(m1Event.id);
  await page.getByPlaceholder(/e\.g\. Municipal Corporation Cultural Cell/i).fill("Municipal Corporation of Kolkata");
  await page.getByPlaceholder(/Enter verified municipal office address/i).fill("5 S.N. Banerjee Road, Kolkata");
  await page.getByRole("button", { name: /Generate Structured Draft/i }).click();
  await expect(page.getByRole("button", { name: /Mark Reviewed/i })).toBeVisible({ timeout: 25000 });
  await page.getByRole("button", { name: /Mark Reviewed/i }).click();
  await expect(page.getByRole("button", { name: /Mark Submitted/i })).toBeVisible({ timeout: 10000 });
  await page.getByRole("button", { name: /Mark Submitted/i }).click();
  await expect(page.getByRole("button", { name: /Record Acknowledgement Receipt/i })).toBeVisible({ timeout: 10000 });
  await page.getByPlaceholder(/Receipt reference/i).fill("KMC Receipt #QA-501");
  await page.getByRole("button", { name: /Record Acknowledgement Receipt/i }).click();
  await page.waitForTimeout(800);

  // Verify Organiser cannot self-approve via API (403) and Admin account availability
  const muniList = await (
    await request.get(`${QA_API}/api/civic/intimation-letters`, {
      headers: { Authorization: `Bearer ${orgToken}` },
    })
  ).json();
  const muniDoc = muniList.find((d: any) => d.eventId === m1Event.id);
  expect(muniDoc).toBeTruthy();
  expect(muniDoc.status).toBe("Acknowledged");

  const orgSelfApprove = await request.post(`${QA_API}/api/civic/intimation-letters/${muniDoc.id}/status`, {
    headers: { Authorization: `Bearer ${orgToken}` },
    data: { status: "Approved", note: "Attempted self-approval" },
  });
  expect(orgSelfApprove.status()).toBe(403);

  const adminDemoRes = await request.post(`${QA_API}/api/auth/demo-login`, {
    data: { role: "admin" },
  });
  console.log("ADMIN_DEMO_LOGIN_STATUS:", adminDemoRes.status());
  console.log("MUNICIPAL_VERIFIED:", muniDoc.id, muniDoc.status, "self_approve_status:", orgSelfApprove.status());

  // =========================================================================
  // SECURITY: CROSS-USER PRIVACY & ROLE RBAC
  // =========================================================================
  const orgViewBookings = await request.get(`${QA_API}/api/bookings`, {
    headers: { Authorization: `Bearer ${orgToken}` },
  });
  const orgBookings = await orgViewBookings.json();
  // Organiser can see bookings for their own event, but Performer cannot view bookings at all (403)
  const perfBookings = await request.get(`${QA_API}/api/bookings`, {
    headers: { Authorization: `Bearer ${perfToken}` },
  });
  expect(perfBookings.status()).toBe(403);

  const audCreateEvent = await request.post(`${QA_API}/api/events`, {
    headers: { Authorization: `Bearer ${audToken}` },
    data: { title: "Unauthorized", artForm: "Music", date: "2027-06-01", time: "19:00" },
  });
  expect(audCreateEvent.status()).toBe(403);

  const perfMuniList = await request.get(`${QA_API}/api/civic/intimation-letters`, {
    headers: { Authorization: `Bearer ${perfToken}` },
  });
  expect(perfMuniList.status()).toBe(403);

  console.log("SECURITY_VERIFIED: perf_bookings=", perfBookings.status(), "aud_create_event=", audCreateEvent.status(), "perf_muni=", perfMuniList.status(), "org_bookings_count=", orgBookings.length);
});
