"""Pydantic data models for STAGE Unified Context Gateway (UCG)."""
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field

class UCGRequest(BaseModel):
    """Wire envelope for requests dispatched from STAGE Gateway down to local daemon."""
    id: str = Field(..., description="Unique correlation identifier for request-response pairing")
    method: str = Field(..., description="UCG RPC method: 'status', 'search', 'read', 'ping'")
    params: Dict[str, Any] = Field(default_factory=dict, description="Typed parameters for the adapter")

class UCGResponse(BaseModel):
    """Wire envelope for responses returned from local daemon up to STAGE Gateway."""
    id: str = Field(..., description="Correlation ID matching the original UCGRequest")
    success: bool = Field(..., description="Whether adapter operation succeeded")
    result: Optional[Any] = Field(None, description="Result payload if successful")
    error: Optional[str] = Field(None, description="Error narrative if unsuccessful")

# --- Compact Tool Input / Output Models ---

class LocalStatusParams(BaseModel):
    device_id: Optional[str] = Field(None, description="Optional specific device ID. If omitted, uses active device.")

class LocalStatusResult(BaseModel):
    connected: bool = Field(..., description="Whether a local daemon is currently connected")
    device_id: Optional[str] = None
    device_name: Optional[str] = None
    platform: Optional[str] = None
    authorized_directory: Optional[str] = None
    read_only: bool = True
    active_connections_count: int = 0
    latency_ms: Optional[float] = None
    supported_adapters: List[str] = Field(default_factory=lambda: ["filesystem"])

class FileMetadataItem(BaseModel):
    path: str = Field(..., description="Relative path within authorized workspace (e.g. 'notes/rehearsal.txt')")
    name: str = Field(..., description="Base filename")
    is_dir: bool = Field(..., description="True if entry is a directory")
    size_bytes: int = Field(0, description="Size of file in bytes")
    modified_at: str = Field(..., description="ISO 8601 modification timestamp")
    extension: str = Field("", description="File extension without leading dot")

class LocalSearchParams(BaseModel):
    query: str = Field("", description="Substring or pattern to match against filenames in authorized workspace")
    subpath: Optional[str] = Field(None, description="Optional subfolder to restrict search scope within workspace")
    limit: int = Field(10, ge=1, le=50, description="Maximum number of items to return (default: 10, max: 50)")

class LocalSearchResult(BaseModel):
    files: List[FileMetadataItem] = Field(default_factory=list, description="Matching file items with metadata")
    total_matches: int = Field(0, description="Total number of matching entries discovered")
    query: str = Field(..., description="The query string executed")
    truncated: bool = Field(False, description="True if results were capped by the limit")
    workspace_root: str = Field("~/STAGE_Workspace", description="Sanitized authorized workspace label")

class LocalReadParams(BaseModel):
    path: str = Field(..., description="Relative path of file to read within authorized workspace")
    offset: int = Field(0, ge=0, description="Character offset to start reading from for pagination")
    max_chars: int = Field(2000, ge=1, le=10000, description="Max characters to return in this window")

class LocalReadResult(BaseModel):
    path: str = Field(..., description="Relative path within workspace")
    content: str = Field(..., description="Content slice read from file")
    offset: int = Field(..., description="Starting character offset of this content slice")
    length: int = Field(..., description="Number of characters in this slice")
    total_size_bytes: int = Field(..., description="Total size of file on disk in bytes")
    has_more: bool = Field(..., description="True if more characters remain beyond this slice")
    next_offset: Optional[int] = Field(None, description="Next character offset to pass for pagination")
    encoding: str = Field("utf-8", description="Character encoding utilized")

# --- Device Pairing & Management Models ---

class PairingCodeRequest(BaseModel):
    device_name: str = Field(..., min_length=2, max_length=100, example="Aarav's MacBook Pro")
    platform: str = Field("darwin", example="darwin")

class PairingCodeResponse(BaseModel):
    pairing_code: str = Field(..., description="Short-lived single-use 6-digit pairing code")
    expires_at: str = Field(..., description="ISO timestamp when pairing code expires")
    expires_in_seconds: int = Field(300, description="Validity duration in seconds")
    instruction: str = Field(..., description="Terminal instructions for the local daemon")

class PairingConfirmRequest(BaseModel):
    pairing_code: str = Field(..., min_length=6, max_length=8, description="The pairing code displayed in web UI")
    device_name: str = Field(..., min_length=2, max_length=100, example="Aarav's MacBook Pro")
    platform: str = Field("darwin", example="darwin")
    os_version: Optional[str] = Field(None, example="macOS 15.1 (Darwin 24.1.0)")
    architecture: Optional[str] = Field(None, example="arm64")
    daemon_version: Optional[str] = Field("2.0.0", example="2.0.0")
    capabilities: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Detected adapter capabilities map")

class PairingConfirmResponse(BaseModel):
    device_id: str = Field(..., description="Permanent unique device identifier")
    device_name: str = Field(..., description="Registered human-readable device name")
    device_token: str = Field(..., description="High-entropy pairing token. Store in Keychain, never log.")
    websocket_url: str = Field(..., description="Target WebSocket endpoint for persistent connection")
    message: str = Field(..., description="Status message")

class UserDeviceResponse(BaseModel):
    id: str
    user_id: str
    device_name: str
    platform: str
    os_version: Optional[str] = None
    architecture: Optional[str] = None
    daemon_version: Optional[str] = None
    capabilities: Optional[Dict[str, Any]] = None
    is_active: bool
    is_connected: bool
    last_connected_at: Optional[str]
    created_at: str
    permissions: Dict[str, Any]

# --- Milestone 2: Booking-to-Productivity Workflow Models ---

class ProductivityActionPreview(BaseModel):
    adapter: str = Field(..., example="calendar", description="Target application adapter: 'calendar', 'reminders', 'notes'")
    action: str = Field(..., example="create_event", description="Proposed native operation")
    target_app: str = Field(..., example="Apple Calendar", description="Human-friendly native app name")
    summary: str = Field(..., description="Summary narrative of the proposed action")
    payload: Dict[str, Any] = Field(..., description="Exact structured parameters to be passed to native application")

class BookingProductivityPreviewRequest(BaseModel):
    booking_id: str = Field(..., description="Booking ID (e.g. 'book-01') or Booking Code (e.g. 'STG-8821-KOL')")
    lead_time_hours: Optional[int] = Field(2, ge=1, le=72, description="Reminder advance lead time in hours (default: 2 hours)")
    device_id: Optional[str] = Field(None, description="Optional target device ID. If omitted, uses active device.")

class BookingProductivityPreviewResponse(BaseModel):
    approval_token: str = Field(..., description="High-entropy single-use approval token bound to user, device, and digest")
    action_digest: str = Field(..., description="SHA-256 cryptographic digest of the exact action preview")
    expires_at: str = Field(..., description="ISO timestamp when approval token expires")
    expires_in_seconds: int = Field(900, description="Token validity window (15 minutes)")
    booking_code: str = Field(..., description="Confirmed booking reference")
    event_title: str = Field(..., description="Associated performance event title")
    venue_name: str = Field(..., description="Resolved venue name")
    actions: List[ProductivityActionPreview] = Field(..., description="Exact list of proposed application changes")

class BookingProductivityExecuteRequest(BaseModel):
    approval_token: str = Field(..., description="Single-use approval token obtained from the preview step")
    idempotency_key: str = Field(..., description="Unique client-supplied idempotency key (e.g. 'sync-stg8821-uuid')")
    device_id: Optional[str] = Field(None, description="Optional specific device ID to execute on")

class ActionResultItem(BaseModel):
    adapter: str = Field(..., description="Target adapter name ('calendar', 'reminders', 'notes')")
    action: str = Field(..., description="Executed operation")
    status: str = Field(..., description="'success', 'partial_success', or 'failed'")
    external_ref_id: Optional[str] = Field(None, description="Native operating system event, reminder, or note ID")
    error: Optional[str] = Field(None, description="Error detail if operation failed")

class BookingProductivityExecuteResponse(BaseModel):
    status: str = Field(..., description="'success', 'partial_success', or 'failed'")
    booking_code: str = Field(..., description="Confirmed booking reference")
    operation_id: str = Field(..., description="Unique operation tracking ID")
    idempotency_key: str = Field(..., description="Client idempotency key")
    results: List[ActionResultItem] = Field(default_factory=list, description="Per-application execution outcomes")
    message: str = Field(..., description="Summary status message")
