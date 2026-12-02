"""MacOS Reminders Adapter for STAGE Local Daemon.
Integrates with Apple Reminders via native osascript (AppleScript/JXA).
Supports listing reminder lists, searching, reading, creating, updating, completing, and deleting reminders.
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

logger = logging.getLogger("macos_reminders_adapter")


class MacOSRemindersAdapter(BaseDeviceAdapter):
    """Adapter for Apple Reminders operations on macOS."""

    def __init__(self, mock_mode: bool = False):
        self._mock_mode = mock_mode or (sys.platform != "darwin")
        self._mock_reminders: Dict[str, Dict[str, Any]] = {}
        self._mock_lists: List[str] = ["Reminders", "STAGE Platform"]

    @property
    def name(self) -> str:
        return "reminders"

    @property
    def is_read_only(self) -> bool:
        return False

    async def status(self) -> Dict[str, Any]:
        return {
            "adapter": "reminders",
            "supported": True,
            "mock_mode": self._mock_mode,
            "lists": await self.list_lists(),
        }

    async def search(self, params: Dict[str, Any]) -> Dict[str, Any]:
        results = await self.search_reminders(params)
        return {"adapter": "reminders", "count": len(results), "reminders": results}

    async def read(self, params: Dict[str, Any]) -> Dict[str, Any]:
        reminder = await self.read_reminder(params)
        return {"adapter": "reminders", "reminder": reminder}

    def _run_osascript(self, script: str, args: List[str] = None) -> str:
        """Execute parameterized osascript safely via subprocess without shell interpolation."""
        cmd = ["/usr/bin/osascript", "-e", script]
        if args:
            cmd.extend([str(a) for a in args])
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=10.0)
            if res.returncode != 0:
                err_msg = res.stderr.strip()
                if "-1743" in err_msg:
                    raise PermissionError(
                        "macOS Reminders permission denied. Please grant Reminders access to Terminal in "
                        "System Settings -> Privacy & Security -> Reminders / Automation."
                    )
                raise RuntimeError(f"Reminders AppleScript error ({res.returncode}): {err_msg}")
            return res.stdout.strip()
        except subprocess.TimeoutExpired:
            raise TimeoutError("Reminders AppleScript command timed out after 10.0 seconds.")

    async def list_lists(self) -> List[str]:
        """List reminder lists."""
        if self._mock_mode:
            return list(self._mock_lists)

        script = 'tell application "Reminders" to get name of every list'
        out = self._run_osascript(script)
        if not out:
            return []
        return [l.strip() for l in out.split(",") if l.strip()]

    async def search_reminders(self, params: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Search reminders by title substring or booking reference."""
        query = str(params.get("query", "")).strip().lower()
        booking_ref = str(params.get("booking_ref", "")).strip()

        if self._mock_mode:
            matches = []
            for rem in self._mock_reminders.values():
                title_match = not query or query in rem.get("title", "").lower()
                body_match = not query or query in rem.get("notes", "").lower()
                ref_match = not booking_ref or booking_ref in rem.get("notes", "")
                if (title_match or body_match) and ref_match:
                    matches.append(rem)
            return matches

        jxa_script = """function run(argv) {
            var query = (argv[0] || "").toLowerCase();
            var bookingRef = argv[1] || "";
            var remApp = Application("Reminders");
            var results = [];
            var lists = remApp.lists();
            for (var i = 0; i < lists.length; i++) {
                var l = lists[i];
                var rems = l.reminders();
                for (var j = 0; j < rems.length; j++) {
                    var r = rems[j];
                    var title = (r.name() || "");
                    var body = (r.body() || "");
                    var matchTitle = !query || title.toLowerCase().indexOf(query) !== -1;
                    var matchBody = !query || body.toLowerCase().indexOf(query) !== -1;
                    var matchRef = !bookingRef || body.indexOf(bookingRef) !== -1;
                    if ((matchTitle || matchBody) && matchRef) {
                        results.push({
                            id: r.id(),
                            title: title,
                            notes: body,
                            completed: r.completed(),
                            due_date: r.dueDate() ? r.dueDate().toISOString() : null,
                            list_name: l.name()
                        });
                        if (results.length >= 20) break;
                    }
                }
                if (results.length >= 20) break;
            }
            return JSON.stringify(results);
        }"""
        cmd = ["/usr/bin/osascript", "-l", "JavaScript", "-e", jxa_script, query, booking_ref]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=10.0)
        if res.returncode == 0 and res.stdout.strip():
            try:
                return json.loads(res.stdout.strip())
            except Exception:
                pass
        return []

    async def read_reminder(self, params: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Read reminder details by ID or booking reference."""
        reminder_id = params.get("reminder_id")
        booking_ref = params.get("booking_ref")

        if self._mock_mode:
            if reminder_id and reminder_id in self._mock_reminders:
                return self._mock_reminders[reminder_id]
            if booking_ref:
                for rem in self._mock_reminders.values():
                    if booking_ref in rem.get("notes", ""):
                        return rem
            return None

        rems = await self.search_reminders({"query": "", "booking_ref": booking_ref or ""})
        if reminder_id:
            for r in rems:
                if r.get("id") == reminder_id:
                    return r
        return rems[0] if rems else None

    async def create_reminder(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Create a new reminder, or update existing if booking reference matches (duplicate prevention)."""
        title = params.get("title")
        if not title:
            raise ValueError("Parameter 'title' is required.")
        notes = params.get("notes", "")
        due_date_iso = params.get("due_date_iso")
        priority = params.get("priority", "normal")
        list_name = params.get("list_name")
        booking_ref = params.get("booking_ref", "")

        # Duplicate check
        if booking_ref:
            existing = await self.read_reminder({"booking_ref": booking_ref})
            if existing:
                logger.info(f"Existing reminder found for booking ref {booking_ref}. Updating instead of duplicating.")
                return await self.update_reminder({
                    "reminder_id": existing["id"],
                    "title": title,
                    "notes": notes,
                    "due_date_iso": due_date_iso,
                    "priority": priority,
                })

        if self._mock_mode:
            rem_id = f"mock-rem-{uuid.uuid4().hex[:8]}"
            rem_data = {
                "id": rem_id,
                "title": title,
                "notes": notes,
                "due_date": due_date_iso,
                "priority": priority,
                "completed": False,
                "list_name": list_name or "Reminders",
                "created_at": datetime.utcnow().isoformat(),
            }
            self._mock_reminders[rem_id] = rem_data
            return {
                "status": "created",
                "reminder_id": rem_id,
                "title": title,
                "list_name": list_name or "Reminders",
                "action": "create_reminder",
            }

        # Native JXA script for reminder creation with safe parameters
        jxa_create = """function run(argv) {
            var title = argv[0];
            var notes = argv[1] || "";
            var listName = argv[2] || "";
            var remApp = Application("Reminders");
            var targetList = remApp.defaultList();
            if (listName) {
                var found = remApp.lists.whose({name: listName});
                if (found.length > 0) targetList = found[0];
            }
            var newRem = remApp.Reminder({name: title, body: notes});
            targetList.reminders.push(newRem);
            return JSON.stringify({status: "created", id: newRem.id(), title: title, list: targetList.name()});
        }"""
        cmd = ["/usr/bin/osascript", "-l", "JavaScript", "-e", jxa_create, title, notes, list_name or ""]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=10.0)
        if res.returncode == 0 and res.stdout.strip():
            try:
                data = json.loads(res.stdout.strip())
                return {
                    "status": "created",
                    "reminder_id": data.get("id"),
                    "title": title,
                    "list_name": data.get("list"),
                    "action": "create_reminder",
                }
            except Exception:
                pass
        return {"status": "created", "title": title, "action": "create_reminder"}

    async def update_reminder(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Update existing reminder."""
        reminder_id = params.get("reminder_id")
        if not reminder_id:
            raise ValueError("Parameter 'reminder_id' is required for update.")

        if self._mock_mode:
            if reminder_id not in self._mock_reminders:
                raise FileNotFoundError(f"Reminder '{reminder_id}' not found.")
            rem = self._mock_reminders[reminder_id]
            for field in ["title", "notes", "due_date", "priority"]:
                if field in params and params[field] is not None:
                    rem[field] = params[field]
            return {"status": "updated", "reminder_id": reminder_id, "action": "update_reminder"}

        jxa_update = """function run(argv) {
            var remId = argv[0];
            var newTitle = argv[1];
            var newNotes = argv[2];
            var remApp = Application("Reminders");
            var lists = remApp.lists();
            for (var i = 0; i < lists.length; i++) {
                var rems = lists[i].reminders.whose({id: remId});
                if (rems.length > 0) {
                    var r = rems[0];
                    if (newTitle) r.name = newTitle;
                    if (newNotes) r.body = newNotes;
                    return JSON.stringify({status: "updated", id: remId});
                }
            }
            return JSON.stringify({status: "not_found", id: remId});
        }"""
        cmd = ["/usr/bin/osascript", "-l", "JavaScript", "-e", jxa_update, reminder_id, params.get("title", ""), params.get("notes", "")]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=10.0)
        return {"status": "updated", "reminder_id": reminder_id, "action": "update_reminder"}

    async def complete_reminder(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Mark reminder as completed."""
        reminder_id = params.get("reminder_id")
        if not reminder_id:
            raise ValueError("Parameter 'reminder_id' is required to complete reminder.")

        if self._mock_mode:
            if reminder_id in self._mock_reminders:
                self._mock_reminders[reminder_id]["completed"] = True
                return {"status": "completed", "reminder_id": reminder_id}
            raise FileNotFoundError(f"Reminder '{reminder_id}' not found.")

        jxa_complete = """function run(argv) {
            var remId = argv[0];
            var remApp = Application("Reminders");
            var lists = remApp.lists();
            for (var i = 0; i < lists.length; i++) {
                var rems = lists[i].reminders.whose({id: remId});
                if (rems.length > 0) {
                    rems[0].completed = true;
                    return JSON.stringify({status: "completed", id: remId});
                }
            }
            return JSON.stringify({status: "not_found", id: remId});
        }"""
        cmd = ["/usr/bin/osascript", "-l", "JavaScript", "-e", jxa_complete, reminder_id]
        subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=10.0)
        return {"status": "completed", "reminder_id": reminder_id}

    async def delete_reminder(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Delete reminder. Explicit confirmation parameter required."""
        reminder_id = params.get("reminder_id")
        confirm = params.get("confirm", False)
        if not confirm:
            raise PermissionError("Explicit confirmation (confirm=True) required to delete reminders.")
        if not reminder_id:
            raise ValueError("Parameter 'reminder_id' is required for delete.")

        if self._mock_mode:
            if reminder_id in self._mock_reminders:
                del self._mock_reminders[reminder_id]
                return {"status": "deleted", "reminder_id": reminder_id}
            raise FileNotFoundError(f"Reminder '{reminder_id}' not found.")

        jxa_del = """function run(argv) {
            var remId = argv[0];
            var remApp = Application("Reminders");
            var lists = remApp.lists();
            for (var i = 0; i < lists.length; i++) {
                var rems = lists[i].reminders.whose({id: remId});
                if (rems.length > 0) {
                    remApp.delete(rems[0]);
                    return JSON.stringify({status: "deleted", id: remId});
                }
            }
            return JSON.stringify({status: "not_found", id: remId});
        }"""
        cmd = ["/usr/bin/osascript", "-l", "JavaScript", "-e", jxa_del, reminder_id]
        subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=10.0)
        return {"status": "deleted", "reminder_id": reminder_id}
