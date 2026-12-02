import {
  StageVenue,
  PerformanceEvent,
  SocialCause,
  CauseChangeHistoryEntry,
  TalentApplication,
  PerformanceRequest,
  AudienceBooking,
  PlatformNotification,
  LedgerEntry,
  AiCommandResponse,
  User,
  RoleType,
  EventChangeHistoryItem,
  EventUpdatePayload,
  VenueUpdatePayload,
  FaqItem,
  HelpAgentResponse,
} from "@/types";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
    this.name = "ApiError";
  }
}

async function request<T>(endpoint: string, options?: RequestInit): Promise<T> {
  const url = `${API_BASE_URL}${endpoint}`;

  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };

  // Safely inject Bearer token from localStorage in browser environment
  if (typeof window !== "undefined") {
    try {
      const token = localStorage.getItem("stage_auth_token");
      if (token) {
        headers["Authorization"] = `Bearer ${token}`;
      }
    } catch {
      // Ignore localStorage access issues
    }
  }

  const response = await fetch(url, {
    ...options,
    headers: {
      ...headers,
      ...options?.headers,
    },
  });

  if (!response.ok) {
    let errorMessage = `HTTP error ${response.status}: ${response.statusText}`;
    try {
      const errorJson = await response.json();
      if (errorJson.detail) {
        errorMessage = errorJson.detail;
      }
    } catch {
      // Use fallback error message
    }
    throw new ApiError(errorMessage, response.status);
  }

  return response.json() as Promise<T>;
}

export const api = {
  // Authentication
  login: (payload: { email: string; password?: string; demoRole?: string }) =>
    request<{ token: string; user: User }>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  demoLogin: (payload: { role: RoleType | "admin"; userId?: string }) =>
    request<{ token: string; user: User }>("/api/auth/demo-login", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  register: (payload: {
    name: string;
    email: string;
    password?: string;
    role: RoleType | "admin";
    avatarUrl?: string;
    bio?: string;
    artForm?: string;
    handle?: string;
    venueName?: string;
    city?: string;
    organization?: string;
    focusArea?: string;
  }) =>
    request<{ token: string; user: User }>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getMe: () => request<User>("/api/auth/me"),
  logout: () =>
    request<{ status: string; message: string }>("/api/auth/logout", {
      method: "POST",
    }),

  // Venues
  getVenues: () => request<StageVenue[]>("/api/venues"),
  getVenue: (venueId: string) => request<StageVenue>(`/api/venues/${venueId}`),
  createVenue: (venue: Omit<StageVenue, "id" | "isDemonstration">) =>
    request<StageVenue>("/api/venues", {
      method: "POST",
      body: JSON.stringify(venue),
    }),
  updateVenueAvailability: (
    venueId: string,
    payload: {
      availabilityStatus?: string;
      availabilityNotice?: string;
      blockedDates?: string[];
      availableDays?: string[];
      reason?: string;
    }
  ) =>
    request<StageVenue>(`/api/venues/${venueId}/availability`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  unpublishVenue: (venueId: string, reason?: string) =>
    request<StageVenue>(`/api/venues/${venueId}/unpublish`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),
  publishVenue: (venueId: string, reason?: string) =>
    request<StageVenue>(`/api/venues/${venueId}/publish`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),

  // Performance Requests
  getRequests: () => request<PerformanceRequest[]>("/api/requests"),
  getRequest: (id: string) => request<PerformanceRequest>(`/api/requests/${id}`),
  createRequest: (
    req: Omit<PerformanceRequest, "id" | "status" | "createdAt">
  ) =>
    request<PerformanceRequest>("/api/requests", {
      method: "POST",
      body: JSON.stringify(req),
    }),
  updateRequest: (
    requestId: string,
    updates: Partial<PerformanceRequest>
  ) =>
    request<PerformanceRequest>(`/api/requests/${requestId}`, {
      method: "PUT",
      body: JSON.stringify(updates),
    }),
  withdrawRequest: (requestId: string, reason?: string) =>
    request<PerformanceRequest>(`/api/requests/${requestId}/withdraw`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),
  resubmitRequest: (requestId: string) =>
    request<PerformanceRequest>(`/api/requests/${requestId}/resubmit`, {
      method: "POST",
    }),
  updateRequestStatus: (
    requestId: string,
    status: "approved" | "rejected" | "pending" | "returned" | "withdrawn",
    reviewNote?: string
  ) =>
    request<PerformanceRequest>(`/api/requests/${requestId}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status, reviewNote }),
    }),

  // Open Talent Opportunities & Applications
  getTalentOpportunities: () => request<PerformanceEvent[]>("/api/talent/opportunities"),
  getMyTalentOpportunities: () => request<PerformanceEvent[]>("/api/talent/opportunities/my"),
  getIncomingTalentApplications: () => request<TalentApplication[]>("/api/talent/applications/incoming"),
  getOpportunityApplications: (eventId: string) =>
    request<TalentApplication[]>(`/api/talent/opportunities/${eventId}/applications`),
  applyToTalentOpportunity: (
    eventId: string,
    payload: {
      artForm: string;
      sampleWorkUrl?: string;
      statement?: string;
      technicalRequirements?: string;
    }
  ) =>
    request<TalentApplication>(`/api/talent/opportunities/${eventId}/apply`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getMyTalentApplications: () => request<TalentApplication[]>("/api/talent/applications/my"),
  getTalentApplication: (applicationId: string) =>
    request<TalentApplication>(`/api/talent/applications/${applicationId}`),
  withdrawTalentApplication: (applicationId: string, reason?: string) =>
    request<TalentApplication>(`/api/talent/applications/${applicationId}/withdraw`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),
  updateTalentApplicationStatus: (applicationId: string, status: string, reason?: string) =>
    request<TalentApplication>(`/api/talent/applications/${applicationId}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status, reason }),
    }),

  // Events & Bookings
  getEvents: () => request<PerformanceEvent[]>("/api/events"),
  createEvent: (payload: {
    title: string;
    artForm: string;
    subGenre?: string;
    date: string;
    time: string;
    venueId?: string;
    venueName?: string;
    city?: string;
    totalSeats?: number;
    priceLabel?: string;
    description?: string;
    imageUrl?: string;
    eventModel: "model_1_commercial" | "model_2_open_talent" | "model_3_cause_driven";
    ticketingType: "paid_pass" | "free_rsvp" | "open_walkin";
    performerId?: string;
    performerName?: string;
    performerHandle?: string;
    ticketPrice?: number;
    causeId?: string;
    causeName?: string;
    causePercentage?: number;
    performerPercentage?: number;
    venuePercentage?: number;
    beneficiaryName?: string;
    verificationTier?: string;
    attendanceMode?: "seated" | "standing" | "mixed";
    seatedAttendance?: number;
    standingAttendance?: number;
    mixedCapacityLimit?: number;
  }) =>
    request<PerformanceEvent>("/api/events", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getBookings: () => request<AudienceBooking[]>("/api/bookings"),
  createBooking: (payload: {
    eventId: string;
    ticketCount: number;
    attendeeName: string;
    attendeeEmail: string;
    purchaserPhone?: string;
    attendees?: Array<{ fullName: string; age: number }>;
    paymentMethod?: "upi" | "credit_card" | "debit_card" | "net_banking" | "digital_wallet";
    paymentStatus?: "pending" | "processing" | "successful" | "failed" | "cancelled";
    paymentAmount?: number;
    idempotencyKey?: string;
    simulatedOutcome?: "successful" | "failed" | "cancelled";
  }) =>
    request<AudienceBooking>("/api/bookings", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  cancelBooking: (bookingId: string, reason?: string) =>
    request<AudienceBooking>(`/api/bookings/${bookingId}/cancel`, {
      method: "POST",
      body: JSON.stringify({ reason: reason || "Cancelled by attendee" }),
    }),

  // Causes & Contributions
  getCauses: () => request<SocialCause[]>("/api/causes"),
  getCause: (causeId: string) => request<SocialCause>(`/api/causes/${causeId}`),
  createCause: (
    cause: Omit<
      SocialCause,
      "id" | "currentAmount" | "linkedPerformancesCount" | "isDemonstration"
    >
  ) =>
    request<SocialCause>("/api/causes", {
      method: "POST",
      body: JSON.stringify(cause),
    }),
  updateCause: (
    causeId: string,
    payload: Partial<SocialCause> & { reason?: string }
  ) =>
    request<SocialCause>(`/api/causes/${causeId}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  pauseCause: (causeId: string, reason?: string) =>
    request<SocialCause>(`/api/causes/${causeId}/pause`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),
  resumeCause: (causeId: string, reason?: string) =>
    request<SocialCause>(`/api/causes/${causeId}/resume`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),
  withdrawCause: (causeId: string, reason?: string) =>
    request<SocialCause>(`/api/causes/${causeId}/withdraw`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),
  getCauseHistory: (causeId: string) =>
    request<CauseChangeHistoryEntry[]>(`/api/causes/${causeId}/history`),
  getContributions: () => request<LedgerEntry[]>("/api/contributions"),
  makeVoluntaryContribution: (
    causeId: string,
    payload: {
      amount: number;
      donorName?: string;
      donorEmail?: string;
      eventId?: string;
      paymentMethod?: "upi" | "credit_card" | "debit_card" | "net_banking" | "digital_wallet";
      paymentAmount?: number;
      idempotencyKey?: string;
      simulatedOutcome?: "successful" | "failed" | "cancelled";
    }
  ) =>
    request<LedgerEntry>(`/api/causes/${causeId}/contribute`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Notifications
  getNotifications: () =>
    request<PlatformNotification[]>("/api/notifications"),
  markNotificationRead: (id: string) =>
    request<{ status: string; id: string; read: boolean }>(`/api/notifications/${id}/read`, {
      method: "PATCH",
    }),
  markAllNotificationsRead: (role?: string) =>
    request<{ status: string; message: string }>(role ? `/api/notifications/mark-all-read?role=${role}` : "/api/notifications/mark-all-read", {
      method: "POST",
    }),

  // Health & System Diagnostics
  checkHealth: () => request<{ status: string }>("/health"),
  getEventStats: () => request<{
    status: string;
    kafka_connected: boolean;
    broker: string;
    topic: string;
    outbox: any;
    consumers: any;
  }>("/api/events/stats"),
  getAdminOutboxStats: () => request<any>("/api/events/outbox/stats"),
  getDeadLetterEvents: (limit: number = 50) => request<any[]>(`/api/events/outbox/dead-letter?limit=${limit}`),
  redriveOutboxEvent: (eventId: string, reason?: string) =>
    request<any>(`/api/events/outbox/${eventId}/redrive`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),
  getVenueCacheStats: () => request<{
    redis_connected: boolean;
    namespace: string;
    generation: number;
    cached_keys: number;
    hits: number;
    misses: number;
    hit_rate: string;
  }>("/api/venues/cache/stats"),

  // AI Command Centre
  executeAiCommand: (payload: {
    user_id: string;
    message: string;
    session_id?: string;
  }) =>
    request<AiCommandResponse>("/api/ai/command", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // User Settings & Profile
  getUserSettings: () => request<import("@/types").UserSettings>("/api/users/me/settings"),
  updateUserSettings: (settings: Partial<import("@/types").UserSettings>) =>
    request<import("@/types").UserSettings>("/api/users/me/settings", {
      method: "PUT",
      body: JSON.stringify(settings),
    }),
  updateUserProfile: (profile: { name?: string; bio?: string; avatar_url?: string }) =>
    request<User>("/api/users/me/profile", {
      method: "PUT",
      body: JSON.stringify(profile),
    }),
  changePassword: (payload: { current_password: string; new_password: string }) =>
    request<{ status: string; message: string }>("/api/users/me/change-password", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Calendar & Reminders
  getReminders: () =>
    request<{ reminders: import("@/types").ReminderItem[]; total: number }>("/api/users/me/reminders"),
  getCalendarExportUrl: () => `${API_BASE_URL}/api/users/me/calendar.ics`,

  // External Auth & Phone
  getOAuthProviders: () =>
    request<import("@/types").OAuthProvidersStatus>("/api/auth/oauth/providers"),
  sendPhoneOtp: (phone: string) =>
    request<{ status: string; phone: string; message: string; testOtp: string }>("/api/auth/phone/send-otp", {
      method: "POST",
      body: JSON.stringify({ phone }),
    }),
  verifyPhoneOtp: (payload: { phone: string; code: string; role?: string; name?: string }) =>
    request<{ token: string; user: User }>("/api/auth/phone/verify-otp", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Digital Passes & QR Verification
  getPassForBooking: (bookingId: string) =>
    request<any>(`/api/passes/booking/${bookingId}`),
  getMyPasses: () =>
    request<import("@/types").DigitalPassItem[]>("/api/passes/my-passes"),
  verifyPassToken: (token: string) =>
    request<{ valid: boolean; status: string; message: string; passDetails?: any }>(`/api/passes/verify/${encodeURIComponent(token)}`),
  checkInPass: (token: string, deviceInfo?: string) =>
    request<{ status: string; message: string; passDetails: any }>("/api/passes/check-in", {
      method: "POST",
      body: JSON.stringify({ token, device_info: deviceInfo || "web-scanner" }),
    }),
  getCheckinAudits: () =>
    request<any[]>("/api/passes/audit/check-ins"),

  // Reminders Management
  getUserReminders: () =>
    request<{ pending: any[]; completed: any[]; missed: any[]; total: number; timezone: string }>("/api/reminders"),
  createReminder: (payload: { title: string; target_date: string; target_time?: string; venue?: string; category?: string; advance_hours?: number }) =>
    request<any>("/api/reminders", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  rescheduleReminder: (reminderId: string, newDate: string, newTime?: string) =>
    request<{ status: string; message: string }>(`/api/reminders/${reminderId}/reschedule`, {
      method: "PATCH",
      body: JSON.stringify({ new_date: newDate, new_time: newTime || "19:00" }),
    }),
  updateReminderStatus: (reminderId: string, status: "pending" | "completed" | "cancelled") =>
    request<{ status: string; message: string }>(`/api/reminders/${reminderId}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    }),
  deleteReminder: (reminderId: string) =>
    request<{ status: string; message: string }>(`/api/reminders/${reminderId}`, {
      method: "DELETE",
    }),

  // Financial Settlements & Ledger
  previewAllocation: (
    grossAmount: number,
    perfPct?: number,
    causePct?: number,
    venuePct?: number,
    refundsAndDeductions?: number
  ) =>
    request<{ status: string; allocation: any; disclaimer: string }>("/api/settlements/calculate-preview", {
      method: "POST",
      body: JSON.stringify({
        gross_amount: grossAmount,
        refunds_and_deductions: refundsAndDeductions ?? 0.0,
        cause_pct: causePct ?? 70.0,
        performer_pct: perfPct ?? 15.0,
        venue_pct: venuePct ?? 15.0,
        platform_pct: 0.0,
      }),
    }),
  listSettlements: (status?: string) =>
    request<any[]>(status ? `/api/settlements?status=${status}` : "/api/settlements"),
  getSettlement: (settlementId: string) =>
    request<{ settlement: any; reconciliation: any }>(`/api/settlements/${settlementId}`),
  executeSettlement: (settlementId: string) =>
    request<{ status: string; message: string; settlement: any; reconciliation: any }>(`/api/settlements/${settlementId}/execute`, {
      method: "POST",
    }),
  auditSettlement: (settlementId: string) =>
    request<any>(`/api/settlements/${settlementId}/reconciliation`),
  getSettlementFormulaAudit: () =>
    request<any>("/api/settlements/audit/formula-impact"),

  // Municipal Benefit Intimation Documents (Structured Lifecycle)
  listMunicipalIntimations: () =>
    request<import("@/types").MunicipalIntimationDocument[]>("/api/civic/intimation-letters"),
  getMunicipalIntimation: (docId: string) =>
    request<import("@/types").MunicipalIntimationDocument>(`/api/civic/intimation-letters/${docId}`),
  generateMunicipalIntimation: (payload: {
    causeId?: string;
    eventId?: string;
    venueId?: string;
    eventDate?: string;
    expectedAttendance?: number;
    attendanceMode?: "seated" | "standing" | "mixed";
    seatedAttendance?: number;
    standingAttendance?: number;
    mixedCapacityLimit?: number;
    recipient?: { authorityName?: string; department?: string; address?: string };
    useGemini?: boolean;
  }) =>
    request<import("@/types").MunicipalIntimationDocument>("/api/civic/intimation-letters/generate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateMunicipalIntimation: (
    docId: string,
    payload: {
      renderedText?: string;
      recipient?: { authorityName?: string; department?: string; address?: string };
      expectedAttendance?: number;
      attendanceMode?: "seated" | "standing" | "mixed";
      seatedAttendance?: number;
      standingAttendance?: number;
      mixedCapacityLimit?: number;
      eventDate?: string;
      reason?: string;
    }
  ) =>
    request<import("@/types").MunicipalIntimationDocument>(`/api/civic/intimation-letters/${docId}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  transitionMunicipalIntimationStatus: (
    docId: string,
    status: import("@/types").MunicipalDocumentStatus,
    note?: string
  ) =>
    request<import("@/types").MunicipalIntimationDocument>(`/api/civic/intimation-letters/${docId}/status`, {
      method: "POST",
      body: JSON.stringify({ status, note }),
    }),

  // AI Performance & Streaming
  getAiPerformanceMetrics: () =>
    request<any>("/api/ai/performance-metrics"),

  // Unified Context Gateway (UCG) & Native Device Productivity
  getUcgDevices: () => request<any[]>("/api/ucg/devices"),
  requestDevicePairing: (deviceName: string, platform: string = "darwin") =>
    request<{ pairing_code: string; expires_at: string; expires_in_seconds: number; instruction: string }>(
      "/api/ucg/pair/request",
      {
        method: "POST",
        body: JSON.stringify({ device_name: deviceName, platform }),
      }
    ),
  revokeUcgDevice: (deviceId: string) =>
    request<{ status: string; message: string }>(`/api/ucg/devices/${deviceId}`, {
      method: "DELETE",
    }),
  getDeviceCapabilities: (deviceId: string) =>
    request<any>(`/api/ucg/devices/${deviceId}/capabilities`),
  previewBookingSync: (bookingId: string, leadTimeHours: number = 2, deviceId?: string) =>
    request<any>("/api/ucg/productivity/preview", {
      method: "POST",
      body: JSON.stringify({
        booking_id: bookingId,
        lead_time_hours: leadTimeHours,
        device_id: deviceId,
      }),
    }),
  executeBookingSync: (approvalToken: string, idempotencyKey: string, deviceId?: string) =>
    request<any>("/api/ucg/productivity/execute", {
      method: "POST",
      body: JSON.stringify({
        approval_token: approvalToken,
        idempotency_key: idempotencyKey,
        device_id: deviceId,
      }),
    }),
  getUcgAuditLedger: (limit: number = 50, adapter?: string) =>
    request<any[]>(adapter ? `/api/ucg/audit?limit=${limit}&adapter=${adapter}` : `/api/ucg/audit?limit=${limit}`),

  // Event Mutations & Change History
  updateEvent: (eventId: string, data: EventUpdatePayload) =>
    request<PerformanceEvent>(`/api/events/${eventId}`, {
      method: "PUT",
      body: JSON.stringify(data),
    }),
  applyStandardAllocation: (eventId: string) =>
    request<PerformanceEvent>(`/api/events/${eventId}/apply-standard-allocation`, {
      method: "POST",
    }),
  getEventHistory: (eventId: string) =>
    request<EventChangeHistoryItem[]>(`/api/events/${eventId}/history`),
  cancelEvent: (eventId: string, reason?: string) =>
    request<PerformanceEvent>(`/api/events/${eventId}/cancel`, {
      method: "POST",
      body: JSON.stringify({ reason: reason || "Cancelled by organiser" }),
    }),
  updateVenue: (venueId: string, data: VenueUpdatePayload) =>
    request<{ status: string; message: string; venue: StageVenue }>(`/api/venues/${venueId}`, {
      method: "PUT",
      body: JSON.stringify(data),
    }),

  // Help & FAQ Centre & Grounded Help Agent
  getFaqs: (query?: string, category?: string, role?: string) => {
    const params = new URLSearchParams();
    if (query) params.append("query", query);
    if (category) params.append("category", category);
    if (role) params.append("role", role);
    const qs = params.toString();
    return request<FaqItem[]>(qs ? `/api/help/faqs?${qs}` : "/api/help/faqs");
  },
  askHelpAgent: (question: string, role?: string) =>
    request<HelpAgentResponse>("/api/help/ask", {
      method: "POST",
      body: JSON.stringify({ question, role }),
    }),
};
