"""MacOS Notes Adapter for STAGE Local Daemon.
Integrates with Apple Notes via native osascript (AppleScript/JXA).
Supports searching, reading, creating, updating, and deleting notes.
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

logger = logging.getLogger("macos_notes_adapter")


class MacOSNotesAdapter(BaseDeviceAdapter):
    """Adapter for Apple Notes operations on macOS."""

    def __init__(self, mock_mode: bool = False):
        self._mock_mode = mock_mode or (sys.platform != "darwin")
        self._mock_notes: Dict[str, Dict[str, Any]] = {}

    @property
    def name(self) -> str:
        return "notes"

    @property
    def is_read_only(self) -> bool:
        return False

    async def status(self) -> Dict[str, Any]:
        return {
            "adapter": "notes",
            "supported": True,
            "mock_mode": self._mock_mode,
        }

    async def search(self, params: Dict[str, Any]) -> Dict[str, Any]:
        results = await self.search_notes(params)
        return {"adapter": "notes", "count": len(results), "notes": results}

    async def read(self, params: Dict[str, Any]) -> Dict[str, Any]:
        note = await self.read_note(params)
        return {"adapter": "notes", "note": note}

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
                        "macOS Notes permission denied. Please grant Notes access to Terminal in "
                        "System Settings -> Privacy & Security -> Automation."
                    )
                raise RuntimeError(f"Notes AppleScript error ({res.returncode}): {err_msg}")
            return res.stdout.strip()
        except subprocess.TimeoutExpired:
            raise TimeoutError("Notes AppleScript command timed out after 10.0 seconds.")

    async def search_notes(self, params: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Search notes by title/body substring or booking reference."""
        query = str(params.get("query", "")).strip().lower()
        booking_ref = str(params.get("booking_ref", "")).strip()

        if self._mock_mode:
            matches = []
            for n in self._mock_notes.values():
                name_match = not query or query in n.get("name", "").lower()
                body_match = not query or query in n.get("body", "").lower()
                ref_match = not booking_ref or booking_ref in n.get("body", "") or booking_ref in n.get("name", "")
                if (name_match or body_match) and ref_match:
                    matches.append(n)
            return matches

        jxa_search = """function run(argv) {
            var query = (argv[0] || "").toLowerCase();
            var bookingRef = argv[1] || "";
            var notesApp = Application("Notes");
            var results = [];
            var folders = notesApp.folders();
            for (var i = 0; i < folders.length; i++) {
                var f = folders[i];
                var nts = f.notes();
                for (var j = 0; j < nts.length; j++) {
                    var n = nts[j];
                    var name = (n.name() || "");
                    var body = (n.body() || "");
                    var matchName = !query || name.toLowerCase().indexOf(query) !== -1;
                    var matchBody = !query || body.toLowerCase().indexOf(query) !== -1;
                    var matchRef = !bookingRef || body.indexOf(bookingRef) !== -1 || name.indexOf(bookingRef) !== -1;
                    if ((matchName || matchBody) && matchRef) {
                        results.push({
                            id: n.id(),
                            name: name,
                            body_preview: body.substring(0, 300),
                            folder: f.name(),
                            modified_at: n.modificationDate() ? n.modificationDate().toISOString() : null
                        });
                        if (results.length >= 20) break;
                    }
                }
                if (results.length >= 20) break;
            }
            return JSON.stringify(results);
        }"""
        cmd = ["/usr/bin/osascript", "-l", "JavaScript", "-e", jxa_search, query, booking_ref]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=10.0)
        if res.returncode == 0 and res.stdout.strip():
            try:
                return json.loads(res.stdout.strip())
            except Exception:
                pass
        return []

    async def read_note(self, params: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Read full note body by ID or booking reference."""
        note_id = params.get("note_id")
        booking_ref = params.get("booking_ref")

        if self._mock_mode:
            if note_id and note_id in self._mock_notes:
                return self._mock_notes[note_id]
            if booking_ref:
                for n in self._mock_notes.values():
                    if booking_ref in n.get("body", "") or booking_ref in n.get("name", ""):
                        return n
            return None

        # JXA read note
        jxa_read = """function run(argv) {
            var noteId = argv[0] || "";
            var bookingRef = argv[1] || "";
            var notesApp = Application("Notes");
            var folders = notesApp.folders();
            for (var i = 0; i < folders.length; i++) {
                var f = folders[i];
                var nts = f.notes();
                for (var j = 0; j < nts.length; j++) {
                    var n = nts[j];
                    if (noteId && n.id() === noteId) {
                        return JSON.stringify({id: n.id(), name: n.name(), body: n.body(), folder: f.name()});
                    }
                    if (bookingRef && (n.body().indexOf(bookingRef) !== -1 || n.name().indexOf(bookingRef) !== -1)) {
                        return JSON.stringify({id: n.id(), name: n.name(), body: n.body(), folder: f.name()});
                    }
                }
            }
            return "null";
        }"""
        cmd = ["/usr/bin/osascript", "-l", "JavaScript", "-e", jxa_read, note_id or "", booking_ref or ""]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=10.0)
        if res.returncode == 0 and res.stdout.strip() and res.stdout.strip() != "null":
            try:
                return json.loads(res.stdout.strip())
            except Exception:
                pass
        return None

    async def create_note(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Create a new note or update existing if booking reference matches (duplicate prevention)."""
        name = params.get("name")
        if not name:
            raise ValueError("Parameter 'name' (note title) is required.")
        body = params.get("body", "")
        folder_name = params.get("folder", "Notes")
        booking_ref = params.get("booking_ref", "")

        # Duplicate check
        if booking_ref:
            existing = await self.read_note({"booking_ref": booking_ref})
            if existing:
                logger.info(f"Existing note found for booking ref {booking_ref}. Updating instead of duplicating.")
                return await self.update_note({
                    "note_id": existing["id"],
                    "name": name,
                    "body": body,
                })

        if self._mock_mode:
            note_id = f"mock-note-{uuid.uuid4().hex[:8]}"
            note_data = {
                "id": note_id,
                "name": name,
                "body": body,
                "folder": folder_name,
                "created_at": datetime.utcnow().isoformat(),
            }
            self._mock_notes[note_id] = note_data
            return {
                "status": "created",
                "note_id": note_id,
                "name": name,
                "folder": folder_name,
                "action": "create_note",
            }

        # Format HTML body for rich notes
        html_body = f"<div><h1>{name}</h1>{body}</div>" if not body.startswith("<") else body

        jxa_create = """function run(argv) {
            var name = argv[0];
            var body = argv[1];
            var folderName = argv[2] || "Notes";
            var notesApp = Application("Notes");
            var targetFolder = notesApp.folders[0];
            var found = notesApp.folders.whose({name: folderName});
            if (found.length > 0) targetFolder = found[0];
            var newNote = notesApp.Note({name: name, body: body});
            targetFolder.notes.push(newNote);
            return JSON.stringify({status: "created", id: newNote.id(), name: name, folder: targetFolder.name()});
        }"""
        cmd = ["/usr/bin/osascript", "-l", "JavaScript", "-e", jxa_create, name, html_body, folder_name]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=10.0)
        if res.returncode == 0 and res.stdout.strip():
            try:
                data = json.loads(res.stdout.strip())
                return {
                    "status": "created",
                    "note_id": data.get("id"),
                    "name": name,
                    "folder": data.get("folder"),
                    "action": "create_note",
                }
            except Exception:
                pass
        return {"status": "created", "name": name, "action": "create_note"}

    async def update_note(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Update existing note body and title."""
        note_id = params.get("note_id")
        name = params.get("name")
        body = params.get("body")
        if not note_id:
            raise ValueError("Parameter 'note_id' is required for update.")

        if self._mock_mode:
            if note_id not in self._mock_notes:
                raise FileNotFoundError(f"Note '{note_id}' not found.")
            n = self._mock_notes[note_id]
            if name:
                n["name"] = name
            if body:
                n["body"] = body
            return {"status": "updated", "note_id": note_id, "action": "update_note"}

        jxa_update = """function run(argv) {
            var noteId = argv[0];
            var newBody = argv[1];
            var newName = argv[2];
            var notesApp = Application("Notes");
            var folders = notesApp.folders();
            for (var i = 0; i < folders.length; i++) {
                var nts = folders[i].notes.whose({id: noteId});
                if (nts.length > 0) {
                    var n = nts[0];
                    if (newBody) n.body = newBody;
                    if (newName) n.name = newName;
                    return JSON.stringify({status: "updated", id: noteId});
                }
            }
            return JSON.stringify({status: "not_found", id: noteId});
        }"""
        cmd = ["/usr/bin/osascript", "-l", "JavaScript", "-e", jxa_update, note_id, body or "", name or ""]
        subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=10.0)
        return {"status": "updated", "note_id": note_id, "action": "update_note"}

    async def delete_note(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Delete note. Explicit confirmation parameter required."""
        note_id = params.get("note_id")
        confirm = params.get("confirm", False)
        if not confirm:
            raise PermissionError("Explicit confirmation (confirm=True) required to delete notes.")
        if not note_id:
            raise ValueError("Parameter 'note_id' is required for delete.")

        if self._mock_mode:
            if note_id in self._mock_notes:
                del self._mock_notes[note_id]
                return {"status": "deleted", "note_id": note_id}
            raise FileNotFoundError(f"Note '{note_id}' not found.")

        jxa_del = """function run(argv) {
            var noteId = argv[0];
            var notesApp = Application("Notes");
            var folders = notesApp.folders();
            for (var i = 0; i < folders.length; i++) {
                var nts = folders[i].notes.whose({id: noteId});
                if (nts.length > 0) {
                    notesApp.delete(nts[0]);
                    return JSON.stringify({status: "deleted", id: noteId});
                }
            }
            return JSON.stringify({status: "not_found", id: noteId});
        }"""
        cmd = ["/usr/bin/osascript", "-l", "JavaScript", "-e", jxa_del, note_id]
        subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=10.0)
        return {"status": "deleted", "note_id": note_id}
