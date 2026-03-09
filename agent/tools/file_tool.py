"""
file_tool.py — Safe file reading tool for Egg

All operations are scoped to the ALLOWED_ROOT directory.
Egg cannot read files outside this boundary.
"""

import os
from pathlib import Path

# ── Safety boundary ───────────────────────────────────────────────────────────
ALLOWED_ROOT = Path(os.environ.get(
    "EGG_FILE_ROOT",
    str(Path.home() / "Documents" / "Master Antigravity")
)).resolve()

MAX_FILE_SIZE_BYTES = 100_000   # 100 KB max per read
BLOCKED_EXTENSIONS = {".env", ".pem", ".key", ".p12", ".pfx", ".secret"}


def _safe_path(relative_path: str) -> Path:
    """Resolve path and verify it stays within ALLOWED_ROOT."""
    target = (ALLOWED_ROOT / relative_path).resolve()
    if not str(target).startswith(str(ALLOWED_ROOT)):
        raise PermissionError(
            f"Access denied: '{relative_path}' is outside the allowed directory.\n"
            f"Egg can only read files within: {ALLOWED_ROOT}"
        )
    return target


def read_file(path: str) -> str:
    """
    Read a text file within the allowed root.

    Args:
        path: Relative path from ALLOWED_ROOT (e.g. "Egg/agent/config/SOUL.md")

    Returns:
        File contents as a string, or an error message.
    """
    try:
        target = _safe_path(path)

        if not target.exists():
            return f"[File not found: {path}]"

        if not target.is_file():
            return f"[Not a file: {path}]"

        if target.suffix.lower() in BLOCKED_EXTENSIONS:
            return f"[Blocked: cannot read files with extension '{target.suffix}']"

        size = target.stat().st_size
        if size > MAX_FILE_SIZE_BYTES:
            return (
                f"[File too large: {size / 1024:.1f} KB. "
                f"Max allowed: {MAX_FILE_SIZE_BYTES / 1024:.0f} KB. "
                f"Use a more specific path or ask me to summarize a section.]"
            )

        content = target.read_text(encoding="utf-8", errors="replace")
        return f"--- Contents of {path} ---\n{content}\n--- End of file ---"

    except PermissionError as e:
        return f"[Permission denied: {e}]"
    except UnicodeDecodeError:
        return f"[Cannot read '{path}': file appears to be binary, not text.]"
    except Exception as e:
        return f"[Error reading file: {e}]"


def list_files(directory: str = ".") -> str:
    """
    List files and directories within the allowed root.

    Args:
        directory: Relative path from ALLOWED_ROOT (default: root itself)

    Returns:
        A formatted directory listing.
    """
    try:
        target = _safe_path(directory)

        if not target.exists():
            return f"[Directory not found: {directory}]"

        if not target.is_dir():
            return f"[Not a directory: {directory}]"

        items = sorted(target.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
        lines = [f"📁 {directory}/"]
        for item in items:
            rel = item.relative_to(ALLOWED_ROOT)
            if item.is_dir():
                lines.append(f"  📂 {item.name}/")
            else:
                size_kb = item.stat().st_size / 1024
                lines.append(f"  📄 {item.name}  ({size_kb:.1f} KB)")

        if not items:
            lines.append("  (empty directory)")

        return "\n".join(lines)

    except PermissionError as e:
        return f"[Permission denied: {e}]"
    except Exception as e:
        return f"[Error listing directory: {e}]"
