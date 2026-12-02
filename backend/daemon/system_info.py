"""System and OS Capability Detection for STAGE Local Daemon.
Detects operating system, release version, architecture, and available native application adapters.
"""
import platform
import sys
from typing import Dict, Any, List

DAEMON_VERSION = "2.0.0"

def get_os_display_name() -> str:
    """Return friendly OS display string (e.g. macOS 15.1, Ubuntu 24.04, Windows 11)."""
    system = platform.system().lower()
    if system == "darwin":
        mac_ver = platform.mac_ver()[0]
        return f"macOS {mac_ver}" if mac_ver else "macOS"
    elif system == "windows":
        win_ver = platform.win32_ver()[0]
        return f"Windows {win_ver}" if win_ver else "Windows"
    elif system == "linux":
        try:
            import os_release
            data = os_release.read()
            return data.get("PRETTY_NAME", "Linux")
        except Exception:
            return f"Linux {platform.release()}"
    return f"{platform.system()} {platform.release()}"

def detect_device_capabilities() -> Dict[str, Any]:
    """Inspect environment and produce dynamic capability payload."""
    is_macos = sys.platform == "darwin"
    is_windows = sys.platform.startswith("win")
    is_linux = sys.platform.startswith("linux")

    adapters_info: Dict[str, Dict[str, Any]] = {
        "filesystem": {
            "supported": True,
            "read_only": True,
            "operations": ["status", "search", "read"],
            "description": "Sandboxed read-only access to ~/STAGE_Workspace",
        },
        "calendar": {
            "supported": is_macos,
            "read_only": False,
            "operations": [
                "list_calendars",
                "search_events",
                "read_event",
                "create_event",
                "update_event",
                "delete_event",
            ] if is_macos else [],
            "description": "Apple Calendar integration via native JXA / Apple Events" if is_macos else "Native Calendar not implemented on this OS",
        },
        "reminders": {
            "supported": is_macos,
            "read_only": False,
            "operations": [
                "list_lists",
                "search_reminders",
                "read_reminder",
                "create_reminder",
                "update_reminder",
                "complete_reminder",
                "delete_reminder",
            ] if is_macos else [],
            "description": "Apple Reminders integration with due dates and priority" if is_macos else "Native Reminders not implemented on this OS",
        },
        "notes": {
            "supported": is_macos,
            "read_only": False,
            "operations": [
                "search_notes",
                "read_note",
                "create_note",
                "update_note",
                "delete_note",
            ] if is_macos else [],
            "description": "Apple Notes integration for structured event dossiers" if is_macos else "Native Notes not implemented on this OS",
        },
    }

    return {
        "daemon_version": DAEMON_VERSION,
        "platform": sys.platform,
        "os_name": platform.system(),
        "os_version": get_os_display_name(),
        "architecture": platform.machine(),
        "supported_adapters": [name for name, info in adapters_info.items() if info["supported"]],
        "adapters": adapters_info,
    }
