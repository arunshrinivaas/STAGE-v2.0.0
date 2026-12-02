import sqlite3
import os
import sys
from contextlib import contextmanager
from app.config import settings

_PROTECTED_STAGE_DB = os.path.realpath(
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "stage.db")
)


def is_test_execution() -> bool:
    """Detect automated test execution so tests can never fall back to backend/stage.db."""
    if os.environ.get("STAGE_TEST_MODE") == "1":
        return True
    if "pytest" in sys.modules or "unittest" in sys.modules:
        return True
    for arg in sys.argv:
        if os.path.basename(arg).startswith("test_"):
            return True
    return False


def get_db_path() -> str:
    """Returns dynamic database path, honoring runtime DATABASE_PATH and blocking test fallback to stage.db."""
    env_db = (os.environ.get("DATABASE_PATH") or "").strip()
    if is_test_execution():
        if not env_db:
            raise RuntimeError(
                "Test execution requires an explicit isolated DATABASE_PATH; "
                "fallback to backend/stage.db is blocked."
            )
        resolved = os.path.realpath(env_db)
        if resolved == _PROTECTED_STAGE_DB:
            raise RuntimeError(
                f"Blocked: Test execution attempted to connect to the protected original database ({env_db})."
            )
        return env_db
    return env_db or settings.database_path

def get_db_connection():
    db_path = get_db_path()
    db_dir = os.path.dirname(db_path)
    if db_dir and not os.path.exists(db_dir):
        os.makedirs(db_dir, exist_ok=True)

    conn = sqlite3.connect(db_path, timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA busy_timeout = 30000;")
    except Exception:
        pass
    return conn

@contextmanager
def get_db():
    conn = get_db_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def init_db(apply_migrations_flag: bool = True):
    with get_db() as conn:
        cursor = conn.cursor()

        # 1. Users table
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('performer', 'provider', 'audience', 'organiser', 'admin')),
            password_hash TEXT,
            avatar_url TEXT,
            bio TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """)

        # Migration check for existing users table
        try:
            cursor.execute("PRAGMA table_info(users);")
            user_cols = {col["name"] for col in cursor.fetchall()}
            if "password_hash" not in user_cols:
                cursor.execute("ALTER TABLE users ADD COLUMN password_hash TEXT;")
            cursor.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='users';")
            u_sql_row = cursor.fetchone()
            if u_sql_row and "'admin'" not in (u_sql_row["sql"] or ""):
                cursor.execute("PRAGMA foreign_keys = OFF;")
                cursor.execute("""
                CREATE TABLE users_new (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    email TEXT UNIQUE NOT NULL,
                    role TEXT NOT NULL CHECK(role IN ('performer', 'provider', 'audience', 'organiser', 'admin')),
                    password_hash TEXT,
                    avatar_url TEXT,
                    bio TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                """)
                cursor.execute("""
                INSERT INTO users_new (id, name, email, role, password_hash, avatar_url, bio, created_at)
                SELECT id, name, email, role, password_hash, avatar_url, bio, created_at FROM users;
                """)
                cursor.execute("DROP TABLE users;")
                cursor.execute("ALTER TABLE users_new RENAME TO users;")
                cursor.execute("PRAGMA foreign_keys = ON;")
        except Exception:
            pass

        # 1b. User Sessions table
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS user_sessions (
            token TEXT PRIMARY KEY,
            user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            role TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            expires_at TIMESTAMP NOT NULL
        );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_sessions_user_id ON user_sessions(user_id);")

        # 1c. User Settings table
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS user_settings (
            user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            theme TEXT DEFAULT 'system',
            layout_density TEXT DEFAULT 'comfortable',
            email_notifications INTEGER DEFAULT 1,
            booking_confirmations INTEGER DEFAULT 1,
            request_status_updates INTEGER DEFAULT 1,
            cause_updates INTEGER DEFAULT 1,
            ai_recommendations INTEGER DEFAULT 1,
            proactive_ai_assistance INTEGER DEFAULT 1,
            ai_notification_preferences TEXT DEFAULT 'all',
            preferred_recommendation_categories TEXT DEFAULT '["Music", "Theatre", "Dance", "Spoken Word"]',
            calendar_sync_enabled INTEGER DEFAULT 0,
            calendar_provider TEXT DEFAULT 'download_ics',
            reminder_advance_hours INTEGER DEFAULT 24,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """)

        # 2. Performer profiles
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS performer_profiles (
            id TEXT PRIMARY KEY,
            user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
            name TEXT NOT NULL,
            handle TEXT UNIQUE NOT NULL,
            avatar_url TEXT,
            bio TEXT,
            art_form TEXT NOT NULL,
            sub_genre TEXT,
            verified INTEGER DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """)

        # 3. Stage Venues
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS stage_venues (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            venue_type TEXT NOT NULL,
            address TEXT NOT NULL,
            neighborhood TEXT NOT NULL,
            city TEXT NOT NULL,
            seated_capacity INTEGER NOT NULL,
            standing_capacity INTEGER NOT NULL,
            formatted_capacity TEXT NOT NULL,
            suitable_categories TEXT NOT NULL, -- JSON array string
            amenities TEXT NOT NULL,           -- JSON array string
            availability_notice TEXT NOT NULL,
            availability_status TEXT NOT NULL DEFAULT 'open_slots',
            host_name TEXT NOT NULL,
            host_role TEXT NOT NULL,
            host_policy TEXT NOT NULL,
            image_url TEXT NOT NULL,
            is_demonstration INTEGER DEFAULT 1,
            provider_id TEXT REFERENCES users(id) ON DELETE SET NULL,
            is_published INTEGER DEFAULT 1,
            status TEXT NOT NULL DEFAULT 'published' CHECK(status IN ('published', 'unpublished', 'archived')),
            status_reason TEXT,
            status_history TEXT DEFAULT '[]',
            updated_at TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """)

        # 4. Performance Requests
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS performance_requests (
            id TEXT PRIMARY KEY,
            performer_id TEXT NOT NULL,
            performer_name TEXT NOT NULL,
            performer_handle TEXT NOT NULL,
            title TEXT NOT NULL,
            art_form TEXT NOT NULL,
            preferred_location TEXT NOT NULL,
            venue_id TEXT REFERENCES stage_venues(id) ON DELETE SET NULL,
            venue_name TEXT,
            date TEXT NOT NULL,
            time TEXT,
            expected_audience_size INTEGER NOT NULL,
            budget REAL NOT NULL,
            currency TEXT DEFAULT '₹',
            description TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'approved', 'rejected', 'returned', 'withdrawn')),
            review_note TEXT,
            created_at TEXT NOT NULL,
            technical_rider TEXT,
            duration_minutes INTEGER DEFAULT 60,
            notes TEXT,
            updated_at TIMESTAMP,
            status_history TEXT DEFAULT '[]'
        );
        """)

        # Migration check for performance_requests to ensure 'returned'/'withdrawn' support & new columns
        try:
            cursor.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='performance_requests';")
            row = cursor.fetchone()
            if row and row[0]:
                sql_def = row[0]
                if "'returned'" not in sql_def or "technical_rider" not in sql_def:
                    # Migrate existing performance_requests table safely
                    cursor.execute("""
                    CREATE TABLE IF NOT EXISTS performance_requests_migrated (
                        id TEXT PRIMARY KEY,
                        performer_id TEXT NOT NULL,
                        performer_name TEXT NOT NULL,
                        performer_handle TEXT NOT NULL,
                        title TEXT NOT NULL,
                        art_form TEXT NOT NULL,
                        preferred_location TEXT NOT NULL,
                        venue_id TEXT REFERENCES stage_venues(id) ON DELETE SET NULL,
                        venue_name TEXT,
                        date TEXT NOT NULL,
                        time TEXT,
                        expected_audience_size INTEGER NOT NULL,
                        budget REAL NOT NULL,
                        currency TEXT DEFAULT '₹',
                        description TEXT NOT NULL,
                        status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'approved', 'rejected', 'returned', 'withdrawn')),
                        review_note TEXT,
                        created_at TEXT NOT NULL,
                        technical_rider TEXT,
                        duration_minutes INTEGER DEFAULT 60,
                        notes TEXT,
                        updated_at TIMESTAMP,
                        status_history TEXT DEFAULT '[]'
                    );
                    """)
                    cursor.execute("""
                    INSERT INTO performance_requests_migrated (
                        id, performer_id, performer_name, performer_handle,
                        title, art_form, preferred_location, venue_id, venue_name,
                        date, time, expected_audience_size, budget, currency,
                        description, status, review_note, created_at,
                        technical_rider, duration_minutes, notes, updated_at, status_history
                    ) SELECT
                        id, performer_id, performer_name, performer_handle,
                        title, art_form, preferred_location, venue_id, venue_name,
                        date, time, expected_audience_size, budget, currency,
                        description, status, review_note, created_at,
                        '', 60, '', created_at, '[]'
                    FROM performance_requests;
                    """)
                    cursor.execute("DROP TABLE performance_requests;")
                    cursor.execute("ALTER TABLE performance_requests_migrated RENAME TO performance_requests;")
        except Exception as e:
            print("Notice: performance_requests migration check:", e)

        # 5. Causes
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS causes (
            id TEXT PRIMARY KEY,
            title TEXT UNIQUE NOT NULL,
            tagline TEXT NOT NULL,
            description TEXT NOT NULL,
            target_amount REAL NOT NULL,
            current_amount REAL NOT NULL DEFAULT 0,
            currency TEXT DEFAULT '₹',
            linked_performances_count INTEGER DEFAULT 0,
            organizer_name TEXT NOT NULL,
            organizer_type TEXT NOT NULL,
            organizer_verified INTEGER DEFAULT 1,
            focus_area TEXT NOT NULL,
            image_url TEXT NOT NULL,
            is_demonstration INTEGER DEFAULT 1,
            organizer_id TEXT REFERENCES users(id) ON DELETE SET NULL,
            status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active', 'paused', 'completed', 'withdrawn')),
            updated_at TIMESTAMP,
            paused_at TIMESTAMP,
            withdrawn_at TIMESTAMP,
            status_reason TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """)

        # 6. Events
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS events (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            performer_id TEXT,
            performer_name TEXT NOT NULL,
            performer_handle TEXT NOT NULL,
            performer_avatar_url TEXT,
            performer_bio TEXT,
            art_form TEXT NOT NULL,
            sub_genre TEXT NOT NULL,
            date TEXT NOT NULL,
            time TEXT NOT NULL,
            date_time_iso TEXT NOT NULL,
            venue_id TEXT REFERENCES stage_venues(id) ON DELETE SET NULL,
            venue_name TEXT NOT NULL,
            neighborhood TEXT NOT NULL,
            city TEXT NOT NULL,
            is_indoor INTEGER DEFAULT 1,
            total_seats INTEGER NOT NULL,
            available_seats INTEGER NOT NULL,
            price_label TEXT NOT NULL,
            seat_status TEXT NOT NULL DEFAULT 'available',
            image_url TEXT NOT NULL,
            description TEXT NOT NULL,
            cause_id TEXT REFERENCES causes(id) ON DELETE SET NULL,
            cause_name TEXT,
            cause_percentage REAL DEFAULT 0,
            featured INTEGER DEFAULT 0,
            is_demonstration INTEGER DEFAULT 1,
            organiser_id TEXT REFERENCES users(id) ON DELETE SET NULL,
            status TEXT NOT NULL DEFAULT 'scheduled' CHECK(status IN ('scheduled', 'rescheduled', 'completed', 'cancelled')),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """)

        # 7. Bookings
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS bookings (
            id TEXT PRIMARY KEY,
            booking_code TEXT UNIQUE NOT NULL,
            event_id TEXT NOT NULL REFERENCES events(id),
            event_title TEXT NOT NULL,
            event_art_form TEXT NOT NULL,
            event_date TEXT NOT NULL,
            event_time TEXT NOT NULL,
            venue_name TEXT NOT NULL,
            city TEXT NOT NULL,
            ticket_count INTEGER NOT NULL,
            total_paid REAL NOT NULL,
            currency TEXT DEFAULT '₹',
            attendee_name TEXT NOT NULL,
            attendee_email TEXT NOT NULL,
            linked_cause_name TEXT,
            cause_contribution_amount REAL DEFAULT 0,
            booked_at TEXT NOT NULL,
            qr_code_placeholder TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'confirmed',
            is_simulated INTEGER DEFAULT 1,
            user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
            cancelled_at TIMESTAMP,
            cancellation_reason TEXT,
            refund_status TEXT DEFAULT 'none',
            refund_amount REAL DEFAULT 0.0
        );
        """)

        # 8. Contributions (Transparent Impact Ledger)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS contributions (
            id TEXT PRIMARY KEY,
            cause_id TEXT NOT NULL REFERENCES causes(id),
            cause_title TEXT NOT NULL,
            event_id TEXT NOT NULL REFERENCES events(id),
            event_title TEXT NOT NULL,
            performer_name TEXT NOT NULL,
            venue_name TEXT NOT NULL,
            booking_id TEXT REFERENCES bookings(id) ON DELETE SET NULL,
            date TEXT NOT NULL,
            tickets_sold INTEGER NOT NULL,
            gross_proceeds REAL NOT NULL,
            pledged_percentage REAL NOT NULL,
            impact_amount REAL NOT NULL,
            currency TEXT DEFAULT '₹',
            is_simulated INTEGER DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """)

        # 9. Notifications
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS notifications (
            id TEXT PRIMARY KEY,
            role TEXT NOT NULL,
            title TEXT NOT NULL,
            message TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            read INTEGER DEFAULT 0,
            type TEXT NOT NULL,
            recipient_id TEXT REFERENCES users(id) ON DELETE CASCADE,
            source_entity_id TEXT,
            source_entity_type TEXT,
            dedup_key TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_notifications_recipient ON notifications(recipient_id);")
        cursor.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_notifications_recipient_dedup
        ON notifications(recipient_id, dedup_key)
        WHERE recipient_id IS NOT NULL AND dedup_key IS NOT NULL;
        """)
        cursor.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_notifications_role_dedup
        ON notifications(role, dedup_key)
        WHERE recipient_id IS NULL AND dedup_key IS NOT NULL;
        """)

        # 10. Platform Cache Metadata (Durable generational invalidation)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS platform_cache_metadata (
            namespace TEXT PRIMARY KEY,
            generation INTEGER NOT NULL DEFAULT 1,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """)

        # 11. Transactional Event Outbox
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS event_outbox (
            event_id TEXT PRIMARY KEY,
            event_type TEXT NOT NULL,
            aggregate_type TEXT NOT NULL,
            aggregate_id TEXT NOT NULL,
            payload TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            published_at TIMESTAMP,
            attempts INTEGER DEFAULT 0,
            last_error TEXT,
            status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'claimed', 'published', 'dead_letter')),
            claimed_by TEXT,
            claimed_at TIMESTAMP,
            claim_expires_at TIMESTAMP,
            first_failed_at TIMESTAMP,
            last_failed_at TIMESTAMP,
            dead_lettered_at TIMESTAMP
        );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_outbox_published ON event_outbox(published_at);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_outbox_status_claim ON event_outbox(status, claim_expires_at, attempts);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_outbox_aggregate ON event_outbox(aggregate_id, created_at);")

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS outbox_redrive_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id TEXT NOT NULL REFERENCES event_outbox(event_id) ON DELETE CASCADE,
            redriven_by TEXT NOT NULL,
            redriven_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            previous_attempts INTEGER DEFAULT 0,
            previous_last_error TEXT,
            reason TEXT
        );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_redrive_event ON outbox_redrive_history(event_id);")

        # 12. Idempotent Consumer Processed Events
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS processed_events (
            consumer_group TEXT NOT NULL,
            event_id TEXT NOT NULL,
            processed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (consumer_group, event_id)
        );
        """)

        # 13. Event Analytics Ledger
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS event_analytics (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id TEXT NOT NULL,
            event_type TEXT NOT NULL,
            aggregate_type TEXT NOT NULL,
            aggregate_id TEXT NOT NULL,
            payload TEXT NOT NULL,
            recorded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """)
        cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_event_analytics_event_id ON event_analytics(event_id);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_analytics_event_type ON event_analytics(event_type);")

        # 13b. Consumer Dead-Letter & Failure Observability
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS consumer_dead_letter_events (
            id TEXT PRIMARY KEY,
            consumer_group TEXT NOT NULL,
            event_id TEXT NOT NULL,
            event_type TEXT,
            aggregate_type TEXT,
            aggregate_id TEXT,
            failure_category TEXT NOT NULL,
            error_message TEXT NOT NULL,
            payload TEXT,
            attempts INTEGER DEFAULT 1,
            first_seen_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            last_seen_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            status TEXT NOT NULL DEFAULT 'unresolved',
            resolved_by TEXT,
            resolved_at TIMESTAMP,
            resolution_note TEXT
        );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_consumer_dlq_group ON consumer_dead_letter_events(consumer_group);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_consumer_dlq_category ON consumer_dead_letter_events(failure_category);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_consumer_dlq_status ON consumer_dead_letter_events(status);")
        cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_consumer_dlq_event ON consumer_dead_letter_events(consumer_group, event_id, failure_category);")

        # 14. Persistent User Reminders
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS user_reminders (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            title TEXT NOT NULL,
            category TEXT NOT NULL CHECK(category IN ('booking', 'schedule', 'request_deadline', 'civic_deadline', 'campaign_milestone', 'settlement', 'custom')),
            target_date TEXT NOT NULL,
            target_time TEXT,
            target_timestamp TEXT,
            venue TEXT,
            status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'completed', 'missed', 'cancelled')),
            advance_hours INTEGER DEFAULT 24,
            dedup_key TEXT UNIQUE,
            metadata_json TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_reminders_user_status ON user_reminders(user_id, status);")

        # 15. Verified Digital Passes (one pass per attendee/ticket)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS digital_passes (
            id TEXT PRIMARY KEY,
            booking_id TEXT NOT NULL REFERENCES bookings(id) ON DELETE CASCADE,
            event_id TEXT NOT NULL REFERENCES events(id),
            user_id TEXT REFERENCES users(id),
            booking_code TEXT NOT NULL,
            pass_index INTEGER NOT NULL DEFAULT 1,
            attendee_name TEXT,
            attendee_email TEXT,
            attendee_age INTEGER,
            verification_token TEXT UNIQUE NOT NULL,
            token_signature TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'valid' CHECK(status IN ('valid', 'used', 'cancelled', 'revoked')),
            issued_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            used_at TIMESTAMP,
            used_by_scanner TEXT,
            checkin_device_id TEXT,
            UNIQUE(booking_id, pass_index)
        );
        """)
        # Non-destructive migration: upgrade legacy 1-pass-per-booking UNIQUE(booking_id) schema to 1-pass-per-attendee
        try:
            cursor.execute("PRAGMA table_info(digital_passes);")
            dp_cols = {col["name"] for col in cursor.fetchall()}
            cursor.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='digital_passes';")
            dp_sql_row = cursor.fetchone()
            dp_sql = dp_sql_row["sql"] if dp_sql_row else ""
            if "pass_index" not in dp_cols or "booking_id TEXT UNIQUE" in dp_sql:
                cursor.execute("PRAGMA foreign_keys = OFF;")
                cursor.execute("""
                CREATE TABLE digital_passes_new (
                    id TEXT PRIMARY KEY,
                    booking_id TEXT NOT NULL REFERENCES bookings(id) ON DELETE CASCADE,
                    event_id TEXT NOT NULL REFERENCES events(id),
                    user_id TEXT REFERENCES users(id),
                    booking_code TEXT NOT NULL,
                    pass_index INTEGER NOT NULL DEFAULT 1,
                    attendee_name TEXT,
                    attendee_email TEXT,
                    attendee_age INTEGER,
                    verification_token TEXT UNIQUE NOT NULL,
                    token_signature TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'valid' CHECK(status IN ('valid', 'used', 'cancelled', 'revoked')),
                    issued_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    used_at TIMESTAMP,
                    used_by_scanner TEXT,
                    checkin_device_id TEXT,
                    UNIQUE(booking_id, pass_index)
                );
                """)
                cursor.execute("""
                INSERT INTO digital_passes_new (
                    id, booking_id, event_id, user_id, booking_code, pass_index,
                    verification_token, token_signature, status, issued_at,
                    used_at, used_by_scanner, checkin_device_id
                )
                SELECT
                    id, booking_id, event_id, user_id, booking_code, 1,
                    verification_token, token_signature, status, issued_at,
                    used_at, used_by_scanner, checkin_device_id
                FROM digital_passes;
                """)
                cursor.execute("DROP TABLE digital_passes;")
                cursor.execute("ALTER TABLE digital_passes_new RENAME TO digital_passes;")
                cursor.execute("PRAGMA foreign_keys = ON;")
        except Exception:
            pass
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_passes_token ON digital_passes(verification_token);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_passes_booking ON digital_passes(booking_id);")

        # 16. Pass Check-in Audit Trail
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS pass_checkins (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pass_id TEXT NOT NULL REFERENCES digital_passes(id),
            scanner_user_id TEXT,
            scanner_role TEXT,
            scanned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            action TEXT NOT NULL CHECK(action IN ('admitted', 'duplicate_rejected', 'tampered_rejected', 'revoked_rejected', 'cancelled_rejected')),
            device_info TEXT,
            notes TEXT
        );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_checkins_pass ON pass_checkins(pass_id);")

        # 17. Deterministic Financial Settlements
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS financial_settlements (
            id TEXT PRIMARY KEY,
            contribution_id TEXT NOT NULL REFERENCES contributions(id),
            campaign_id TEXT NOT NULL REFERENCES causes(id),
            event_id TEXT NOT NULL REFERENCES events(id),
            gross_amount TEXT NOT NULL,
            refunds_and_deductions TEXT NOT NULL DEFAULT '0.00',
            net_distributable_amount TEXT,
            performer_share TEXT NOT NULL,
            venue_share TEXT NOT NULL DEFAULT '0.00',
            cause_share TEXT NOT NULL,
            platform_fee TEXT NOT NULL DEFAULT '0.00',
            rounding_remainder TEXT NOT NULL DEFAULT '0.00',
            cause_pct TEXT,
            performer_pct TEXT,
            venue_pct TEXT,
            platform_pct TEXT DEFAULT '0.00',
            currency TEXT NOT NULL DEFAULT '₹',
            calculation_version TEXT NOT NULL DEFAULT 'model_1_70_15_15_v1',
            status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'approved', 'settled', 'failed', 'reversed')),
            settled_at TIMESTAMP,
            reconciled INTEGER NOT NULL DEFAULT 1,
            is_simulated INTEGER NOT NULL DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_settlements_status ON financial_settlements(status);")

        # 17b. Authoritative Tripartite Settlement Allocations (Net Distributable Revenue Breakdown)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS settlement_allocations (
            settlement_id TEXT PRIMARY KEY REFERENCES financial_settlements(id) ON DELETE CASCADE,
            gross_amount TEXT NOT NULL,
            refunds_and_deductions TEXT NOT NULL DEFAULT '0.00',
            net_distributable_amount TEXT NOT NULL,
            cause_share TEXT NOT NULL,
            performer_share TEXT NOT NULL,
            venue_share TEXT NOT NULL DEFAULT '0.00',
            platform_fee TEXT NOT NULL DEFAULT '0.00',
            cause_pct TEXT NOT NULL,
            performer_pct TEXT NOT NULL,
            venue_pct TEXT NOT NULL,
            platform_pct TEXT NOT NULL DEFAULT '0.00',
            calculation_version TEXT NOT NULL,
            revenue_base TEXT NOT NULL DEFAULT 'net_distributable_revenue',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """)

        # 18. Immutable Settlement Transaction Ledger (Append-Only Journal)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS settlement_ledger (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            settlement_id TEXT NOT NULL REFERENCES financial_settlements(id),
            entry_type TEXT NOT NULL CHECK(entry_type IN ('credit', 'debit', 'allocation', 'payout', 'reversal')),
            account TEXT NOT NULL CHECK(account IN ('escrow', 'performer_payout', 'venue_payout', 'cause_endowment', 'platform_operations')),
            amount TEXT NOT NULL,
            currency TEXT NOT NULL DEFAULT '₹',
            balance_after TEXT NOT NULL,
            narrative TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_ledger_settlement ON settlement_ledger(settlement_id);")

        # 19. User Devices (STAGE Unified Context Gateway)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS user_devices (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            device_name TEXT NOT NULL,
            platform TEXT NOT NULL,
            os_version TEXT,
            architecture TEXT,
            daemon_version TEXT,
            capabilities_json TEXT,
            device_token_hash TEXT NOT NULL UNIQUE,
            pairing_code TEXT,
            pairing_expires_at TIMESTAMP,
            is_active INTEGER DEFAULT 1,
            last_connected_at TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_devices_user ON user_devices(user_id);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_devices_token_hash ON user_devices(device_token_hash);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_devices_pairing_code ON user_devices(pairing_code);")

        # Migrate existing user_devices if missing Milestone 2 columns
        cursor.execute("PRAGMA table_info(user_devices);")
        existing_cols = {row[1] for row in cursor.fetchall()}
        for col_name, col_type in [
            ("os_version", "TEXT"),
            ("architecture", "TEXT"),
            ("daemon_version", "TEXT"),
            ("capabilities_json", "TEXT"),
        ]:
            if col_name not in existing_cols:
                cursor.execute(f"ALTER TABLE user_devices ADD COLUMN {col_name} {col_type};")

        # 20. Device Adapter Permissions
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS device_adapter_permissions (
            device_id TEXT NOT NULL REFERENCES user_devices(id) ON DELETE CASCADE,
            adapter_name TEXT NOT NULL,
            allow_read INTEGER DEFAULT 1,
            allow_mutate INTEGER DEFAULT 0,
            scoped_root_path TEXT,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (device_id, adapter_name)
        );
        """)

        # 21. UCG Approval Tokens (Explicit one-time user authorization with replay protection)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS ucg_approval_tokens (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            device_id TEXT NOT NULL REFERENCES user_devices(id) ON DELETE CASCADE,
            action_type TEXT NOT NULL,
            action_digest TEXT NOT NULL,
            preview_payload_json TEXT NOT NULL,
            is_used INTEGER DEFAULT 0,
            used_at TIMESTAMP,
            expires_at TIMESTAMP NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_approval_tokens_user ON ucg_approval_tokens(user_id);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_approval_tokens_device ON ucg_approval_tokens(device_id);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_approval_tokens_digest ON ucg_approval_tokens(action_digest);")

        # 22. UCG Audit Ledger (Idempotent tracking and native execution audit records)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS ucg_audit_ledger (
            id TEXT PRIMARY KEY,
            operation_id TEXT NOT NULL,
            user_id TEXT NOT NULL REFERENCES users(id),
            device_id TEXT NOT NULL REFERENCES user_devices(id),
            adapter_name TEXT NOT NULL,
            action TEXT NOT NULL,
            idempotency_key TEXT UNIQUE,
            status TEXT NOT NULL,
            external_ref_id TEXT,
            details_json TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_ucg_audit_user ON ucg_audit_ledger(user_id);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_ucg_audit_device ON ucg_audit_ledger(device_id);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_ucg_audit_idempotency ON ucg_audit_ledger(idempotency_key);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_ucg_audit_op ON ucg_audit_ledger(operation_id);")

        # 23. User Saved Events (Persistent Patron Favorites)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS user_saved_events (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            event_id TEXT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, event_id)
        );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_saved_events_user ON user_saved_events(user_id);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_saved_events_event ON user_saved_events(event_id);")

        # 24. User Notification Reads (Independent per-user read receipts)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS user_notification_reads (
            user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            notification_id TEXT NOT NULL REFERENCES notifications(id) ON DELETE CASCADE,
            read_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (user_id, notification_id)
        );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_user_notif_reads_user ON user_notification_reads(user_id);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_user_notif_reads_notif ON user_notification_reads(notification_id);")

        # 25. Cause Change History (Auditable tracking of cause campaign modifications)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS cause_change_history (
            id TEXT PRIMARY KEY,
            cause_id TEXT NOT NULL REFERENCES causes(id) ON DELETE CASCADE,
            actor_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            actor_name TEXT,
            actor_role TEXT NOT NULL,
            change_type TEXT NOT NULL CHECK(change_type IN ('status_change', 'details_update', 'created')),
            changed_fields TEXT NOT NULL,
            previous_values TEXT NOT NULL,
            new_values TEXT NOT NULL,
            reason TEXT,
            notification_refs TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_cause_change_history_cause ON cause_change_history(cause_id);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_causes_status ON causes(status);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_causes_organizer_id ON causes(organizer_id);")

        # 26. Performer Talent Applications (Open Talent Applications workflow)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS performer_talent_applications (
            id TEXT PRIMARY KEY,
            event_id TEXT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
            performer_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            performer_name TEXT NOT NULL,
            performer_handle TEXT,
            art_form TEXT NOT NULL,
            sample_work_url TEXT,
            statement TEXT,
            technical_requirements TEXT,
            status TEXT NOT NULL DEFAULT 'submitted' CHECK(status IN ('submitted', 'under_review', 'accepted', 'rejected', 'withdrawn')),
            status_reason TEXT,
            applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP,
            withdrawn_at TIMESTAMP,
            UNIQUE(event_id, performer_id)
        );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_talent_apps_event ON performer_talent_applications(event_id);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_talent_apps_performer ON performer_talent_applications(performer_id);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_stage_venues_provider ON stage_venues(provider_id);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_stage_venues_published ON stage_venues(is_published, status);")

        # 27. Municipal Benefit Intimation Documents (Structured Lifecycle & Versioning)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS municipal_intimation_documents (
            id TEXT PRIMARY KEY,
            cause_id TEXT REFERENCES causes(id) ON DELETE SET NULL,
            event_id TEXT REFERENCES events(id) ON DELETE SET NULL,
            venue_id TEXT REFERENCES stage_venues(id) ON DELETE SET NULL,
            organiser_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            title TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Draft' CHECK(status IN ('Draft', 'Reviewed by organiser', 'Submitted', 'Acknowledged', 'Approved', 'Rejected')),
            version INTEGER NOT NULL DEFAULT 1,
            structured_data_json TEXT NOT NULL,
            rendered_text TEXT NOT NULL,
            validation_report_json TEXT NOT NULL,
            rag_sources_json TEXT NOT NULL,
            generation_mode TEXT NOT NULL DEFAULT 'deterministic_template',
            model_used TEXT,
            reviewed_by TEXT,
            reviewed_at TIMESTAMP,
            submitted_at TIMESTAMP,
            status_history_json TEXT NOT NULL DEFAULT '[]',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_municipal_docs_organiser ON municipal_intimation_documents(organiser_id);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_municipal_docs_cause ON municipal_intimation_documents(cause_id);")

    # Authoritative Migration Lifecycle:
    # 1. Establish database connection (get_db context above).
    # 2. Bootstrap migration tracking safely (schema_migrations).
    # 3. Discover and apply pending migrations (skipping live stage.db without authorization).
    # 4. Verify resulting schema.
    # 5. Seeding occurs after migrations complete.
    # 6. Idempotent repeated execution.
    if apply_migrations_flag:
        from app.migrations.runner import apply_migrations
        apply_migrations(database_path=get_db_path())
