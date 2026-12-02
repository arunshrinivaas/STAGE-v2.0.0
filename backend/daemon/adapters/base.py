"""Abstract base class for all local device adapters."""
from abc import ABC, abstractmethod
from typing import Dict, Any

class BaseDeviceAdapter(ABC):
    """Abstract interface that all local application adapters must implement."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Adapter unique identifier (e.g. 'filesystem', 'calendar', 'reminders')."""
        pass

    @property
    @abstractmethod
    def is_read_only(self) -> bool:
        """Whether adapter is strictly constrained to read operations."""
        pass

    @abstractmethod
    async def status(self) -> Dict[str, Any]:
        """Return adapter health, configuration, and capabilities."""
        pass

    @abstractmethod
    async def search(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Execute compact search across adapter domain."""
        pass

    @abstractmethod
    async def read(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Read detailed item content with strict windowing and bounds."""
        pass
