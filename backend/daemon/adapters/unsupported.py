"""Fallback adapter for unsupported productivity applications on Linux/Windows.
Cleanly rejects native Apple applications without falsely advertising unimplemented features.
"""

from typing import Dict, Any
from daemon.adapters.base import BaseDeviceAdapter


class UnsupportedProductivityAdapter(BaseDeviceAdapter):
    """Stub adapter reporting unsupported status for native applications on non-macOS platforms."""

    def __init__(self, adapter_name: str, platform_name: str):
        self._name = adapter_name
        self._platform = platform_name

    @property
    def name(self) -> str:
        return self._name

    @property
    def is_read_only(self) -> bool:
        return True

    @property
    def is_supported(self) -> bool:
        return False

    async def status(self) -> Dict[str, Any]:
        return {
            "adapter": self._name,
            "supported": False,
            "platform": self._platform,
        }

    async def search(self, params: Dict[str, Any]) -> Dict[str, Any]:
        raise NotImplementedError(f"Adapter '{self._name}' is not supported on platform '{self._platform}'.")

    async def read(self, params: Dict[str, Any]) -> Dict[str, Any]:
        raise NotImplementedError(f"Adapter '{self._name}' is not supported on platform '{self._platform}'.")

    async def list_calendars(self, *args, **kwargs):
        raise NotImplementedError(
            f"Native application adapter '{self._name}' is not supported on platform '{self._platform}' (Linux/Windows). "
            f"Only macOS is currently supported for native Calendar, Reminders, and Notes integration."
        )

    async def list_lists(self, *args, **kwargs):
        raise NotImplementedError(
            f"Native application adapter '{self._name}' is not supported on platform '{self._platform}' (Linux/Windows). "
            f"Only macOS is currently supported for native Calendar, Reminders, and Notes integration."
        )

    async def search_events(self, *args, **kwargs):
        raise NotImplementedError(f"Adapter '{self._name}' unsupported on '{self._platform}'.")

    async def read_event(self, *args, **kwargs):
        raise NotImplementedError(f"Adapter '{self._name}' unsupported on '{self._platform}'.")

    async def create_event(self, *args, **kwargs):
        raise NotImplementedError(f"Adapter '{self._name}' unsupported on '{self._platform}'.")

    async def update_event(self, *args, **kwargs):
        raise NotImplementedError(f"Adapter '{self._name}' unsupported on '{self._platform}'.")

    async def delete_event(self, *args, **kwargs):
        raise NotImplementedError(f"Adapter '{self._name}' unsupported on '{self._platform}'.")

    async def search_reminders(self, *args, **kwargs):
        raise NotImplementedError(f"Adapter '{self._name}' unsupported on '{self._platform}'.")

    async def read_reminder(self, *args, **kwargs):
        raise NotImplementedError(f"Adapter '{self._name}' unsupported on '{self._platform}'.")

    async def create_reminder(self, *args, **kwargs):
        raise NotImplementedError(f"Adapter '{self._name}' unsupported on '{self._platform}'.")

    async def update_reminder(self, *args, **kwargs):
        raise NotImplementedError(f"Adapter '{self._name}' unsupported on '{self._platform}'.")

    async def complete_reminder(self, *args, **kwargs):
        raise NotImplementedError(f"Adapter '{self._name}' unsupported on '{self._platform}'.")

    async def delete_reminder(self, *args, **kwargs):
        raise NotImplementedError(f"Adapter '{self._name}' unsupported on '{self._platform}'.")

    async def search_notes(self, *args, **kwargs):
        raise NotImplementedError(f"Adapter '{self._name}' unsupported on '{self._platform}'.")

    async def read_note(self, *args, **kwargs):
        raise NotImplementedError(f"Adapter '{self._name}' unsupported on '{self._platform}'.")

    async def create_note(self, *args, **kwargs):
        raise NotImplementedError(f"Adapter '{self._name}' unsupported on '{self._platform}'.")

    async def update_note(self, *args, **kwargs):
        raise NotImplementedError(f"Adapter '{self._name}' unsupported on '{self._platform}'.")

    async def delete_note(self, *args, **kwargs):
        raise NotImplementedError(f"Adapter '{self._name}' unsupported on '{self._platform}'.")

    async def execute(self, action: str, params: Dict[str, Any]) -> Dict[str, Any]:
        raise NotImplementedError(
            f"Native application adapter '{self._name}' is not supported on platform '{self._platform}'. "
            f"Only macOS is currently supported for native Calendar, Reminders, and Notes integration."
        )
