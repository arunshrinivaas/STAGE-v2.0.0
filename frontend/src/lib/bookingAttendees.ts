export interface AttendeeDraft {
  key: string;
  fullName: string;
  age: string;
}

export interface ValidatedAttendee {
  fullName: string;
  age: number;
}

/**
 * Single source of truth for resizing attendee slots when pass quantity changes.
 * - Preserves already-entered attendee details when quantity increases.
 * - Retains only the first N attendee records when quantity decreases.
 */
export function resizeAttendees(
  current: AttendeeDraft[],
  nextCount: number
): AttendeeDraft[] {
  const safeCount = Math.max(1, nextCount);
  if (safeCount <= current.length) {
    return current.slice(0, safeCount);
  }
  const next = [...current];
  for (let i = current.length; i < safeCount; i += 1) {
    next.push({
      key: `att-slot-${i}`,
      fullName: "",
      age: "",
    });
  }
  return next;
}

export function createInitialAttendees(count: number, defaultFirstName = ""): AttendeeDraft[] {
  const slots = resizeAttendees([], count);
  if (defaultFirstName && slots.length > 0) {
    slots[0] = { ...slots[0], fullName: defaultFirstName };
  }
  return slots;
}

export function shouldShowSameAsPurchaser(ticketCount: number): boolean {
  return ticketCount === 1;
}

export function applySameAsPurchaser(
  attendees: AttendeeDraft[],
  purchaserName: string,
  checked: boolean
): AttendeeDraft[] {
  if (!checked || attendees.length === 0) {
    return [...attendees];
  }
  return attendees.map((att, idx) =>
    idx === 0 ? { ...att, fullName: purchaserName } : att
  );
}

export function syncPurchaserNameToAttendees(
  attendees: AttendeeDraft[],
  nextPurchaserName: string,
  sameAsPurchaser: boolean,
  ticketCount: number
): AttendeeDraft[] {
  if (ticketCount !== 1 || !sameAsPurchaser || attendees.length === 0) {
    return attendees;
  }
  return attendees.map((att, idx) =>
    idx === 0 ? { ...att, fullName: nextPurchaserName } : att
  );
}

export type PaymentMethod =
  | "upi"
  | "credit_card"
  | "debit_card"
  | "net_banking"
  | "digital_wallet";

export type PaymentState =
  | "pending"
  | "processing"
  | "successful"
  | "failed"
  | "cancelled";

export type BookingStep =
  | "attendees"
  | "summary"
  | "payment"
  | "processing"
  | "result";

export const PAYMENT_METHODS: Array<{ id: PaymentMethod; label: string; hint: string }> = [
  { id: "upi", label: "UPI", hint: "Simulated UPI intent" },
  { id: "credit_card", label: "Credit Card", hint: "Simulated card authorization" },
  { id: "debit_card", label: "Debit Card", hint: "Simulated debit authorization" },
  { id: "net_banking", label: "Net Banking", hint: "Simulated bank portal" },
  { id: "digital_wallet", label: "Digital Wallet", hint: "Simulated wallet transfer" },
];

export function requiresPaymentStep(params: {
  eventModel?: string;
  ticketingType?: string;
  voluntaryDonation?: number;
}): boolean {
  const { eventModel, ticketingType, voluntaryDonation = 0 } = params;
  if (eventModel === "model_3_cause_driven") {
    return voluntaryDonation > 0;
  }
  if (eventModel === "model_2_open_talent" || ticketingType === "free_rsvp" || ticketingType === "open_walkin") {
    return false;
  }
  return true;
}

export function validateBookingForm(params: {
  ticketCount: number;
  purchaserName: string;
  purchaserPhone: string;
  purchaserEmail: string;
  attendees: AttendeeDraft[];
}):
  | { valid: true; attendeesPayload: ValidatedAttendee[] }
  | { valid: false; error: string } {
  const { ticketCount, purchaserName, purchaserPhone, purchaserEmail, attendees } = params;

  if (!purchaserName.trim()) {
    return { valid: false, error: "Purchaser full name is required." };
  }
  if (!purchaserPhone.trim()) {
    return { valid: false, error: "Purchaser phone number is required." };
  }
  if (!purchaserEmail.trim() || !purchaserEmail.includes("@")) {
    return { valid: false, error: "A valid purchaser email address is required." };
  }
  if (attendees.length !== ticketCount) {
    return {
      valid: false,
      error: `Expected ${ticketCount} attendee record(s), found ${attendees.length}.`,
    };
  }

  const attendeesPayload: ValidatedAttendee[] = [];
  for (let i = 0; i < attendees.length; i += 1) {
    const att = attendees[i];
    const name = att.fullName.trim();
    const ageNum = Number(att.age);
    if (!name) {
      return {
        valid: false,
        error: `Please enter the full name for Attendee ${i + 1}.`,
      };
    }
    if (!Number.isInteger(ageNum) || ageNum < 1 || ageNum > 120) {
      return {
        valid: false,
        error: `Please enter a valid age (1–120) for Attendee ${i + 1}.`,
      };
    }
    attendeesPayload.push({ fullName: name, age: ageNum });
  }

  return { valid: true, attendeesPayload };
}
