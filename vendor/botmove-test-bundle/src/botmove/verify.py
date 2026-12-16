"""Check a pack's checksums, count equation, and secret scan."""

from __future__ import annotations

import json
from pathlib import Path

from botmove.checksums import md5_file, parse_md5sums
from botmove.errors import BotmoveError
from botmove.jsonutil import read_json
from botmove.models import MEMORY_TYPES
from botmove.pipeline import equation_errors
from botmove.scrub import scan_tree


def _released_texts(pack: Path) -> list[str]:
    report_path = pack / "logs" / "scrub-report.json"
    if not report_path.is_file():
        return []
    released = {item["id"] for item in read_json(report_path).get("released", []) if isinstance(item, dict) and "id" in item}
    texts: list[str] = []
    memory = pack / "memory"
    if not memory.is_dir():
        return texts
    for path in memory.glob("*.jsonl"):
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            obj = json.loads(line)
            if obj.get("id") in released and isinstance(obj.get("text"), str):
                texts.append(obj["text"])
    return texts


def spot_check_pack(pack: Path, after_export: Path, skipped_ids: set[str], limit: int = 10) -> list[str]:
    """List packed fact ids whose text is missing from the post-load export."""
    if not after_export.is_file():
        return [f"after export not found: {after_export.name}"]
    have: set[str] = set()
    for line in after_export.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            return ["after export has a line that is not JSON"]
        if isinstance(obj, dict) and isinstance(obj.get("text"), str):
            have.add(obj["text"])
    missing: list[str] = []
    checked = 0
    for path in sorted((pack / "memory").glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip() or checked >= limit:
                continue
            obj = json.loads(line)
            checked += 1
            if obj.get("id") in skipped_ids:
                continue
            if obj.get("text") not in have:
                missing.append(str(obj.get("id")))
    if missing:
        return ["after export is missing " + ", ".join(missing)]
    return []


def verify_pack(
    pack: Path,
    load_report: dict | None = None,
    after_export: Path | None = None,
) -> dict:
    if not (pack / "manifest.json").is_file() or not (pack / "MD5SUMS.txt").is_file():
        raise BotmoveError(f"{pack.name} is not a pack")
    manifest = read_json(pack / "manifest.json")
    errors: list[str] = []
    sums = parse_md5sums((pack / "MD5SUMS.txt").read_text(encoding="utf-8"))
    listed = {rel for rel, _digest in sums}
    for rel, digest in sums:
        path = pack / rel
        if not path.is_file():
            errors.append(f"missing {rel}")
        elif md5_file(path) != digest:
            errors.append(f"md5 mismatch {rel}")
    for entry in manifest.get("files", []):
        rel = entry["path"]
        path = pack / rel
        if not path.is_file():
            errors.append(f"manifest file missing {rel}")
        elif md5_file(path) != entry["md5"]:
            errors.append(f"manifest md5 mismatch {rel}")
        if rel not in listed:
            errors.append(f"{rel} is not in MD5SUMS.txt")
    for memory_type in MEMORY_TYPES:
        counts = manifest["memory"]["by_type"][memory_type]
        for problem in equation_errors(counts):
            errors.append(f"{memory_type}: {problem}")
    for problem in scan_tree(pack, _released_texts(pack)):
        errors.append(problem)
    if load_report is not None:
        errors.extend(_check_load(manifest, load_report))
        if after_export is not None:
            skipped = set(load_report.get("skipped_ids") or [])
            errors.extend(spot_check_pack(pack, after_export, skipped))
    return {
        "schema": "botmove.verification/1",
        "pack_id": manifest.get("pack_id"),
        "ok": not errors,
        "errors": errors,
        "memory": manifest["memory"],
        "load": load_report,
    }


def _check_load(manifest: dict, load_report: dict) -> list[str]:
    errors: list[str] = []
    before = load_report.get("before") or {}
    after = load_report.get("after") or {}
    skipped = load_report.get("skipped_existing") or {}
    for memory_type in MEMORY_TYPES:
        packed = manifest["memory"]["by_type"][memory_type]["packed"]
        try:
            got_after = int(after[memory_type])
            got_before = int(before[memory_type])
            got_skipped = int(skipped.get(memory_type, 0))
        except (KeyError, TypeError, ValueError):
            errors.append(f"{memory_type}: load report is missing before/after counts")
            continue
        expected = got_before + packed - got_skipped
        if got_after != expected:
            errors.append(
                f"{memory_type}: after {got_after} != before {got_before} + packed {packed} - skipped {got_skipped}"
            )
    return errors


def render_verification(report: dict) -> str:
    status = "PASS" if report["ok"] else "FAIL"
    lines = [f"# Verification {status}", "", f"Pack: `{report.get('pack_id')}`", ""]
    if report["ok"]:
        lines.append("Checksums, the count equation, and the secret scan all passed.")
    else:
        lines.append("Problems:")
        lines.extend(f"- {error}" for error in report["errors"])
    if report.get("load"):
        lines.extend(["", "Before and after counts were compared with the manifest."])
    lines.append("")
    return "\n".join(lines)
