import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import ts from "typescript";

// Transpile frontend/src/lib/bookingAttendees.ts on the fly for Node test execution
const tsPath = path.resolve("src/lib/bookingAttendees.ts");
const tsSource = fs.readFileSync(tsPath, "utf8");
const jsOutput = ts.transpileModule(tsSource, {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
}).outputText;

const mod = { exports: {} };
const fn = new Function("exports", "module", jsOutput);
fn(mod.exports, mod);
const {
  createInitialAttendees,
  resizeAttendees,
  shouldShowSameAsPurchaser,
  applySameAsPurchaser,
  syncPurchaserNameToAttendees,
  PAYMENT_METHODS,
  requiresPaymentStep,
  validateBookingForm,
} = mod.exports;

test("dynamic attendee quantity transitions (1 -> 2 -> 4 -> 6 -> 1) preserve & trim state", () => {
  // Start with 1 pass
  let attendees = createInitialAttendees(1);
  assert.equal(attendees.length, 1);
  attendees[0] = { ...attendees[0], fullName: "Aarav Mehta", age: "29" };

  // Change quantity from 1 to 2: verify 2 sections & preserved details
  attendees = resizeAttendees(attendees, 2);
  assert.equal(attendees.length, 2);
  assert.equal(attendees[0].fullName, "Aarav Mehta");
  assert.equal(attendees[0].age, "29");
  assert.equal(attendees[1].fullName, "");
  assert.equal(attendees[1].age, "");

  attendees[1] = { ...attendees[1], fullName: "Clara Dubois", age: "27" };

  // Change quantity from 2 to 4: verify 4 sections & preserved details
  attendees = resizeAttendees(attendees, 4);
  assert.equal(attendees.length, 4);
  assert.equal(attendees[0].fullName, "Aarav Mehta");
  assert.equal(attendees[1].fullName, "Clara Dubois");
  assert.equal(attendees[2].fullName, "");
  assert.equal(attendees[3].fullName, "");

  attendees[2] = { ...attendees[2], fullName: "Riya Sen", age: "24" };
  attendees[3] = { ...attendees[3], fullName: "Kabir Roy", age: "31" };

  // Change quantity from 4 to 6: verify 6 sections
  attendees = resizeAttendees(attendees, 6);
  assert.equal(attendees.length, 6);
  assert.equal(attendees[3].fullName, "Kabir Roy");
  assert.equal(attendees[4].fullName, "");
  assert.equal(attendees[5].fullName, "");

  // Change quantity from 4/6 down to 1: verify 1 section & excess removed
  attendees = resizeAttendees(attendees, 1);
  assert.equal(attendees.length, 1);
  assert.equal(attendees[0].fullName, "Aarav Mehta");
  assert.equal(attendees[0].age, "29");
});

test("validation blocks missing attendee name or age and enforces exact N payload", () => {
  let attendees = createInitialAttendees(2);
  attendees[0] = { ...attendees[0], fullName: "Pooja Sen", age: "30" };
  // Attendee 2 missing name & age
  const missingNameRes = validateBookingForm({
    ticketCount: 2,
    purchaserName: "Purchaser One",
    purchaserPhone: "+91 98765 43210",
    purchaserEmail: "purchaser@example.com",
    attendees,
  });
  assert.equal(missingNameRes.valid, false);
  assert.match(missingNameRes.error, /Attendee 2/);

  // Attendee 2 has name, missing age
  attendees[1] = { ...attendees[1], fullName: "Guest Two", age: "" };
  const missingAgeRes = validateBookingForm({
    ticketCount: 2,
    purchaserName: "Purchaser One",
    purchaserPhone: "+91 98765 43210",
    purchaserEmail: "purchaser@example.com",
    attendees,
  });
  assert.equal(missingAgeRes.valid, false);
  assert.match(missingAgeRes.error, /age/i);

  // Valid 2 attendees
  attendees[1] = { ...attendees[1], fullName: "Guest Two", age: "25" };
  const okRes = validateBookingForm({
    ticketCount: 2,
    purchaserName: "Purchaser One",
    purchaserPhone: "+91 98765 43210",
    purchaserEmail: "purchaser@example.com",
    attendees,
  });
  assert.equal(okRes.valid, true);
  assert.equal(okRes.attendeesPayload.length, 2);
  assert.deepEqual(okRes.attendeesPayload, [
    { fullName: "Pooja Sen", age: 30 },
    { fullName: "Guest Two", age: 25 },
  ]);
});

test("Same as purchaser checkbox visibility, sync, uncheck preservation, and mandatory age", () => {
  // 1. Appears for 1 pass, hidden for > 1 passes
  assert.equal(shouldShowSameAsPurchaser(1), true);
  assert.equal(shouldShowSameAsPurchaser(2), false);
  assert.equal(shouldShowSameAsPurchaser(4), false);

  let purchaserName = "Pooja Sen";
  let attendees = createInitialAttendees(1);
  let sameAsPurchaser = true;

  // 3. Checking copies purchaser name without inventing age
  attendees = applySameAsPurchaser(attendees, purchaserName, sameAsPurchaser);
  assert.equal(attendees[0].fullName, "Pooja Sen");
  assert.equal(attendees[0].age, "");

  // 4. Changing purchaser name updates Attendee 1 while checked
  purchaserName = "Pooja Sen Updated";
  attendees = syncPurchaserNameToAttendees(attendees, purchaserName, sameAsPurchaser, 1);
  assert.equal(attendees[0].fullName, "Pooja Sen Updated");

  // 5. Unchecking preserves current name & allows independent editing
  sameAsPurchaser = false;
  attendees = applySameAsPurchaser(attendees, purchaserName, sameAsPurchaser);
  assert.equal(attendees[0].fullName, "Pooja Sen Updated");
  attendees = attendees.map((a, i) => (i === 0 ? { ...a, fullName: "Independent Guest" } : a));

  // 6. Changing purchaser name after unchecking does NOT overwrite attendee name
  purchaserName = "Another Purchaser";
  attendees = syncPurchaserNameToAttendees(attendees, purchaserName, sameAsPurchaser, 1);
  assert.equal(attendees[0].fullName, "Independent Guest");

  // 7. Attendee age remains mandatory even when linked to purchaser
  const missingAge = validateBookingForm({
    ticketCount: 1,
    purchaserName,
    purchaserPhone: "+91 98765 43210",
    purchaserEmail: "pooja@example.com",
    attendees,
  });
  assert.equal(missingAge.valid, false);
  assert.match(missingAge.error, /age/i);

  // 8. Valid single-pass payload keeps purchaser and 1 attendee separate
  attendees = attendees.map((a, i) => (i === 0 ? { ...a, age: "28" } : a));
  const validSingle = validateBookingForm({
    ticketCount: 1,
    purchaserName,
    purchaserPhone: "+91 98765 43210",
    purchaserEmail: "pooja@example.com",
    attendees,
  });
  assert.equal(validSingle.valid, true);
  assert.equal(validSingle.attendeesPayload.length, 1);
  assert.deepEqual(validSingle.attendeesPayload[0], { fullName: "Independent Guest", age: 28 });
});

test("payment method list, model-specific payment gating, and back-navigation state preservation", () => {
  assert.deepEqual(
    PAYMENT_METHODS.map((m) => m.id),
    ["upi", "credit_card", "debit_card", "net_banking", "digital_wallet"]
  );
  assert.equal(requiresPaymentStep({ eventModel: "model_1_commercial", ticketingType: "paid_pass" }), true);
  assert.equal(requiresPaymentStep({ eventModel: "model_2_open_talent", ticketingType: "free_rsvp" }), false);
  assert.equal(requiresPaymentStep({ eventModel: "model_3_cause_driven", ticketingType: "open_walkin", voluntaryDonation: 0 }), false);
  assert.equal(requiresPaymentStep({ eventModel: "model_3_cause_driven", ticketingType: "open_walkin", voluntaryDonation: 500 }), true);

  // Back navigation from summary/payment to attendees preserves entered attendee details
  let attendees = createInitialAttendees(2);
  attendees[0] = { ...attendees[0], fullName: "Back Nav One", age: "26" };
  attendees[1] = { ...attendees[1], fullName: "Back Nav Two", age: "31" };
  const check = validateBookingForm({
    ticketCount: 2,
    purchaserName: "Purchaser Back",
    purchaserPhone: "+91 99999 88888",
    purchaserEmail: "back@example.com",
    attendees,
  });
  assert.equal(check.valid, true);
  assert.equal(attendees[0].fullName, "Back Nav One");
  assert.equal(attendees[1].fullName, "Back Nav Two");
});
