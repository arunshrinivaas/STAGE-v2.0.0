"""STAGE Unified Context Gateway (UCG) — Native macOS Integration & Benchmark Test.
Directly exercises macOS native productivity adapters (Apple Calendar, Reminders, Notes)
using osascript (AppleScript/JXA), records operation latency, and cleans up test artifacts.
"""

import asyncio
import json
import logging
import sys
import time
import uuid

from daemon.adapters.macos_calendar import MacOSCalendarAdapter
from daemon.adapters.macos_reminders import MacOSRemindersAdapter
from daemon.adapters.macos_notes import MacOSNotesAdapter
from daemon.system_info import detect_device_capabilities

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("native_macos_test")


async def run_native_benchmarks():
    print("\n=======================================================")
    print("STAGE UCG — Real Native macOS Integration & Benchmarks")
    print("=======================================================\n")

    # 1. System Capabilities
    t0 = time.time()
    caps = detect_device_capabilities()
    detect_ms = (time.time() - t0) * 1000
    print(f"✓ Detected Platform: {caps.get('platform')}")
    print(f"✓ OS Version: {caps.get('os_version')}")
    print(f"✓ Architecture: {caps.get('architecture')}")
    print(f"✓ Detection Latency: {detect_ms:.2f}ms\n")

    test_ref = f"BK-NAT-{uuid.uuid4().hex[:6]}"
    results = {}

    # 2. Apple Calendar Adapter (Native)
    print("--- [1/3] Testing Native Apple Calendar Adapter ---")
    cal_adapter = MacOSCalendarAdapter(mock_mode=False)
    try:
        # List
        t0 = time.time()
        cals = await cal_adapter.list_calendars()
        list_cal_ms = (time.time() - t0) * 1000
        print(f"  • Listed {len(cals)} native calendars in {list_cal_ms:.1f}ms: {cals[:3]}")

        # Create
        t0 = time.time()
        created = await cal_adapter.create_event({
            "title": f"STAGE Live Native Benchmark ({test_ref})",
            "start_iso": "2026-12-05T19:00:00",
            "end_iso": "2026-12-05T21:00:00",
            "location": "Vault Arena Main Hall",
            "description": f"Benchmark event for STAGE UCG.\nRef: {test_ref}",
            "booking_ref": test_ref,
        })
        create_cal_ms = (time.time() - t0) * 1000
        cal_id = created.get("event_id")
        print(f"  • Created event (UID: {cal_id}) in {create_cal_ms:.1f}ms")

        # Duplicate update
        t0 = time.time()
        dup_updated = await cal_adapter.create_event({
            "title": f"STAGE Live Native Benchmark Updated ({test_ref})",
            "start_iso": "2026-12-05T19:00:00",
            "end_iso": "2026-12-05T21:00:00",
            "location": "Vault Arena Main Hall (Revised)",
            "description": f"Benchmark event for STAGE UCG.\nRef: {test_ref}",
            "booking_ref": test_ref,
        })
        dup_cal_ms = (time.time() - t0) * 1000
        print(f"  • Duplicate detection -> update in {dup_cal_ms:.1f}ms (Status: {dup_updated.get('status')})")

        # Delete cleanup
        t0 = time.time()
        del_res = await cal_adapter.delete_event({"event_id": cal_id, "confirm": True})
        del_cal_ms = (time.time() - t0) * 1000
        print(f"  • Cleaned up test event in {del_cal_ms:.1f}ms")

        results["calendar"] = {
            "status": "PASS",
            "list_ms": round(list_cal_ms, 2),
            "create_ms": round(create_cal_ms, 2),
            "update_ms": round(dup_cal_ms, 2),
            "delete_ms": round(del_cal_ms, 2),
        }
    except Exception as e:
        print(f"  ✗ Calendar test error: {e}")
        results["calendar"] = {"status": "FAIL", "error": str(e)}

    # 3. Apple Reminders Adapter (Native)
    print("\n--- [2/3] Testing Native Apple Reminders Adapter ---")
    rem_adapter = MacOSRemindersAdapter(mock_mode=False)
    try:
        # List
        t0 = time.time()
        lists = await rem_adapter.list_lists()
        list_rem_ms = (time.time() - t0) * 1000
        print(f"  • Listed {len(lists)} reminder lists in {list_rem_ms:.1f}ms: {lists[:3]}")

        # Create
        t0 = time.time()
        created = await rem_adapter.create_reminder({
            "title": f"STAGE Benchmark Reminder ({test_ref})",
            "notes": f"Reminder test for STAGE.\nRef: {test_ref}",
            "due_date_iso": "2026-12-05T17:00:00",
            "priority": 1,
            "booking_ref": test_ref,
        })
        create_rem_ms = (time.time() - t0) * 1000
        rem_id = created.get("reminder_id")
        print(f"  • Created reminder (ID: {rem_id}) in {create_rem_ms:.1f}ms")

        # Update
        t0 = time.time()
        up_res = await rem_adapter.update_reminder({
            "reminder_id": rem_id,
            "title": f"STAGE Benchmark Reminder Updated ({test_ref})",
            "priority": 2,
        })
        up_rem_ms = (time.time() - t0) * 1000
        print(f"  • Updated reminder in {up_rem_ms:.1f}ms")

        # Complete
        t0 = time.time()
        comp_res = await rem_adapter.complete_reminder({"reminder_id": rem_id})
        comp_rem_ms = (time.time() - t0) * 1000
        print(f"  • Completed reminder in {comp_rem_ms:.1f}ms")

        # Delete cleanup
        t0 = time.time()
        del_res = await rem_adapter.delete_reminder({"reminder_id": rem_id, "confirm": True})
        del_rem_ms = (time.time() - t0) * 1000
        print(f"  • Cleaned up test reminder in {del_rem_ms:.1f}ms")

        results["reminders"] = {
            "status": "PASS",
            "list_ms": round(list_rem_ms, 2),
            "create_ms": round(create_rem_ms, 2),
            "update_ms": round(up_rem_ms, 2),
            "complete_ms": round(comp_rem_ms, 2),
            "delete_ms": round(del_rem_ms, 2),
        }
    except Exception as e:
        print(f"  ✗ Reminders test error: {e}")
        results["reminders"] = {"status": "FAIL", "error": str(e)}

    # 4. Apple Notes Adapter (Native)
    print("\n--- [3/3] Testing Native Apple Notes Adapter ---")
    notes_adapter = MacOSNotesAdapter(mock_mode=False)
    try:
        # Search
        t0 = time.time()
        existing = await notes_adapter.search_notes({"query": "STAGE"})
        search_notes_ms = (time.time() - t0) * 1000
        print(f"  • Searched notes (found {len(existing)}) in {search_notes_ms:.1f}ms")

        # Create
        t0 = time.time()
        created = await notes_adapter.create_note({
            "name": f"STAGE Dossier Benchmark ({test_ref})",
            "body": f"<h1>STAGE Booking Dossier</h1><p>Event Benchmark.<br/>Ref: {test_ref}</p>",
            "booking_ref": test_ref,
        })
        create_notes_ms = (time.time() - t0) * 1000
        note_id = created.get("note_id")
        print(f"  • Created note (ID: {note_id}) in {create_notes_ms:.1f}ms")

        # Read
        t0 = time.time()
        read_note = await notes_adapter.read_note({"note_id": note_id})
        read_notes_ms = (time.time() - t0) * 1000
        print(f"  • Read note content in {read_notes_ms:.1f}ms")

        # Delete cleanup
        t0 = time.time()
        del_res = await notes_adapter.delete_note({"note_id": note_id, "confirm": True})
        del_notes_ms = (time.time() - t0) * 1000
        print(f"  • Cleaned up test note in {del_notes_ms:.1f}ms")

        results["notes"] = {
            "status": "PASS",
            "search_ms": round(search_notes_ms, 2),
            "create_ms": round(create_notes_ms, 2),
            "read_ms": round(read_notes_ms, 2),
            "delete_ms": round(del_notes_ms, 2),
        }
    except Exception as e:
        print(f"  ✗ Notes test error: {e}")
        results["notes"] = {"status": "FAIL", "error": str(e)}

    # Summary
    print("\n=======================================================")
    print("STAGE UCG Native macOS Benchmark Summary")
    print("=======================================================")
    print(json.dumps(results, indent=2))
    all_passed = all(r.get("status") == "PASS" for r in results.values())
    print(f"\nFinal Verdict: {'ALL NATIVE TESTS PASSED (100%)' if all_passed else 'SOME TESTS FAILED'}")
    return 0 if all_passed else 1


if __name__ == "__main__":
    code = asyncio.run(run_native_benchmarks())
    sys.exit(code)
