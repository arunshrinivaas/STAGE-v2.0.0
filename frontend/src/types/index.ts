export type ArtCategory =
  | "All"
  | "Music"
  | "Dance"
  | "Theatre"
  | "Spoken Word"
  | "Street Performance";

export type RoleType = "performer" | "provider" | "audience" | "organiser";
export type UserRole = RoleType | "admin";

export interface User {
  id: string;
  name: string;
  email: string;
  role: UserRole;
  handle?: string;
  avatarUrl?: string;
  bio?: string;
  createdAt?: string;
}

export interface RequestStatusHistoryEntry {
  timestamp: string;
  action: string;
  fromStatus?: string;
  toStatus: string;
  actorRole: string;
  actorName?: string;
  note?: string;
}

export interface PerformanceEvent {
  id: string;
  title: string;
  performer: {
    name: string;
    handle: string;
    avatarUrl: string;
    bio: string;
  };
  artForm: Exclude<ArtCategory, "All">;
  subGenre: string;
  date: string;
  time: string;
  dateTimeISO: string;
  location: {
    venueName: string;
    neighborhood: string;
    city: string;
    isIndoor: boolean;
  };
  seats: {
    total: number;
    available: number;
    priceLabel: string;
    status: "available" | "limited" | "sold_out" | "cancelled" | string;
  };
  imageUrl: string;
  description: string;
  linkedCause?: {
    id: string;
    name: string;
    percentageContribution: number;
  };
  isDemonstration: boolean;
  status?: "scheduled" | "cancelled" | "completed" | string;
  seatStatus?: "available" | "limited" | "sold_out" | "cancelled" | string;
  seat_status?: "available" | "limited" | "sold_out" | "cancelled" | string;
  featured?: boolean;
  eventModel?: "model_1_commercial" | "model_2_open_talent" | "model_3_cause_driven";
  event_model?: "model_1_commercial" | "model_2_open_talent" | "model_3_cause_driven";
  ticketingType?: "paid_pass" | "free_rsvp" | "open_walkin";
  ticketing_type?: "paid_pass" | "free_rsvp" | "open_walkin";
  allocationSummary?: string;
  allocation_summary?: string;
  verificationTier?: string;
  verification_tier?: string;
  causePercentage?: number;
  cause_percentage?: number;
  performerPercentage?: number;
  performer_percentage?: number;
  venuePercentage?: number;
  venue_percentage?: number;
  allocationComplete?: boolean;
  allocation_complete?: boolean;
  revenueBase?: string;
  revenue_base?: string;
  allocationSource?: string;
  isLegacyAllocation?: boolean;
  attendanceMode?: "seated" | "standing" | "mixed";
  seatedAttendance?: number;
  standingAttendance?: number;
  mixedCapacityLimit?: number;
}

export interface StageVenue {
  id: string;
  name: string;
  venueType: string;
  location: {
    address: string;
    neighborhood: string;
    city: string;
  };
  capacity: {
    seated: number;
    standing: number;
    formatted: string;
  };
  suitableCategories: Array<Exclude<ArtCategory, "All">>;
  amenities: string[];
  availabilityNotice: string;
  availabilityStatus: "open_slots" | "curated_application" | "weekend_only";
  host: {
    name: string;
    role: string;
    policy: string;
  };
  imageUrl: string;
  isDemonstration: boolean;
}

export interface SocialCause {
  id: string;
  title: string;
  tagline: string;
  description: string;
  targetAmount: number;
  currentAmount: number;
  currency: string;
  linkedPerformancesCount: number;
  organizer: {
    name: string;
    type: string;
    verified: boolean;
  };
  focusArea: string;
  imageUrl: string;
  isDemonstration: boolean;
  organizer_id?: string;
  organizerId?: string;
  status?: "active" | "paused" | "withdrawn" | string;
  updatedAt?: string;
  pausedAt?: string;
  withdrawnAt?: string;
  statusReason?: string;
}

export interface TalentApplication {
  id: string;
  eventId: string;
  eventTitle?: string;
  performerId: string;
  performerName: string;
  performerHandle?: string;
  artForm: string;
  sampleWorkUrl?: string;
  statement?: string;
  technicalRequirements?: string;
  status: "submitted" | "under_review" | "accepted" | "rejected" | "withdrawn" | string;
  statusReason?: string;
  appliedAt: string;
  updatedAt?: string;
  withdrawnAt?: string;
}

export interface CauseChangeHistoryEntry {
  id: string;
  causeId: string;
  actorId: string;
  actorName?: string;
  actorRole: string;
  changeType: string;
  changedFields: string[];
  previousValues: Record<string, any>;
  newValues: Record<string, any>;
  reason?: string;
  createdAt: string;
}

export interface PerformanceRequest {
  id: string;
  performerId: string;
  performerName: string;
  performerHandle: string;
  title: string;
  artForm: Exclude<ArtCategory, "All">;
  preferredLocation: string;
  venueId?: string;
  venueName?: string;
  date: string;
  time?: string;
  expectedAudienceSize: number;
  budget: number;
  currency: string;
  description: string;
  status: "pending" | "approved" | "rejected" | "returned" | "withdrawn";
  createdAt: string;
  reviewNote?: string;
  technicalRider?: string;
  durationMinutes?: number;
  notes?: string;
  updatedAt?: string;
  statusHistory?: RequestStatusHistoryEntry[];
  withdrawnAt?: string;
  withdrawalReason?: string;
}

export interface AudienceBooking {
  id: string;
  bookingCode: string;
  eventId: string;
  eventTitle: string;
  eventArtForm: string;
  eventDate: string;
  eventTime: string;
  venueName: string;
  city: string;
  ticketCount: number;
  totalPaid: number;
  currency: string;
  attendeeName: string;
  attendeeEmail: string;
  purchaserPhone?: string;
  attendees?: Array<{ fullName: string; age: number }>;
  linkedCauseName?: string;
  causeContributionAmount?: number;
  bookedAt: string;
  qrCodePlaceholder: string;
  status: "confirmed" | "attended" | "cancelled";
  bookingType?: "paid_pass" | "free_rsvp" | "open_walkin";
  isSimulated?: boolean;
  paymentStatus?: string;
  paymentMethod?: string;
  transactionRef?: string;
  cancelledAt?: string;
  cancellationReason?: string;
  refundStatus?: "pending" | "completed" | "failed" | "not_applicable" | "none" | string;
  refundAmount?: number;
}

export interface DigitalPassItem {
  id?: string;
  passId: string;
  bookingId: string;
  eventId: string;
  bookingCode: string;
  verificationToken: string;
  verificationUrl: string;
  status: "valid" | "used" | "cancelled" | "revoked";
  issuedAt: string;
  usedAt?: string | null;
  ticketCount: number;
  totalPaid: number;
  attendeeName: string;
  attendeeEmail: string;
  linkedCauseName?: string;
  causeContributionAmount?: number;
  bookedAt: string;
  eventTitle: string;
  eventDate: string;
  eventTime: string;
  venueName: string;
  city: string;
  imageUrl?: string;
  artForm?: string;
  subGenre?: string;
  eventModel?: string;
  ticketingType?: string;
}

export interface PlatformNotification {
  id: string;
  role: RoleType;
  title: string;
  message: string;
  timestamp: string;
  read: boolean;
  type: "request" | "approval" | "booking" | "cause" | "system";
}

export interface LedgerEntry {
  id: string;
  causeId: string;
  causeTitle: string;
  eventId: string;
  eventTitle: string;
  performerName: string;
  venueName: string;
  date: string;
  ticketsSold: number;
  grossProceeds: number;
  pledgedPercentage: number;
  impactAmount: number;
  currency: string;
  isSimulated?: boolean;
  campaignEligibility?: string;
  paymentStatus?: string;
  settlementStatus?: string;
  verificationStatus?: string;
  contributionType?: string;
  paymentMethod?: string;
  transactionRef?: string;
}

export interface AgentExecutionEvent {
  agent_name: string;
  event_type: string;
  tool_name?: string | null;
  tool_input?: Record<string, unknown> | null;
  tool_output?: unknown;
  message?: string | null;
  timestamp: number;
}

export interface AiCommandResponse {
  session_id: string;
  final_response: string;
  selected_specialist_agents: string[];
  execution_status: string;
  execution_mode: string;
  agent_execution_events: AgentExecutionEvent[];
  model_used: string;
  created_at: string;
}

export interface UserSettings {
  user_id: string;
  theme: "light" | "dark" | "system";
  layout_density: "comfortable" | "compact";
  email_notifications: boolean;
  booking_confirmations: boolean;
  request_status_updates: boolean;
  cause_updates: boolean;
  ai_recommendations: boolean;
  proactive_ai_assistance: boolean;
  ai_notification_preferences: "all" | "urgent" | "none";
  preferred_recommendation_categories: string[];
  calendar_sync_enabled: boolean;
  calendar_provider: "download_ics" | "google" | "apple";
  reminder_advance_hours: number;
}

export interface ReminderItem {
  id: string;
  title: string;
  date: string;
  time: string;
  venue: string;
  status: string;
  type: string;
  note?: string;
}

export interface OAuthProvidersStatus {
  google: { configured: boolean; clientId: string | null; message: string };
  apple: { configured: boolean; serviceId: string | null; message: string };
  phone: { configured: boolean; gateway: string; testOtp: string; message: string };
}

export interface EventChangeHistoryItem {
  id: string;
  event_id: string;
  actor_id: string;
  actor_name?: string;
  actor_role?: string;
  change_type: "critical" | "material" | "minor";
  summary: string;
  changed_fields?: Record<string, { old: any; new: any }>;
  created_at: string;
}

export interface EventUpdatePayload {
  title?: string;
  description?: string;
  sub_genre?: string;
  date?: string;
  time?: string;
  venue_id?: string;
  venue_name?: string;
  total_seats?: number;
  price_label?: string;
  seat_status?: "available" | "limited" | "sold_out";
  cause_percentage?: number;
  performer_percentage?: number;
  venue_percentage?: number;
  attendance_mode?: "seated" | "standing" | "mixed";
  seated_attendance?: number;
  reason?: string;
  standing_attendance?: number;
  mixed_capacity_limit?: number;
  image_url?: string;
  status?: string;
}

export interface VenueUpdatePayload {
  name?: string;
  venue_type?: string;
  address?: string;
  neighborhood?: string;
  city?: string;
  seated_capacity?: number;
  standing_capacity?: number;
  acoustic_specs?: Record<string, any>;
  pricing?: Record<string, any>;
  status?: string;
}

export interface FaqItem {
  id: string;
  category: string;
  roles: string[];
  question: string;
  answer: string;
  steps?: string[];
  links?: { label: string; url: string }[];
}

export interface HelpAgentResponse {
  source: "verified_faq" | "help_agent";
  matched_faq_id?: string;
  question?: string;
  answer: string;
  steps?: string[];
  links?: { label: string; url: string }[];
  category?: string;
  grounding_status?: string;
}

export type MunicipalDocumentStatus =
  | "Draft"
  | "Reviewed by organiser"
  | "Submitted"
  | "Acknowledged"
  | "Approved"
  | "Rejected";

export interface MunicipalIntimationDocument {
  id: string;
  causeId?: string | null;
  eventId?: string | null;
  venueId?: string | null;
  organiserId: string;
  title: string;
  status: MunicipalDocumentStatus;
  version: number;
  structuredData: Record<string, any>;
  renderedText: string;
  validationReport: {
    submission_ready: boolean;
    missing_fields: string[];
    contradictions: Array<{ code: string; message: string; [key: string]: any }>;
    warnings: string[];
    capacity_valid: boolean;
    recipient_complete: boolean;
    post_generation_validated?: boolean;
    post_generation_errors?: string[];
  };
  ragSources: Array<{
    document_id: string;
    document_title: string;
    issuing_authority?: string;
    section_id?: string;
    heading?: string;
    source_file?: string;
    document_status?: string;
    is_verified_official?: boolean;
    excerpt?: string;
    citation?: string;
    similarity_score?: number;
  }>;
  generationMode: string;
  modelUsed?: string | null;
  reviewedBy?: string | null;
  reviewedAt?: string | null;
  submittedAt?: string | null;
  statusHistory: Array<{
    version: number;
    status: string;
    actor_id?: string;
    actor_name?: string;
    timestamp: string;
    note?: string;
  }>;
  createdAt: string;
  updatedAt: string;
}
