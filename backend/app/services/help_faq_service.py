"""STAGE Platform — Verified Help & FAQ Knowledge Base and Grounded Help Agent.

Provides curated, role-scoped FAQs across all 17 platform operational categories
and a grounded Help Agent that never invents non-existent APIs, buttons, or routes.
"""

import re
from typing import List, Dict, Any, Optional

VERIFIED_FAQS: List[Dict[str, Any]] = [
    # 1. Getting Started
    {
        "id": "faq-gs-01",
        "category": "Getting Started",
        "roles": ["all"],
        "question": "What is STAGE and how does the multi-role platform work?",
        "answer": "STAGE is a live performance and social impact platform connecting Organisers, Performing Artists, Stage Venue Providers, and Audiences. Every live performance directly links ticket proceeds or community donations to transparent grassroots cause campaigns.",
        "steps": [
            "Log in from the homepage using your designated role persona or register a new profile.",
            "Access your role-specific dashboard via 'Enter Platform' on the homepage or the account menu.",
            "Explore showcases, submit pitches, list performance spaces, or book verified digital passes."
        ],
        "links": [{"label": "STAGE Homepage", "url": "/"}, {"label": "Login Page", "url": "/login"}],
    },
    {
        "id": "faq-gs-02",
        "category": "Getting Started",
        "roles": ["all"],
        "question": "What are the three distinct event models on STAGE?",
        "answer": "STAGE enforces three canonical event models: Model 1 (Commercial / Cause-Linked) with paid passes and verified cause/performer/venue revenue allocations; Model 2 (Open Talent) with free audience RSVPs and open stage opportunities; and Model 3 (Civic / Cause-Driven) with free public admission and optional 100% voluntary cause contributions.",
        "steps": [
            "Model 1: Established performers, paid digital pass ticketing, strict allocation rules totaling 100%.",
            "Model 2: Grassroots open talent showcases, free audience reservations, venue provider host approvals.",
            "Model 3: Civic and NGO-led performances, free entry, voluntary donations going 100% to verified causes."
        ],
        "links": [{"label": "Discover Showcases", "url": "/dashboard/audience"}],
    },

    # 2. Account and Authentication
    {
        "id": "faq-auth-01",
        "category": "Account and Authentication",
        "roles": ["all"],
        "question": "How do I switch roles or manage my account profile?",
        "answer": "Click your circular avatar at the top right of the navigation bar to open the account menu. From there you can enter your role workspace, view Profile details, open Settings, or log out.",
        "steps": [
            "Click on your profile avatar in the top right corner of the navigation bar.",
            "Click 'Enter [Role] Workspace' to navigate to your active role dashboard.",
            "To switch personas in Demo Mode, select the desired role card on the Login screen."
        ],
        "links": [{"label": "Account Settings", "url": "/dashboard/audience"}],
    },
    {
        "id": "faq-auth-02",
        "category": "Account and Authentication",
        "roles": ["all"],
        "question": "Where does the platform redirect after successful login?",
        "answer": "In accordance with STAGE UI-07 design, logging in always lands all users on the common public STAGE homepage ('/'), preserving the authenticated Bearer token and role state. From the homepage, clicking 'Enter Platform' or the account dropdown navigates to your specific role workspace.",
        "steps": [
            "Sign in with your credentials at /login.",
            "You will arrive on the public homepage with full authenticated status displayed in the navbar.",
            "Click 'Enter Platform' in the hero header to enter your workspace."
        ],
        "links": [{"label": "Login Screen", "url": "/login"}],
    },

    # 3. Organiser Workflows
    {
        "id": "faq-org-01",
        "category": "Organiser Workflows",
        "roles": ["organiser", "admin"],
        "question": "How do I launch a new performance event as an Organiser?",
        "answer": "Organisers can launch showcases across Model 1, Model 2, and Model 3 from the Organiser Dashboard using the 'Launch Event' button.",
        "steps": [
            "Navigate to the Organiser Dashboard (/dashboard/organiser).",
            "Click the terracotta 'Launch Event' button in the top action bar.",
            "Select the Event Model (Model 1, Model 2, or Model 3).",
            "For Model 1, configure the mandatory cause (strictly > performer & venue), performer, and venue percentages totaling exactly 100%.",
            "Submit the form to publish the showcase immediately to the live public catalog."
        ],
        "links": [{"label": "Organiser Dashboard", "url": "/dashboard/organiser"}],
    },
    {
        "id": "faq-org-02",
        "category": "Organiser Workflows",
        "roles": ["organiser", "admin"],
        "question": "How do I review and approve performer collaboration pitches?",
        "answer": "In the Organiser Dashboard, switch to the 'Pitches & Proposals' tab. You can inspect performer technical riders, and click Approve, Request Changes, or Decline.",
        "steps": [
            "Open /dashboard/organiser and select the 'Pitches & Proposals' tab.",
            "Review the performer name, art form, requested date, budget, and description.",
            "Click 'View Details' for the full history and technical rider.",
            "Click 'Approve' to confirm participation or 'Request Changes' to send rider feedback."
        ],
        "links": [{"label": "Pitches Tab", "url": "/dashboard/organiser"}],
    },

    # 4. Performer Workflows
    {
        "id": "faq-perf-01",
        "category": "Performer Workflows",
        "roles": ["performer", "admin"],
        "question": "How do I pitch my performance rider to a venue stage?",
        "answer": "Navigate to the Performer Dashboard (/dashboard/performer) and open the 'Pitch Opportunities' tab, or click 'Pitch New Stage' in the header. Select an available venue, specify your art form, date, technical rider, expected audience, and budget, then submit.",
        "steps": [
            "Go to /dashboard/performer and click 'Pitch Opportunities'.",
            "Click 'Pitch Rider' on your preferred venue card.",
            "Enter performance details, date, acoustic requirements, and budget.",
            "Submit to send the pitch directly to the venue host for review."
        ],
        "links": [{"label": "Performer Dashboard", "url": "/dashboard/performer"}],
    },
    {
        "id": "faq-perf-02",
        "category": "Performer Workflows",
        "roles": ["performer", "admin"],
        "question": "Can I edit, withdraw, or duplicate a submitted pitch?",
        "answer": "Yes. In the 'My Pitches' tab on /dashboard/performer, pending or returned pitches can be edited using 'Edit Pitch' or withdrawn via 'Withdraw'. If a pitch is declined or withdrawn, you can click 'Duplicate Pitch' to prefill a new pitch form.",
        "steps": [
            "Go to /dashboard/performer -> 'My Pitches'.",
            "Filter by Pending or Changes Requested.",
            "Click 'Edit Pitch' to update technical rider notes or dates.",
            "Click 'Withdraw' to retract an active submission."
        ],
        "links": [{"label": "My Pitches", "url": "/dashboard/performer"}],
    },

    # 5. Venue Provider Workflows
    {
        "id": "faq-prov-01",
        "category": "Venue Provider Workflows",
        "roles": ["provider", "admin"],
        "question": "How do I review and clear technical sound checks for incoming stage requests?",
        "answer": "In the Venue Provider Dashboard (/dashboard/provider), navigate to the 'Incoming Stage Requests' tab. Inspect the performer rider and click Approve, Request Changes, or Decline.",
        "steps": [
            "Open /dashboard/provider -> 'Incoming Stage Requests'.",
            "Filter by 'Pending' to see proposals awaiting host review.",
            "Click 'Request Changes' if you need the artist to adjust their call time or audio rider.",
            "Click 'Approve' to confirm the stage booking and schedule the performance."
        ],
        "links": [{"label": "Provider Dashboard", "url": "/dashboard/provider"}],
    },
    {
        "id": "faq-prov-02",
        "category": "Venue Provider Workflows",
        "roles": ["provider", "admin"],
        "question": "How do I list a new acoustic performance space?",
        "answer": "Click 'Add New Venue' on the Venue Provider Dashboard. Provide space dimensions, seated and standing capacities, acoustic amenities, availability notice, and host terms.",
        "steps": [
            "Go to /dashboard/provider.",
            "Click 'Add New Venue' in the top action area.",
            "Complete address, capacities, sound system amenities, and host terms.",
            "Save to immediately list the stage for performer discovery."
        ],
        "links": [{"label": "Manage Venues", "url": "/dashboard/provider"}],
    },

    # 6. Audience Workflows
    {
        "id": "faq-aud-01",
        "category": "Audience Workflows",
        "roles": ["audience", "all"],
        "question": "How do I book a digital pass for a live performance?",
        "answer": "In the Audience Dashboard (/dashboard/audience) under 'Discover Events', find any showcase with available seats and click 'Book Seat'. For Model 1 events, complete dynamic attendee details, order summary, simulated payment selection, and receive your verified digital pass.",
        "steps": [
            "Navigate to /dashboard/audience -> 'Discover Events'.",
            "Filter by Model 1, 2, or 3 or search by performer/genre.",
            "Click 'Book Seat' on the event card.",
            "Enter purchaser and attendee details. Complete simulated payment for Model 1.",
            "Your digital pass with QR verification token will be issued immediately."
        ],
        "links": [{"label": "Discover Events", "url": "/dashboard/audience"}],
    },
    {
        "id": "faq-aud-02",
        "category": "Audience Workflows",
        "roles": ["audience", "all"],
        "question": "Where do I find my individual digital passes versus my booking orders?",
        "answer": "The Audience Dashboard provides separate tabs: 'My Bookings' lists order transactions, while 'My Passes' displays every individual issued pass with its unique verification token, attendee name, and door admission QR code.",
        "steps": [
            "Open /dashboard/audience.",
            "Click 'My Bookings' to view payment totals and order codes.",
            "Click 'My Passes' to access individual cryptographic entry passes."
        ],
        "links": [{"label": "My Passes Tab", "url": "/dashboard/audience"}],
    },

    # 7. Campaigns and Causes
    {
        "id": "faq-camp-01",
        "category": "Campaigns and Causes",
        "roles": ["organiser", "all"],
        "question": "How does campaign funding work on STAGE?",
        "answer": "Causes are grassroots cultural, heritage preservation, and arts therapy non-profits. Live performances pledge ticket percentages directly to active campaign funding pools. Total mobilized funds are deterministically translated into tangible community outcomes.",
        "steps": [
            "Organisers create campaigns on /dashboard/organiser via 'Create Campaign'.",
            "Model 1 performances pledge a verified percentage (e.g. 50-80%) of ticket proceeds.",
            "Track mobilized funds live under 'Active Campaigns'."
        ],
        "links": [{"label": "Campaigns", "url": "/dashboard/organiser"}],
    },

    # 8. Pitch and Launch
    {
        "id": "faq-pl-01",
        "category": "Pitch and Launch",
        "roles": ["performer", "organiser", "provider"],
        "question": "What is the difference between a Pitch and a Launched Event?",
        "answer": "A Pitch is a preliminary proposal between a performer and a venue provider or organiser negotiating dates, technical riders, and budgets. A Launched Event is a confirmed, published performance listed in the public catalog with active seat reservations.",
        "steps": [
            "Performers submit Pitches to venues or organisers.",
            "Once approved by the host, the pitch transitions into a scheduled engagement.",
            "Organisers or venues Launch the showcase, generating a permanent event identity."
        ],
        "links": [{"label": "Pitches", "url": "/dashboard/performer"}],
    },

    # 9. Event Creation and Management
    {
        "id": "faq-ecm-01",
        "category": "Event Creation and Management",
        "roles": ["organiser", "admin"],
        "question": "Can I edit an event after it has been launched?",
        "answer": "Yes. Authorized Organisers and Administrators can edit event schedules, titles, descriptions, venue details, and financial allocations through the 'Edit' action on the event card or details modal. Material and critical changes generate auditable change logs and stakeholder notifications.",
        "steps": [
            "Go to /dashboard/organiser -> 'My Events & Showcases'.",
            "Locate the event card and click 'Edit'.",
            "Modify schedule, venue, capacity, or financial allocations.",
            "Save changes to update all platform listings and alert stakeholders."
        ],
        "links": [{"label": "My Events", "url": "/dashboard/organiser"}],
    },

    # 10. Bookings and Digital Passes
    {
        "id": "faq-bdp-01",
        "category": "Bookings and Digital Passes",
        "roles": ["audience", "all"],
        "question": "How are digital passes verified at venue doors?",
        "answer": "Every pass contains a unique cryptographic verification token (e.g. stg_tok_...) and dynamic QR code. Scanners at venue doors call /api/passes/verify to admit the guest and prevent duplicate entry.",
        "steps": [
            "Open your pass from /dashboard/audience -> 'My Passes'.",
            "Present the QR code or verification link to the venue door steward.",
            "Once scanned, the pass status updates to 'used' and appears in 'Attended Events'."
        ],
        "links": [{"label": "Verify Pass Page", "url": "/verify-pass"}],
    },

    # 11. Payments and Refunds
    {
        "id": "faq-pay-01",
        "category": "Payments and Refunds",
        "roles": ["audience", "all"],
        "question": "How does simulated payment work on STAGE?",
        "answer": "STAGE provides a realistic multi-step simulated payment checkout for Model 1 paid events supporting UPI, Credit Card, Debit Card, Net Banking, and Digital Wallet. No real financial charges occur in demonstration mode.",
        "steps": [
            "Select 1 or more passes in the booking modal.",
            "Review the Order Summary breakdown.",
            "Select your preferred simulated payment method.",
            "Confirm payment to trigger settlement allocation and digital pass issuance."
        ],
        "links": [{"label": "Discover Events", "url": "/dashboard/audience"}],
    },

    # 12. Donations and Contributions
    {
        "id": "faq-don-01",
        "category": "Donations and Contributions",
        "roles": ["audience", "organiser", "all"],
        "question": "How do voluntary contributions work for Model 3 Civic events?",
        "answer": "Model 3 events have completely free public admission. Audience members can optionally make a 100% voluntary donation during RSVP or at the showcase, which flows directly into the verified NGO cause pool with zero platform retention.",
        "steps": [
            "RSVP for any Model 3 Civic/Cause showcase.",
            "Select an optional voluntary donation amount (e.g. ₹200, ₹500).",
            "The donation is logged in the transparent contribution ledger."
        ],
        "links": [{"label": "Contribution History", "url": "/dashboard/audience"}],
    },

    # 13. Settlements and Financial Transparency
    {
        "id": "faq-set-01",
        "category": "Settlements and Financial Transparency",
        "roles": ["organiser", "admin"],
        "question": "What is the default Model 1 70/15/15 allocation rule on STAGE?",
        "answer": "Default Model 1 fundraising events allocate 100% of net distributable revenue (after applicable refunds and approved deductions) as follows: 70% to the verified Cause / Public Benefit pool, 15% to the Performer, and 15% to the Venue Provider, with zero hidden platform allocation or statutory reserve.",
        "steps": [
            "Inspect the settlement ledger on /dashboard/organiser.",
            "Click any transaction entry to inspect its authoritative allocation and proof."
        ],
        "links": [{"label": "Settlement Ledger", "url": "/dashboard/organiser"}],
    },

    # 14. Notifications
    {
        "id": "faq-notif-01",
        "category": "Notifications",
        "roles": ["all"],
        "question": "When do I receive notifications about event changes?",
        "answer": "STAGE notifies confirmed performers, host venue providers, and booked audience members whenever a showcase undergoes Critical (date, time, venue, cancellation) or Material (pricing, capacity) changes via the transactional outbox pipeline.",
        "steps": [
            "Check notifications in your workspace header or Settings.",
            "Click on any update notification to inspect the changed details."
        ],
        "links": [{"label": "Settings Notifications", "url": "/dashboard/audience"}],
    },

    # 15. Connected Devices and Local Integrations
    {
        "id": "faq-dev-01",
        "category": "Connected Devices and Local Integrations",
        "roles": ["all"],
        "question": "What is the STAGE Unified Context Gateway (UCG)?",
        "answer": "The Unified Context Gateway connects local physical hardware (desktop daemons, door scanner tablets, and audio rigs) with the platform using cryptographically verified pairing codes and explicit permission boundaries.",
        "steps": [
            "Open Settings -> Devices tab.",
            "Enter a pairing code from your local STAGE companion application.",
            "Authorize read or mutation permissions with replay-protected tokens."
        ],
        "links": [{"label": "Settings Devices", "url": "/dashboard/audience"}],
    },

    # 16. AI Assistant and CivicAssist
    {
        "id": "faq-ai-01",
        "category": "AI Assistant and CivicAssist",
        "roles": ["all"],
        "question": "What are the built-in AI Copilots in STAGE?",
        "answer": "STAGE includes role-specific AI Copilots: StageMatch for acoustic venue recommendations, CivicAssist for municipal curfew and decibel regulations, and ImpactFlow for deterministic social impact outcome formulas.",
        "steps": [
            "Performers can use the Copilot to match venues and check riders.",
            "Organisers can generate campaign drafts with CivicAssist.",
            "Providers can use Decision Support for compatibility scoring."
        ],
        "links": [{"label": "Performer Copilot", "url": "/dashboard/performer"}],
    },

    # 17. Troubleshooting
    {
        "id": "faq-tb-01",
        "category": "Troubleshooting",
        "roles": ["all"],
        "question": "What should I do if my digital pass does not show up after booking?",
        "answer": "First, check the 'My Passes' tab in the Audience Dashboard (/dashboard/audience). If newly booked, refresh your browser. All issued passes are backed by durable digital_passes records.",
        "steps": [
            "Navigate to /dashboard/audience -> 'My Passes'.",
            "Verify your order reference code in 'My Bookings'.",
            "If offline, digital passes load from cached local store state automatically."
        ],
        "links": [{"label": "My Passes", "url": "/dashboard/audience"}],
    },
]

def search_faqs(query: Optional[str] = None, category: Optional[str] = None, role: Optional[str] = None) -> List[Dict[str, Any]]:
    """Search and filter curated FAQs."""
    results = VERIFIED_FAQS

    if role and role != "all":
        results = [
            f for f in results
            if "all" in f["roles"] or role in f["roles"]
        ]

    if category and category != "All":
        results = [
            f for f in results
            if f["category"].lower() == category.lower()
        ]

    if query and query.strip():
        q_tokens = re.findall(r"\w+", query.lower())
        scored = []
        for f in results:
            text = f"{f['question']} {f['answer']} {f['category']} {' '.join(f['steps'])}".lower()
            score = sum(1 for token in q_tokens if token in text)
            if score > 0:
                scored.append((score, f))
        scored.sort(key=lambda x: x[0], reverse=True)
        results = [s[1] for s in scored]

    return results

def ask_help_agent(question: str, role: Optional[str] = None) -> Dict[str, Any]:
    """FAQ-first Help Agent with grounded STAGE platform knowledge."""
    q_clean = question.strip()
    if not q_clean:
        return {
            "source": "faq",
            "matched_faq_id": None,
            "answer": "Please ask a question about STAGE workflows, event models, passes, or settings.",
            "steps": [],
            "links": [],
        }

    # 1. Search curated FAQs first
    matches = search_faqs(query=q_clean, role=role)
    if matches:
        top_match = matches[0]
        return {
            "source": "verified_faq",
            "matched_faq_id": top_match["id"],
            "question": top_match["question"],
            "answer": top_match["answer"],
            "steps": top_match["steps"],
            "links": top_match["links"],
            "category": top_match["category"],
        }

    # 2. Grounded agent fallback based on verified platform architecture
    q_lower = q_clean.lower()
    user_role = role or "audience"

    # Contextual routing based on verified domain concepts
    if "pass" in q_lower or "qr" in q_lower or "ticket" in q_lower:
        return {
            "source": "help_agent",
            "answer": "Digital passes on STAGE are cryptographically signed entry tokens issued per attendee upon booking. Each pass has an independent QR code scanned at the door.",
            "steps": [
                "View all issued passes on the Audience Dashboard under 'My Passes' (/dashboard/audience).",
                "Present the dynamic QR code at the door for check-in verification.",
                "Verified admissions appear under the 'Attended Events' tab."
            ],
            "links": [{"label": "My Passes", "url": "/dashboard/audience"}, {"label": "Verify Pass", "url": "/verify-pass"}],
            "grounding_status": "grounded_in_stage_architecture",
        }

    if "model" in q_lower or "allocation" in q_lower or "70/20/10" in q_lower or "70/15/15" in q_lower:
        return {
            "source": "help_agent",
            "answer": "STAGE operates three distinct event models: Model 1 (Commercial/Cause-Linked, paid passes, default 70% cause / 15% performer / 15% venue provider on net distributable revenue), Model 2 (Open Talent, free audience RSVP), and Model 3 (Civic/Cause-Driven, free public entry with optional 100% voluntary donations).",
            "steps": [
                "Organisers can launch showcases on /dashboard/organiser.",
                "Model 1 enforces 100% allocation of net distributable revenue with cause predominance (default 70/15/15).",
                "Audience members can explore all models on /dashboard/audience."
            ],
            "links": [{"label": "Organiser Showcases", "url": "/dashboard/organiser"}],
            "grounding_status": "grounded_in_stage_architecture",
        }

    if "pitch" in q_lower or "rider" in q_lower or "sound check" in q_lower:
        return {
            "source": "help_agent",
            "answer": "A Pitch represents an artist's proposed acoustic rider and performance terms submitted to a venue provider or organiser before an event is confirmed and launched.",
            "steps": [
                "Performers submit pitches via /dashboard/performer -> 'Pitch Opportunities'.",
                "Venue providers review and approve pitches on /dashboard/provider -> 'Incoming Stage Requests'.",
                "Organisers review collaboration proposals on /dashboard/organiser -> 'Pitches & Proposals'."
            ],
            "links": [{"label": "Performer Pitches", "url": "/dashboard/performer"}, {"label": "Provider Requests", "url": "/dashboard/provider"}],
            "grounding_status": "grounded_in_stage_architecture",
        }

    # Default grounded guidance
    return {
        "source": "help_agent",
        "answer": f"STAGE provides dedicated multi-role workflows tailored for {user_role.capitalize()}s. You can access your workspace from the top-right account menu, manage settings, or review verified FAQs.",
        "steps": [
            "Use the top navigation bar to search showcases (⌘K) or switch views.",
            "Access role-specific features from your dashboard (/dashboard/audience, /dashboard/performer, /dashboard/provider, or /dashboard/organiser).",
            "Browse the curated FAQ tabs above for detailed instructions."
        ],
        "links": [{"label": "Home", "url": "/"}, {"label": "Help & FAQ", "url": "/help"}],
        "grounding_status": "grounded_in_stage_architecture",
    }
