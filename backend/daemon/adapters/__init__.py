"""STAGE Local Daemon Adapters."""
from .base import BaseDeviceAdapter
from .sandboxed_fs import SandboxedFilesystemAdapter
from .macos_calendar import MacOSCalendarAdapter
from .macos_reminders import MacOSRemindersAdapter
from .macos_notes import MacOSNotesAdapter
from .unsupported import UnsupportedProductivityAdapter

__all__ = [
    "BaseDeviceAdapter",
    "SandboxedFilesystemAdapter",
    "MacOSCalendarAdapter",
    "MacOSRemindersAdapter",
    "MacOSNotesAdapter",
    "UnsupportedProductivityAdapter",
]
