"""STAGE Unified Context Gateway (UCG).
Secure, token-efficient integration layer connecting STAGE web agents to user local devices.
"""
from app.ucg.models import (
    UCGRequest,
    UCGResponse,
    LocalStatusParams,
    LocalStatusResult,
    LocalSearchParams,
    LocalSearchResult,
    LocalReadParams,
    LocalReadResult,
)
from app.ucg.gateway import ucg_gateway

__all__ = [
    "UCGRequest",
    "UCGResponse",
    "LocalStatusParams",
    "LocalStatusResult",
    "LocalSearchParams",
    "LocalSearchResult",
    "LocalReadParams",
    "LocalReadResult",
    "ucg_gateway",
]
