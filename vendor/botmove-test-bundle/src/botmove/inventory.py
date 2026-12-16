"""Build the inventory a selection page loads. Counts and names only, never memory text."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from botmove.denylist import deny_reason
from botmove.errors import BotmoveError
from botmove.ingest import load_export
from botmove.models import MEMORY_TYPES

SCHEMA = "botmove.inventory/1"


def _source_row(export_dir: Path) -> dict:
    export = load_export(export_dir)
    counts = {memory_type: 0 for memory_type in MEMORY_TYPES}
    for fact in export.facts:
        counts[fact.type] += 1
    denied = [path for path in export.files if deny_reason(path, export.root)]
    allowed = [path for path in export.files if path not in denied]
    dates = [fact.date for fact in export.facts if fact.date]
    return {
        "slug": export.slug,
        "kind": export.kind,
        "name": export.name,
        "title": export.title,
        "last_backup_date": max(dates) if dates else None,
        "counts": {
            **counts,
            "profile": 1 if export.profile else 0,
            "persona": 1 if export.persona else 0,
            "skills": len(export.skills),
            "routines": len(export.routines),
            "avatar": len(export.avatar),
            "voice": 1 if export.voice else 0,
            "files": len(allowed),
        },
        "files_bytes": sum(path.stat().st_size for path in allowed if path.is_file() and not path.is_symlink()),
        "denied_files": len(denied),
        "file_roots": ["files"] if allowed else [],
        "skill_names": [name for name, _path in export.skills],
        "routine_ids": [str(item.get("id")) for item in export.routines],
        "tied_to_inbox": sum(1 for item in export.routines if item.get("tied_to_inbox")),
    }


def build_inventory(exports: Path) -> dict:
    if not exports.is_dir():
        raise BotmoveError(f"export folder does not exist: {exports}")
    rows = []
    for child in sorted(path for path in exports.iterdir() if path.is_dir() and not path.name.startswith(".")):
        rows.append(_source_row(child))
    rows.sort(key=lambda row: (row["kind"] != "shared_memory", row["slug"]))
    shared = [row for row in rows if row["kind"] == "shared_memory"]
    if len(shared) > 1:
        raise BotmoveError("an export folder can contain only one shared memory source")
    return {
        "schema": SCHEMA,
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "exports_name": exports.name,
        "sources": rows,
    }
