"""Security Sandbox for STAGE Local Daemon.
Enforces strict filesystem containment, path traversal blocking, symlink escape detection,
and sensitive file/credential pattern blacklisting.
"""
import os
import pathlib
from typing import Tuple

MAX_FILE_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_READ_WINDOW_CHARS = 10000          # 10,000 chars

SENSITIVE_FILENAME_SUBSTRINGS = {
    ".env",
    "id_rsa",
    "id_ed25519",
    "id_ecdsa",
    "id_dsa",
    "credentials",
    "secret",
    "password",
    "private_key",
    "token",
}

SENSITIVE_EXTENSIONS = {
    ".key",
    ".pem",
    ".p12",
    ".pfx",
    ".crt",
    ".cer",
    ".der",
    ".kdbx",
    ".keystore",
    ".jks",
}

BLOCKED_DIR_NAMES = {
    ".git",
    ".ssh",
    ".gnupg",
    ".aws",
    ".config",
    ".gemini",
    "node_modules",
    "__pycache__",
}

class SecuritySandboxError(Exception):
    """Raised when a path traversal, symlink escape, or sensitive file access is detected."""
    pass

class SecuritySandbox:
    """Guards local filesystem access within an authorized directory."""

    def __init__(self, workspace_root: str = "~/STAGE_Workspace"):
        self.raw_root_path = workspace_root
        self.workspace_root = pathlib.Path(os.path.expanduser(workspace_root)).resolve()
        # Automatically ensure authorized directory exists without altering parent or sibling paths
        self.workspace_root.mkdir(parents=True, exist_ok=True)

    def validate_and_resolve_path(self, relative_path: str, must_exist: bool = True) -> pathlib.Path:
        """Resolve path and assert it is strictly contained within authorized workspace root.

        Args:
            relative_path: User/agent supplied path string.
            must_exist: Whether the file/dir must physically exist on disk.

        Returns:
            Fully resolved pathlib.Path.

        Raises:
            SecuritySandboxError: On path traversal, symlink escape, or sensitive file match.
            FileNotFoundError: If must_exist is True and file does not exist.
        """
        if not relative_path:
            return self.workspace_root

        # Reject null bytes
        if "\x00" in relative_path:
            raise SecuritySandboxError("Null byte injection detected in path string.")

        # Reject explicit absolute paths
        if relative_path.startswith("/") or relative_path.startswith("\\"):
            raise SecuritySandboxError(f"Absolute path traversal is prohibited: {relative_path}")

        # Normalize slashes and strip leading separators to prevent absolute path escapes
        clean_rel = relative_path.replace("\\", "/").strip().lstrip("/")

        # Detect explicit '..' components prior to resolution
        parts = clean_rel.split("/")
        if ".." in parts:
            raise SecuritySandboxError(f"Path traversal ('..') is strictly prohibited: {relative_path}")

        # Construct target
        target = self.workspace_root / clean_rel

        # Check physical existence if required
        if must_exist and not target.exists():
            raise FileNotFoundError(f"File or directory not found: {clean_rel}")

        # Resolve symlinks and canonical path
        try:
            resolved = target.resolve()
        except Exception as e:
            raise SecuritySandboxError(f"Failed to resolve path safely: {e}")

        # 1. Path Traversal & Symlink Escape Check: Resolved path MUST be inside workspace_root
        try:
            resolved.relative_to(self.workspace_root)
        except ValueError:
            raise SecuritySandboxError(
                f"Path escape detected: resolved location '{resolved}' is outside workspace '{self.workspace_root}'"
            )

        # 2. Block sensitive directory traversals
        for part in resolved.parts:
            if part in BLOCKED_DIR_NAMES:
                raise SecuritySandboxError(f"Access to protected directory '{part}' is strictly prohibited.")

        # 3. Block sensitive file types and credential names
        filename_lower = resolved.name.lower()
        if filename_lower.startswith("."):
            raise SecuritySandboxError(f"Access to hidden or dot-file '{resolved.name}' is strictly prohibited.")

        if resolved.suffix.lower() in SENSITIVE_EXTENSIONS:
            raise SecuritySandboxError(f"Access to sensitive file extension '{resolved.suffix}' is prohibited.")

        for token in SENSITIVE_FILENAME_SUBSTRINGS:
            if token in filename_lower:
                raise SecuritySandboxError(f"Access to sensitive filename pattern '{token}' is prohibited.")

        # 4. Check maximum file size for regular files
        if resolved.is_file():
            stat = resolved.stat()
            if stat.st_size > MAX_FILE_SIZE_BYTES:
                raise SecuritySandboxError(
                    f"File exceeds maximum size limit ({stat.st_size} bytes > {MAX_FILE_SIZE_BYTES} bytes)."
                )

        return resolved

    def to_relative_workspace_path(self, full_path: pathlib.Path) -> str:
        """Convert a resolved Path to a safe relative string for wire transmission."""
        try:
            rel = full_path.resolve().relative_to(self.workspace_root)
            return str(rel).replace("\\", "/")
        except ValueError:
            return full_path.name
