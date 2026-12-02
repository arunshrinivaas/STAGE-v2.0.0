import os
from pydantic import BaseModel
from dotenv import load_dotenv

# Load environment variables from backend/.env if present
env_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".env"))
if os.path.exists(env_path):
    load_dotenv(env_path)
else:
    load_dotenv()

class Settings(BaseModel):
    app_name: str = "STAGE API"
    app_description: str = "Backend API for the STAGE platform — Where Talent Meets Purpose"
    app_version: str = "1.0.0"
    database_path: str = os.getenv(
        "DATABASE_PATH",
        os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "stage.db"))
    )
    cors_origins: list[str] = [
        o.strip()
        for o in os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",")
        if o.strip()
    ]
    # Frontend URL for generated verification links
    frontend_url: str = os.getenv("FRONTEND_URL", "http://localhost:3000").rstrip("/")

    # Google Gemini & ADK Model Settings
    gemini_api_key: str | None = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    ai_model: str = os.getenv("STAGE_AI_MODEL", "gemini-2.5-flash")

    # Redis Venue Search Cache
    redis_url: str = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    venue_cache_ttl_seconds: int = int(os.getenv("VENUE_CACHE_TTL_SECONDS", "300"))

    # Apache Kafka Configuration
    stage_env: str = os.getenv("STAGE_ENV", "default").strip().lower()
    kafka_bootstrap_servers: str = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "127.0.0.1:9092")
    kafka_topic: str = os.getenv("KAFKA_TOPIC", "stage.events")
    kafka_notifications_group_id: str = os.getenv("KAFKA_NOTIFICATIONS_GROUP_ID", "")
    kafka_analytics_group_id: str = os.getenv("KAFKA_ANALYTICS_GROUP_ID", "")
    kafka_outbox_poll_interval_seconds: float = float(os.getenv("KAFKA_OUTBOX_POLL_INTERVAL_SECONDS", "0.5"))
    kafka_outbox_batch_size: int = int(os.getenv("KAFKA_OUTBOX_BATCH_SIZE", "50"))
    kafka_enabled: bool = os.getenv("KAFKA_ENABLED", "true").lower() in ("true", "1", "yes")

    @property
    def REDIS_URL(self) -> str:
        return self.redis_url

    @property
    def VENUE_CACHE_TTL_SECONDS(self) -> int:
        return self.venue_cache_ttl_seconds

    @property
    def KAFKA_BOOTSTRAP_SERVERS(self) -> str:
        return self.kafka_bootstrap_servers

    @property
    def KAFKA_TOPIC(self) -> str:
        return self.kafka_topic

    @property
    def FRONTEND_URL(self) -> str:
        return self.frontend_url


def get_frontend_url() -> str:
    """Return validated frontend base URL from FRONTEND_URL env var or Settings default."""
    raw = (os.getenv("FRONTEND_URL") or settings.frontend_url or "http://localhost:3000").strip().rstrip("/")
    if not (raw.startswith("http://") or raw.startswith("https://")):
        raise ValueError(f"Invalid FRONTEND_URL '{raw}': must start with http:// or https://")
    return raw


def get_kafka_consumer_groups() -> tuple[str, str]:
    """Return validated (notifications_group_id, analytics_group_id) isolated by environment.

    - Explicit KAFKA_NOTIFICATIONS_GROUP_ID / KAFKA_ANALYTICS_GROUP_ID overrides take precedence.
    - When STAGE_ENV is 'qa', 'staging', or 'prod', appends '-<env>' (e.g. 'stage-notifications-qa').
    - When STAGE_ENV is unset/'default'/'dev', preserves 'stage-notifications' & 'stage-analytics'.
    """
    env = (os.getenv("STAGE_ENV") or settings.stage_env or "default").strip().lower()
    suffix = f"-{env}" if env in ("qa", "staging", "prod", "production") else ""
    if suffix == "-production":
        suffix = "-prod"

    notif_group = (os.getenv("KAFKA_NOTIFICATIONS_GROUP_ID") or settings.kafka_notifications_group_id or f"stage-notifications{suffix}").strip()
    analytics_group = (os.getenv("KAFKA_ANALYTICS_GROUP_ID") or settings.kafka_analytics_group_id or f"stage-analytics{suffix}").strip()

    if not notif_group or not analytics_group:
        raise ValueError("Kafka consumer group IDs must not be empty.")
    if notif_group == analytics_group:
        raise ValueError(f"Notifications and analytics consumer group IDs must be distinct (got '{notif_group}').")
    if not (os.getenv("KAFKA_TOPIC") or settings.kafka_topic or "").strip():
        raise ValueError("KAFKA_TOPIC must not be empty.")
    return notif_group, analytics_group

settings = Settings()
