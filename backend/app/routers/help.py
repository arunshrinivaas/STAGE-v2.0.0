"""STAGE Platform — Help & FAQ Router."""

from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from app.services.help_faq_service import search_faqs, ask_help_agent, VERIFIED_FAQS

router = APIRouter(prefix="/api/help", tags=["help"])


class AskHelpRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=500, description="The user question to ask the STAGE Help Agent.")
    role: Optional[str] = Field(None, description="Current persona or role of the user, e.g. organiser, performer, provider, audience.")


class FaqItem(BaseModel):
    id: str
    category: str
    roles: List[str]
    question: str
    answer: str
    steps: Optional[List[str]] = None
    links: Optional[List[Dict[str, str]]] = None


@router.get("/faqs", response_model=List[Dict[str, Any]])
def get_faqs(
    query: Optional[str] = Query(None, description="Search query keyword across question and answer"),
    category: Optional[str] = Query(None, description="Filter by operational category"),
    role: Optional[str] = Query(None, description="Filter by user role or 'all'"),
):
    """Retrieve verified, curated FAQs across STAGE platform operational categories."""
    return search_faqs(query=query, category=category, role=role)


@router.post("/ask", response_model=Dict[str, Any])
def ask_help(payload: AskHelpRequest):
    """Query the grounded STAGE Help Agent with strict FAQ-first grounding."""
    return ask_help_agent(question=payload.question, role=payload.role)
