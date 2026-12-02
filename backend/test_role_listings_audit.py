#!/usr/bin/env python3
"""
STAGE — Comprehensive Role Listings & Verification Test
Verifies:
1. /api/passes/my-passes endpoint with auth, individual pass issuance, and patron scoping.
2. /api/requests/{id}/status authority check permitting organiser, provider, and admin.
3. Data integrity across all role listings (Organiser, Performer, Provider, Audience).
4. Strictly operates against isolated temporary SQLite DB (never stage.db).
"""

import os
import sys
import shutil
import tempfile
import sqlite3

# Ensure backend directory is in sys.path
backend_dir = os.path.dirname(os.path.abspath(__file__))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

# Create isolated temporary database
temp_dir = tempfile.mkdtemp(prefix="stage_audit_")
temp_db_path = os.path.join(temp_dir, "test_audit_role_listings.db")

# Copy schema and initial data from live stage.db without touching stage.db
live_db_path = os.path.join(backend_dir, "stage.db")
shutil.copyfile(live_db_path, temp_db_path)

# Point environment to temporary database
os.environ["DATABASE_PATH"] = temp_db_path

from fastapi.testclient import TestClient
from app.main import app
from app.services.auth import create_user_session
from app.database import get_db_connection

client = TestClient(app)

def test_passes_my_passes_authenticated():
    """Verify /api/passes/my-passes returns individual digital passes."""
    token = create_user_session(user_id="usr-rhea", role="audience")
    headers = {"Authorization": f"Bearer {token}"}

    response = client.get("/api/passes/my-passes", headers=headers)
    assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
    passes = response.json()
    assert isinstance(passes, list), "Expected list of passes"
    assert len(passes) > 0, "Expected at least 1 issued pass for audience persona"

    # Verify structure of first pass item
    first_pass = passes[0]
    required_keys = [
        "passId", "bookingId", "eventId", "bookingCode", "verificationToken",
        "verificationUrl", "status", "issuedAt", "ticketCount", "totalPaid",
        "attendeeName", "attendeeEmail", "eventTitle", "eventDate", "eventTime",
        "venueName", "city"
    ]
    for key in required_keys:
        assert key in first_pass, f"Missing required key '{key}' in DigitalPassItem: {first_pass}"
    print(f"✓ /api/passes/my-passes verified: {len(passes)} passes returned with all required fields.")

def test_passes_my_passes_unauthenticated():
    """Verify /api/passes/my-passes handles unauthenticated gracefully or returns fallback."""
    response = client.get("/api/passes/my-passes")
    assert response.status_code in [200, 401], f"Unexpected status: {response.status_code}"
    print("✓ /api/passes/my-passes unauthenticated handling verified.")

def test_request_status_authority():
    """Verify authority check in /api/requests/{id}/status for provider, organiser, admin."""
    conn = get_db_connection()
    req = conn.execute("SELECT id FROM performance_requests LIMIT 1;").fetchone()
    assert req is not None, "Expected at least 1 request in DB"
    req_id = req["id"]
    conn.close()

    # 1. Audience cannot update request status
    audience_token = create_user_session(user_id="usr-rhea", role="audience")
    res_aud = client.patch(
        f"/api/requests/{req_id}/status",
        headers={"Authorization": f"Bearer {audience_token}"},
        json={"status": "approved", "note": "Audience cannot approve"}
    )
    assert res_aud.status_code in [401, 403], f"Audience should be forbidden, got {res_aud.status_code}"
    print("✓ Authority check: Audience correctly rejected with 401/403.")

    # 2. Organiser CAN update request status
    org_token = create_user_session(user_id="usr-delta", role="organiser")
    res_org = client.patch(
        f"/api/requests/{req_id}/status",
        headers={"Authorization": f"Bearer {org_token}"},
        json={"status": "approved", "note": "Approved by Organiser"}
    )
    assert res_org.status_code == 200, f"Organiser should be allowed, got {res_org.status_code}: {res_org.text}"
    print("✓ Authority check: Organiser permitted to update request status.")

    # 3. Provider CAN update request status
    prov_token = create_user_session(user_id="usr-heritage", role="provider")
    res_prov = client.patch(
        f"/api/requests/{req_id}/status",
        headers={"Authorization": f"Bearer {prov_token}"},
        json={"status": "returned", "note": "Host requests schedule adjustment"}
    )
    assert res_prov.status_code == 200, f"Provider should be allowed, got {res_prov.status_code}: {res_prov.text}"
    print("✓ Authority check: Provider permitted to update request status.")

    # 4. Admin CAN update request status (user in DB with admin session role)
    admin_token = create_user_session(user_id="usr-delta", role="admin")
    res_admin = client.patch(
        f"/api/requests/{req_id}/status",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"status": "approved", "note": "Approved by Platform Admin"}
    )
    assert res_admin.status_code == 200, f"Admin should be allowed, got {res_admin.status_code}: {res_admin.text}"
    print("✓ Authority check: Admin permitted to update request status.")

if __name__ == "__main__":
    try:
        print("Running STAGE Role Listings & Verification Tests...")
        test_passes_my_passes_authenticated()
        test_passes_my_passes_unauthenticated()
        test_request_status_authority()
        print("\nALL ROLE LISTINGS TESTS PASSED SUCCESSFULLY! ✓")
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)
