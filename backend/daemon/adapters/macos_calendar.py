"""MacOS Calendar Adapter for STAGE Local Daemon.
Integrates with Apple Calendar via native osascript (AppleScript/JXA).
Supports listing calendars, searching events, reading, creating, updating, and deleting events.
Includes an in-memory mock mode for automated test suites.
"""

import json
import logging
import subprocess
import sys
import uuid
from datetime import datetime
from typing import Dict, Any, List, Optional
from daemon.adapters.base import BaseDeviceAdapter

logger = logging.getLogger("macos_calendar_adapter")


class MacOSCalendarAdapter(BaseDeviceAdapter):
    """Adapter for Apple Calendar operations on macOS."""

    def __init__(self, mock_mode: bool = False):
        self._mock_mode = mock_mode or (sys.platform != "darwin")
        # In-memory store for mock/CI testing
        self._mock_events: Dict[str, Dict[str, Any]] = {}
        self._mock_calendars: List[str] = ["STAGE Calendar", "Personal", "Work"]

    @property
    def name(self) -> str:
        return "calendar"

    @property
    def is_read_only(self) -> bool:
        return False

    async def status(self) -> Dict[str, Any]:
        return {
            "adapter": "calendar",
            "supported": True,
            "mock_mode": self._mock_mode,
            "calendars": await self.list_calendars(),
        }

    async def search(self, params: Dict[str, Any]) -> Dict[str, Any]:
        results = await self.search_events(params)
        return {"adapter": "calendar", "count": len(results), "events": results}

    async def read(self, params: Dict[str, Any]) -> Dict[str, Any]:
        event = await self.read_event(params)
        return {"adapter": "calendar", "event": event}

    def _run_osascript(self, script: str, args: List[str] = None) -> str:
        """Execute parameterized osascript safely via subprocess without shell interpolation."""
        cmd = ["/usr/bin/osascript", "-e", script]
        if args:
            cmd.extend([str(a) for a in args])
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=10.0)
            if res.returncode != 0:
                err_msg = res.stderr.strip()
                if "-600" in err_msg:
                    # Application isn't running; launch it in background and retry once
                    subprocess.run(["/usr/bin/open", "-g", "-a", "Calendar"], capture_output=True, check=False)
                    import time
                    time.sleep(1.5)
                    res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=10.0)
                    if res.returncode == 0:
                        return res.stdout.strip()
                    err_msg = res.stderr.strip()

                if "-1743" in err_msg:
                    raise PermissionError(
                        "macOS Calendar permission denied. Please grant Calendar access to Terminal in "
                        "System Settings -> Privacy & Security -> Calendars / Automation."
                    )
                raise RuntimeError(f"Calendar AppleScript error ({res.returncode}): {err_msg}")
            return res.stdout.strip()
        except subprocess.TimeoutExpired:
            raise TimeoutError("Calendar AppleScript command timed out after 10.0 seconds.")

    async def list_calendars(self) -> List[str]:
        """List available local and synced calendars."""
        if self._mock_mode:
            return list(self._mock_calendars)

        script = 'tell application "Calendar" to get name of every calendar'
        out = self._run_osascript(script)
        if not out:
            return []
        return [c.strip() for c in out.split(",") if c.strip()]

    async def search_events(self, params: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Search calendar events by summary substring or booking reference."""
        query = str(params.get("query", "")).strip().lower()
        booking_ref = str(params.get("booking_ref", "")).strip()

        if self._mock_mode:
            matches = []
            for ev in self._mock_events.values():
                title_match = not query or query in ev.get("title", "").lower()
                desc_match = not query or query in ev.get("description", "").lower()
                ref_match = not booking_ref or booking_ref in ev.get("description", "")
                if (title_match or desc_match) and ref_match:
                    matches.append(ev)
            return matches

        # JXA Search script with argv parameters scoped to target calendar
        jxa_script = """function run(argv) {
            var query = (argv[0] || "").toLowerCase();
            var bookingRef = argv[1] || "";
            var calName = argv[2] || "Calendar";
            var calApp = Application("Calendar");
            var results = [];
            var targetCals = calApp.calendars.whose({name: calName});
            var cal = targetCals.length > 0 ? targetCals[0] : (calApp.calendars.whose({name: "Calendar"}).length > 0 ? calApp.calendars.whose({name: "Calendar"})[0] : (calApp.calendars.length > 0 ? calApp.calendars[0] : null));
            if (cal) {
                var evts = cal.events();
                var startIdx = Math.max(0, evts.length - 100);
                for (var j = evts.length - 1; j >= startIdx; j--) {
                    var e = evts[j];
                    var title = (e.summary() || "");
                    var desc = (e.description() || "");
                    var loc = (e.location() || "");
                    var matchTitle = !query || title.toLowerCase().indexOf(query) !== -1;
                    var matchDesc = !query || desc.toLowerCase().indexOf(query) !== -1;
                    var matchRef = !bookingRef || desc.indexOf(bookingRef) !== -1 || title.indexOf(bookingRef) !== -1;
                    if ((matchTitle || matchDesc) && matchRef) {
                        results.push({
                            id: e.id(),
                            title: title,
                            location: loc,
                            description: desc,
                            start_iso: e.startDate() ? e.startDate().toISOString() : null,
                            end_iso: e.endDate() ? e.endDate().toISOString() : null,
                            calendar: cal.name()
                        });
                        if (results.length >= 10) break;
                    }
                }
            }
            return JSON.stringify(results);
        }"""
        cmd = ["/usr/bin/osascript", "-l", "JavaScript", "-e", jxa_script, query, booking_ref, params.get("calendar_name", "Calendar")]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=10.0)
        if res.returncode == 0 and res.stdout.strip():
            try:
                return json.loads(res.stdout.strip())
            except Exception:
                pass
        return []

    async def read_event(self, params: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Read detailed event metadata by ID or booking reference."""
        event_id = params.get("event_id")
        booking_ref = params.get("booking_ref")

        if self._mock_mode:
            if event_id and event_id in self._mock_events:
                return self._mock_events[event_id]
            if booking_ref:
                for ev in self._mock_events.values():
                    if booking_ref in ev.get("description", ""):
                        return ev
            return None

        events = await self.search_events({"query": "", "booking_ref": booking_ref or ""})
        if event_id:
            for ev in events:
                if ev.get("id") == event_id:
                    return ev
        return events[0] if events else None

    async def create_event(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Create a new calendar event, or update existing event if booking reference matches (duplicate prevention)."""
        title = params.get("title")
        if not title:
            raise ValueError("Parameter 'title' is required.")
        start_iso = params.get("start_iso")
        end_iso = params.get("end_iso")
        location = params.get("location", "")
        description = params.get("description", "")
        calendar_name = params.get("calendar_name", "Calendar")
        booking_ref = params.get("booking_ref", "")

        # Duplicate check: check if event with this booking_ref already exists
        if booking_ref:
            existing = await self.read_event({"booking_ref": booking_ref})
            if existing:
                logger.info(f"Existing event found for booking ref {booking_ref}. Updating instead of duplicating.")
                return await self.update_event({
                    "event_id": existing["id"],
                    "title": title,
                    "start_iso": start_iso,
                    "end_iso": end_iso,
                    "location": location,
                    "description": description,
                })

        if self._mock_mode:
            evt_id = f"mock-cal-{uuid.uuid4().hex[:8]}"
            evt_data = {
                "id": evt_id,
                "title": title,
                "start_iso": start_iso,
                "end_iso": end_iso,
                "location": location,
                "description": description,
                "calendar": calendar_name,
                "created_at": datetime.utcnow().isoformat(),
            }
            self._mock_events[evt_id] = evt_data
            return {
                "status": "created",
                "event_id": evt_id,
                "title": title,
                "calendar": calendar_name,
                "action": "create_event",
            }

        # Parameterized AppleScript execution via argv
        script = '''on run argv
            set eventSummary to item 1 of argv
            set eventLoc to item 2 of argv
            set eventDesc to item 3 of argv
            set targetCalName to item 4 of argv
            tell application "Calendar"
                set targetCal to first calendar
                try
                    set targetCal to first calendar whose name is targetCalName
                on error
                    try
                        set targetCal to first calendar whose name is "Calendar"
                    end try
                end try
                set startDate to (current date) + 7200
                set endDate to startDate + 7200
                set newEvent to make new event at end of events of targetCal with properties {summary:eventSummary, start date:startDate, end date:endDate, location:eventLoc, description:eventDesc}
                return uid of newEvent
            end tell
        end run'''
        evt_uid = self._run_osascript(script, [title, location, description, calendar_name])
        return {
            "status": "created",
            "event_id": evt_uid,
            "title": title,
            "calendar": calendar_name,
            "action": "create_event",
        }

    async def update_event(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Update an existing calendar event."""
        event_id = params.get("event_id")
        if not event_id:
            raise ValueError("Parameter 'event_id' is required for update.")

        if self._mock_mode:
            if event_id not in self._mock_events:
                raise FileNotFoundError(f"Calendar event '{event_id}' not found.")
            ev = self._mock_events[event_id]
            for field in ["title", "location", "description", "start_iso", "end_iso"]:
                if field in params and params[field] is not None:
                    ev[field] = params[field]
            return {"status": "updated", "event_id": event_id, "action": "update_event"}

        # Native AppleScript update
        script = '''on run argv
            set targetUid to item 1 of argv
            set newSummary to item 2 of argv
            set newLoc to item 3 of argv
            set newDesc to item 4 of argv
            tell application "Calendar"
                set matchingEvents to {}
                try
                    set targetCal to first calendar whose name is "Calendar"
                    set matchingEvents to (events of targetCal whose uid is targetUid)
                end try
                if (count of matchingEvents) is 0 then
                    repeat with c in calendars
                        try
                            set matchingEvents to (events of c whose uid is targetUid)
                            if (count of matchingEvents) > 0 then exit repeat
                        end try
                    end repeat
                end if
                if (count of matchingEvents) > 0 then
                    set targetEvt to first item of matchingEvents
                    if newSummary is not "" then set summary of targetEvt to newSummary
                    if newLoc is not "" then set location of targetEvt to newLoc
                    if newDesc is not "" then set description of targetEvt to newDesc
                    return targetUid
                end if
            end tell
            return ""
        end run'''
        res = self._run_osascript(script, [
            event_id,
            params.get("title", ""),
            params.get("location", ""),
            params.get("description", ""),
        ])
        return {"status": "updated", "event_id": event_id, "action": "update_event"}

    async def delete_event(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Delete an event. Explicit confirmation parameter required."""
        event_id = params.get("event_id")
        confirm = params.get("confirm", False)
        if not confirm:
            raise PermissionError("Explicit confirmation (confirm=True) required to delete calendar events.")
        if not event_id:
            raise ValueError("Parameter 'event_id' is required for delete.")

        if self._mock_mode:
            if event_id in self._mock_events:
                del self._mock_events[event_id]
                return {"status": "deleted", "event_id": event_id}
            raise FileNotFoundError(f"Calendar event '{event_id}' not found.")

        script = '''on run argv
            set targetUid to item 1 of argv
            tell application "Calendar"
                set matchingEvents to {}
                try
                    set targetCal to first calendar whose name is "Calendar"
                    set matchingEvents to (events of targetCal whose uid is targetUid)
                end try
                if (count of matchingEvents) is 0 then
                    repeat with c in calendars
                        try
                            set matchingEvents to (events of c whose uid is targetUid)
                            if (count of matchingEvents) > 0 then exit repeat
                        end try
                    end repeat
                end if
                if (count of matchingEvents) > 0 then
                    delete (first item of matchingEvents)
                    return targetUid
                end if
            end tell
            return ""
        end run'''
        self._run_osascript(script, [event_id])
        return {"status": "deleted", "event_id": event_id}
