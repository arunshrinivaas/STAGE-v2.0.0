#!/usr/bin/env python3
"""
STAGE — Phase 1.4: Critical Legacy Ownership Authorization Fix Test Suite
Verifies complete removal of legacy display-name authorization fallbacks
and preservation of legitimate owner, admin Bearer, and role-based controls.
"""
import os
import sys
import shutil
import tempfile
import sqlite3
from typing import Dict, Any
from fastapi.testclient import TestClient

# 1. Isolate environment on a temporary database clone
temp_dir = tempfile.mkdtemp(prefix="stage_phase1_4_test_")
temp_db = os.path.join(temp_dir, "stage_phase1_4.db")
shutil.copyfile("backend/stage.db", temp_db)
os.environ["DATABASE_PATH"] = temp_db

from app.database import init_db
init_db()

# 2. Setup test users in temporary database
conn = sqlite3.connect(temp_db)
cursor = conn.cursor()

test_users = [
    ("usr-prov-exact-name", "Heritage Arts Trust", "attacker-exact-venue@evil.com", "provider"),
    ("usr-org-exact-cause", "Compassion Arts Collective", "attacker-exact-event@evil.com", "organiser"),
    ("usr-prov-partial", "Art", "attacker-partial@evil.com", "provider"),
    ("usr-prov-spoof-email", "Spoof Provider", "priya@heritagestages.fake.com", "provider"),
    ("usr-prov-ordinary", "Ordinary Provider", "ordinary-prov@stage.live", "provider"),
    ("usr-org-ordinary", "Ordinary Organiser", "ordinary-org@stage.live", "organiser"),
    ("usr-admin-user", "Platform Administrator", "admin-p14-test@stage.live", "admin"),
    ("usr-test-performer", "Performer User", "performer@stage.live", "performer"),
    ("usr-test-audience", "Audience User", "audience@stage.live", "audience"),
]

for uid, name, email, role in test_users:
    cursor.execute("""
    INSERT OR IGNORE INTO users (id, name, email, role)
    VALUES (?, ?, ?, ?);
    """, (uid, name, email, role))

conn.commit()
conn.close()

from app.main import app
from app.services.auth import create_user_session
client = TestClient(app)

def run_phase1_4_adversarial_suite():
    print("========================================================================")
    print("RUNNING PHASE 1.4: CRITICAL LEGACY OWNERSHIP AUTHORIZATION TEST SUITE")
    print("========================================================================")

    # Generate Bearer tokens
    tok_exact_venue = create_user_session("usr-prov-exact-name", "provider")
    tok_exact_event = create_user_session("usr-org-exact-cause", "organiser")
    tok_partial = create_user_session("usr-prov-partial", "provider")
    tok_spoof_email = create_user_session("usr-prov-spoof-email", "provider")
    tok_ordinary_prov = create_user_session("usr-prov-ordinary", "provider")
    tok_ordinary_org = create_user_session("usr-org-ordinary", "organiser")
    tok_admin = create_user_session("usr-admin-user", "admin")
    tok_performer = create_user_session("usr-test-performer", "performer")
    tok_audience = create_user_session("usr-test-audience", "audience")
    tok_legit_prov = create_user_session("usr-heritage", "provider")      # owner of venue-02
    tok_legit_org = create_user_session("usr-delta", "organiser")          # owner of evt-01
    tok_admin_expired = create_user_session("usr-admin-user", "admin", expires_in_days=-1)

    # Fetch reference payloads
    res_v1 = client.get("/api/venues").json()
    v1_ref = next(v for v in res_v1 if v["id"] == "venue-01")
    v2_ref = next(v for v in res_v1 if v["id"] == "venue-02")
    v3_ref = next(v for v in res_v1 if v["id"] == "venue-03")

    venue_payload_v1 = {
        "name": "The Vault Amphitheater (Tampered)",
        "venueType": v1_ref["venueType"],
        "location": v1_ref["location"],
        "capacity": v1_ref["capacity"],
        "host": v1_ref["host"],
        "amenities": ["PA Soundboard"],
        "suitableCategories": ["Music"]
    }

    venue_payload_v2 = {
        "name": "The Heritage Mill Loft (Legitimate Owner Edit)",
        "venueType": v2_ref["venueType"],
        "location": v2_ref["location"],
        "capacity": v2_ref["capacity"],
        "host": v2_ref["host"],
        "amenities": ["Sprung Floor"],
        "suitableCategories": ["Dance"]
    }

    venue_payload_v3 = {
        "name": "The Sunken Garden Pavilion (Admin Recovered)",
        "venueType": v3_ref["venueType"],
        "location": v3_ref["location"],
        "capacity": v3_ref["capacity"],
        "host": v3_ref["host"],
        "amenities": ["Acoustics"],
        "suitableCategories": ["Music"]
    }

    event_payload_e1 = {
        "title": "Raag & Rhythm: Hindustani Classical (Legitimate Owner Edit)",
        "art_form": "Music",
        "sub_genre": "Hindustani Classical",
        "date": "2026-11-28",
        "time": "19:00",
        "venue_id": "venue-01",
        "venue_name": "The Vault Amphitheater",
        "city": "Mumbai",
        "total_seats": 100,
        "price_label": "₹500",
        "description": "Updated by legitimate organiser",
        "event_model": "model_1_commercial",
        "ticketing_type": "paid_pass"
    }

    event_payload_e2 = {
        "title": "Shadows in Concrete (Admin Recovered)",
        "art_form": "Dance",
        "sub_genre": "Kathak",
        "date": "2026-11-28",
        "time": "19:00",
        "venue_id": "venue-01",
        "venue_name": "The Vault Amphitheater",
        "city": "Mumbai",
        "total_seats": 100,
        "price_label": "₹450",
        "description": "Admin recovered description",
        "event_model": "model_1_commercial",
        "ticketing_type": "paid_pass"
    }

    event_payload_e3 = {
        "title": "The Unspoken Monologues (Tampered by Exact Name)",
        "art_form": "Theatre",
        "sub_genre": "Drama",
        "date": "2026-11-28",
        "time": "19:00",
        "venue_id": "venue-01",
        "venue_name": "The Vault Amphitheater",
        "city": "Mumbai",
        "total_seats": 100,
        "price_label": "₹450",
        "description": "Exploit test",
        "event_model": "model_1_commercial",
        "ticketing_type": "paid_pass"
    }

    # --- A. Register user with exact venue owner display name. Expect HTTP 403 ---
    r_a = client.put("/api/venues/venue-01", json=venue_payload_v1, headers={"Authorization": f"Bearer {tok_exact_venue}"})
    assert r_a.status_code == 403, f"A failed: Expected 403 for exact venue name attacker, got {r_a.status_code}"
    print("✓ Test A: Attacker with exact venue host display name strictly rejected (HTTP 403 Forbidden)")

    # --- B. Register user with exact event cause display name. Expect HTTP 403 ---
    r_b = client.put("/api/events/evt-03", json=event_payload_e3, headers={"Authorization": f"Bearer {tok_exact_event}"})
    assert r_b.status_code == 403, f"B failed: Expected 403 for exact event cause name attacker, got {r_b.status_code}"
    print("✓ Test B: Attacker with exact event cause display name strictly rejected (HTTP 403 Forbidden)")

    # --- C. Try partial-name and email-domain spoofing. Expect HTTP 403 ---
    r_c1 = client.put("/api/venues/venue-01", json=venue_payload_v1, headers={"Authorization": f"Bearer {tok_partial}"})
    assert r_c1.status_code == 403, f"C1 failed: Expected 403 for partial name attacker, got {r_c1.status_code}"
    r_c2 = client.put("/api/venues/venue-01", json=venue_payload_v1, headers={"Authorization": f"Bearer {tok_spoof_email}"})
    assert r_c2.status_code == 403, f"C2 failed: Expected 403 for spoofed email domain, got {r_c2.status_code}"
    print("✓ Test C: Partial-name and email-domain spoofing strictly rejected (HTTP 403 Forbidden)")

    # --- D. Attempt modification of NULL-owner legacy venue as ordinary provider. Expect HTTP 403 ---
    r_d = client.put("/api/venues/venue-03", json=venue_payload_v3, headers={"Authorization": f"Bearer {tok_ordinary_prov}"})
    assert r_d.status_code == 403, f"D failed: Expected 403 for ordinary provider on NULL-owner venue, got {r_d.status_code}"
    print("✓ Test D: Modification of NULL-owner legacy venue by ordinary provider rejected (HTTP 403 Forbidden)")

    # --- E. Attempt modification of NULL-owner legacy event as ordinary organiser. Expect HTTP 403 ---
    r_e = client.put("/api/events/evt-02", json=event_payload_e2, headers={"Authorization": f"Bearer {tok_ordinary_org}"})
    assert r_e.status_code == 403, f"E failed: Expected 403 for ordinary organiser on NULL-owner event, got {r_e.status_code}"
    print("✓ Test E: Modification of NULL-owner legacy event by ordinary organiser rejected (HTTP 403 Forbidden)")

    # --- F. Attempt modification of both resources using legitimate admin Bearer session. Expect HTTP 200 ---
    r_f_venue = client.put("/api/venues/venue-03", json=venue_payload_v3, headers={"Authorization": f"Bearer {tok_admin}"})
    assert r_f_venue.status_code == 200, f"F (venue) failed: Expected 200 for admin Bearer, got {r_f_venue.status_code}: {r_f_venue.text}"
    assert "Admin Recovered" in r_f_venue.json()["name"]

    r_f_event = client.put("/api/events/evt-02", json=event_payload_e2, headers={"Authorization": f"Bearer {tok_admin}"})
    assert r_f_event.status_code == 200, f"F (event) failed: Expected 200 for admin Bearer, got {r_f_event.status_code}: {r_f_event.text}"
    assert "Admin Recovered" in r_f_event.json()["title"]
    print("✓ Test F: Modification of NULL-owner resources by legitimate admin Bearer session succeeded (HTTP 200 OK)")

    # --- G. Verify legitimate owners can still modify their own assigned resources ---
    r_g_venue = client.put("/api/venues/venue-02", json=venue_payload_v2, headers={"Authorization": f"Bearer {tok_legit_prov}"})
    assert r_g_venue.status_code == 200, f"G (venue) failed: Expected 200 for legitimate venue owner, got {r_g_venue.status_code}: {r_g_venue.text}"
    assert "Legitimate Owner Edit" in r_g_venue.json()["name"]

    r_g_event = client.put("/api/events/evt-01", json=event_payload_e1, headers={"Authorization": f"Bearer {tok_legit_org}"})
    assert r_g_event.status_code == 200, f"G (event) failed: Expected 200 for legitimate event owner, got {r_g_event.status_code}: {r_g_event.text}"
    assert "Legitimate Owner Edit" in r_g_event.json()["title"]
    print("✓ Test G: Legitimate assigned owners successfully modify their own resources (HTTP 200 OK)")

    # --- H. Verify wrong-role and unauthenticated requests remain rejected ---
    # Unauthenticated requests return 401
    r_h_unauth_v = client.put("/api/venues/venue-02", json=venue_payload_v2)
    assert r_h_unauth_v.status_code == 401, f"H (unauth venue) failed: Expected 401, got {r_h_unauth_v.status_code}"
    r_h_unauth_e = client.put("/api/events/evt-01", json=event_payload_e1)
    assert r_h_unauth_e.status_code == 401, f"H (unauth event) failed: Expected 401, got {r_h_unauth_e.status_code}"

    # Wrong-role requests return 403
    r_h_wrong_v = client.put("/api/venues/venue-02", json=venue_payload_v2, headers={"Authorization": f"Bearer {tok_performer}"})
    assert r_h_wrong_v.status_code == 403, f"H (wrong role venue) failed: Expected 403, got {r_h_wrong_v.status_code}"
    r_h_wrong_e = client.put("/api/events/evt-01", json=event_payload_e1, headers={"Authorization": f"Bearer {tok_audience}"})
    assert r_h_wrong_e.status_code == 403, f"H (wrong role event) failed: Expected 403, got {r_h_wrong_e.status_code}"

    # Spoofed admin header without secret returns 403
    r_h_spoof_hdr = client.post("/api/venues", json=venue_payload_v1, headers={"X-STAGE-Role": "admin"})
    assert r_h_spoof_hdr.status_code == 403, f"H (spoofed header) failed: Expected 403, got {r_h_spoof_hdr.status_code}"

    # Expired admin Bearer token returns 401
    r_h_expired_admin = client.put("/api/venues/venue-03", json=venue_payload_v3, headers={"Authorization": f"Bearer {tok_admin_expired}"})
    assert r_h_expired_admin.status_code == 401, f"H (expired admin) failed: Expected 401, got {r_h_expired_admin.status_code}"
    print("✓ Test H: Wrong-role (403), unauthenticated (401), spoofed header (403), and expired admin (401) strictly rejected")

    print("\n========================================================================")
    print("ALL PHASE 1.4 ADVERSARIAL & REGRESSION TESTS PASSED (100% SUCCESS)!")
    print("========================================================================")

if __name__ == "__main__":
    try:
        run_phase1_4_adversarial_suite()
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)
