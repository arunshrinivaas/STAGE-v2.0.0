"""Sandboxed Filesystem Adapter for STAGE Local Daemon.
Exposes strictly read-only, paginated, and sandboxed access to ~/STAGE_Workspace.
"""
from datetime import datetime, timezone
from typing import Dict, Any, List
import pathlib

from daemon.adapters.base import BaseDeviceAdapter
from daemon.security_sandbox import (
    SecuritySandbox,
    SecuritySandboxError,
    MAX_FILE_SIZE_BYTES,
    MAX_READ_WINDOW_CHARS,
)

class SandboxedFilesystemAdapter(BaseDeviceAdapter):
    """Adapter implementing secure, read-only filesystem inspection inside authorized workspace."""

    def __init__(self, sandbox: SecuritySandbox):
        self.sandbox = sandbox

    @property
    def name(self) -> str:
        return "filesystem"

    @property
    def is_read_only(self) -> bool:
        return True

    async def status(self) -> Dict[str, Any]:
        """Return adapter configuration and directory containment."""
        return {
            "status": "active",
            "adapter": self.name,
            "read_only": self.is_read_only,
            "authorized_directory": "~/STAGE_Workspace",
            "physical_root": str(self.sandbox.workspace_root),
            "max_file_size_bytes": MAX_FILE_SIZE_BYTES,
            "max_read_chars": MAX_READ_WINDOW_CHARS,
        }

    async def search(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Search files within authorized workspace by filename substring."""
        query = str(params.get("query", "")).strip().lower()
        subpath = params.get("subpath")
        limit = min(max(1, int(params.get("limit", 10))), 50)

        # Validate search root scope
        target_dir = self.sandbox.validate_and_resolve_path(subpath or "", must_exist=True)
        if not target_dir.is_dir():
            raise SecuritySandboxError(f"Search scope '{subpath}' is not a directory.")

        results: List[Dict[str, Any]] = []
        total_matches = 0
        truncated = False

        # Traverse directory safely
        for entry in sorted(target_dir.rglob("*")):
            # Skip hidden files or protected directories
            if any(part.startswith(".") for part in entry.parts):
                continue

            try:
                # Check sandbox containment
                self.sandbox.validate_and_resolve_path(
                    self.sandbox.to_relative_workspace_path(entry), must_exist=True
                )
            except (SecuritySandboxError, FileNotFoundError):
                continue

            # Check query match
            if not query or query in entry.name.lower():
                total_matches += 1
                if len(results) < limit:
                    stat = entry.stat()
                    results.append({
                        "path": self.sandbox.to_relative_workspace_path(entry),
                        "name": entry.name,
                        "is_dir": entry.is_dir(),
                        "size_bytes": stat.st_size if entry.is_file() else 0,
                        "modified_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
                        "extension": entry.suffix.lstrip("."),
                    })
                else:
                    truncated = True

        return {
            "files": results,
            "total_matches": total_matches,
            "query": query,
            "truncated": truncated,
            "workspace_root": "~/STAGE_Workspace",
        }

    async def read(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Read a character window slice of a file within the authorized workspace."""
        rel_path = params.get("path")
        if not rel_path:
            raise ValueError("Parameter 'path' is required for local_read.")

        offset = max(0, int(params.get("offset", 0)))
        max_chars = min(max(1, int(params.get("max_chars", 2000))), MAX_READ_WINDOW_CHARS)

        file_path = self.sandbox.validate_and_resolve_path(rel_path, must_exist=True)
        if not file_path.is_file():
            raise SecuritySandboxError(f"Target '{rel_path}' is not a regular file.")

        stat = file_path.stat()
        file_size = stat.st_size

        # Read text content safely
        try:
            with open(file_path, "r", encoding="utf-8", errors="replace") as f:
                if offset > 0:
                    f.seek(offset)
                chunk = f.read(max_chars)
        except Exception as e:
            raise IOError(f"Could not read file '{rel_path}': {e}")

        # Check if more characters exist
        has_more = (offset + len(chunk)) < file_size
        next_offset = (offset + len(chunk)) if has_more else None

        return {
            "path": self.sandbox.to_relative_workspace_path(file_path),
            "content": chunk,
            "offset": offset,
            "length": len(chunk),
            "total_size_bytes": file_size,
            "has_more": has_more,
            "next_offset": next_offset,
            "encoding": "utf-8",
        }
