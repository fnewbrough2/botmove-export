"""Turn an export and a selection into a pack on local disk."""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import tarfile
from datetime import datetime, timezone
from pathlib import Path

from botmove import __version__
from botmove.checksums import hashes_of, md5_file, write_md5sums
from botmove.denylist import deny_reason
from botmove.errors import BotmoveError
from botmove.ingest import load_export
from botmove.jsonutil import dumps, read_json, write_json
from botmove.models import MEMORY_TYPES, Export, Fact
from botmove.pipeline import assert_equations, classify, tally
from botmove.prompts import render_checklist, render_load_prompt, render_readable, render_readme
from botmove.scrub import is_text_path, redact_text, scan_tree

_TEXT_SUFFIXES_PACK = {
    ".txt",
    ".md",
    ".json",
    ".jsonl",
    ".yaml",
    ".yml",
    ".toml",
    ".csv",
    ".tsv",
}


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _under_root(relative: str, roots: list[str]) -> bool:
    for root in roots:
        cleaned = root.strip("/")
        if relative == cleaned or relative.startswith(cleaned + "/"):
            return True
    return False


def _fact_record(fact: Fact) -> dict:
    return {
        "date": fact.date,
        "flags": list(fact.flags),
        "id": fact.id,
        "of": fact.of,
        "orig_id": fact.orig_id,
        "part": fact.part,
        "source": fact.source,
        "status": "keep",
        "text": fact.text,
        "type": fact.type,
    }


def _tsv(rows: list[list[str]]) -> str:
    return "".join("\t".join(row) + "\n" for row in rows)


def _redact_strings(value: object) -> tuple[object, list[str]]:
    reasons: list[str] = []
    if isinstance(value, str):
        redacted, found = redact_text(value)
        return redacted, found
    if isinstance(value, list):
        items = []
        for item in value:
            redacted, found = _redact_strings(item)
            items.append(redacted)
            for reason in found:
                if reason not in reasons:
                    reasons.append(reason)
        return items, reasons
    if isinstance(value, dict):
        copied = {}
        for key, item in value.items():
            redacted, found = _redact_strings(item)
            copied[key] = redacted
            for reason in found:
                if reason not in reasons:
                    reasons.append(reason)
        return copied, reasons
    return value, []


def _load_shared(shared_pack: Path) -> tuple[set[str], str, str]:
    index = shared_pack / "memory" / "dedupe-ids.txt"
    manifest_path = shared_pack / "manifest.json"
    if not index.is_file() or not manifest_path.is_file():
        raise BotmoveError(f"{shared_pack.name} is not a shared pack (missing dedupe index)")
    ids = {line.strip() for line in index.read_text(encoding="utf-8").splitlines() if line.strip()}
    manifest = read_json(manifest_path)
    if manifest.get("bot", {}).get("kind") != "shared_memory":
        raise BotmoveError(f"{shared_pack.name} is not a shared memory pack")
    return ids, str(manifest.get("pack_id") or shared_pack.name), md5_file(index)


def _write_archive(staging: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    raw = target.with_name("files-1.tar")
    with tarfile.open(raw, "w") as archive:
        for path in sorted(item for item in staging.rglob("*") if item.is_file()):
            archive.add(path, arcname=path.relative_to(staging).as_posix())
    if shutil.which("zstd") is None:
        return
    subprocess.run(
        ["zstd", "-q", "-f", "-o", str(target), str(raw)],
        check=True,
        capture_output=True,
    )
    raw.unlink(missing_ok=True)


def build_pack(
    export_dir: Path,
    selection: dict,
    out_dir: Path,
    *,
    shared_pack: Path | None = None,
    designated_bot: str = "",
) -> dict:
    """Write a pack. Deletes ``out_dir`` if the build fails, so a secret is not left behind."""
    if out_dir.exists() and any(out_dir.iterdir()):
        raise BotmoveError(f"{out_dir.name} already exists. Botmove does not overwrite a pack.")
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        return _build_pack(
            export_dir,
            selection,
            out_dir,
            shared_pack=shared_pack,
            designated_bot=designated_bot,
        )
    except Exception:
        shutil.rmtree(out_dir, ignore_errors=True)
        raise


def _build_pack(
    export_dir: Path,
    selection: dict,
    out_dir: Path,
    *,
    shared_pack: Path | None,
    designated_bot: str,
) -> dict:
    export = load_export(export_dir)
    if selection["bot"] != export.slug or selection["source_kind"] != export.kind:
        raise BotmoveError(
            f"selection is for {selection['source_kind']} {selection['bot']}, export is {export.kind} {export.slug}"
        )
    log: list[str] = []
    log.append(f"{_now()} ingest facts={len(export.facts)} source={export.slug}")

    shared_ids: set[str] = set()
    shared_pack_id = ""
    shared_index_md5 = ""
    drop_shared = export.kind == "bot" and bool(selection["owner_pool"]["drop_bot_copies"])
    if drop_shared:
        if shared_pack is None:
            raise BotmoveError(
                "This bot pack drops facts that are already in the shared pack. "
                "Pack the shared memory first and pass --shared-pack."
            )
        shared_ids, shared_pack_id, shared_index_md5 = _load_shared(shared_pack)
        log.append(f"{_now()} dedupe shared_pack={shared_pack_id} ids={len(shared_ids)}")

    designated = designated_bot
    if export.kind == "shared_memory":
        designated = ((selection.get("shared_memory") or {}).get("designated_bot") or designated_bot).strip()
        if not designated:
            raise BotmoveError(
                "Name the designated bot that will load the shared pack once. "
                "Set it in the selection or as load.designated_bot in botmove.toml."
            )

    release_ids = set(selection.get("release_ids") or [])
    result = classify(export.facts, selection, shared_ids, release_ids)
    by_type = tally(result)
    assert_equations(by_type)
    log.append(
        f"{_now()} classify packed={sum(item['packed'] for item in by_type.values())} "
        f"quarantined={sum(item['quarantined'] for item in by_type.values())} "
        f"shared_dups={sum(item['dropped_dup_shared'] for item in by_type.values())}"
    )

    scrub_findings = []
    for fact in result.originals:
        if fact.status == "quarantine":
            scrub_findings.append(
                {"kind": "fact", "id": fact.id, "type": fact.type, "reason": fact.reason, "location": "memory"}
            )
    released = [
        {"id": fact.id, "reason": fact.reason or "released"}
        for fact in result.originals
        if "released" in fact.flags
    ]

    memory_dir = out_dir / "memory"
    memory_dir.mkdir(parents=True)
    packed_by_type: dict[str, list[Fact]] = {memory_type: [] for memory_type in MEMORY_TYPES}
    for fact in result.packed:
        packed_by_type[fact.type].append(fact)
    for memory_type in MEMORY_TYPES:
        lines = [
            dumps(_fact_record(fact), pretty=False)
            for fact in sorted(packed_by_type[memory_type], key=lambda item: (item.date or "", item.id))
        ]
        (memory_dir / f"{memory_type}.jsonl").write_text(
            ("\n".join(lines) + "\n") if lines else "",
            encoding="utf-8",
        )
    (memory_dir / "MEMORY-READABLE.md").write_text(render_readable(result.packed), encoding="utf-8")

    quarantine_rows = [["id", "type", "reason"]]
    quarantine_rows.extend(
        [fact.id, fact.type, fact.reason or "secret"]
        for fact in result.originals
        if fact.status == "quarantine"
    )
    (memory_dir / "quarantine.tsv").write_text(_tsv(quarantine_rows), encoding="utf-8")
    held_rows = [["id", "type", "reason"]]
    held_rows.extend(
        [fact.id, fact.type, "truncated"] for fact in result.originals if fact.status == "truncated"
    )
    (memory_dir / "held.tsv").write_text(_tsv(held_rows), encoding="utf-8")
    dup_rows = [["id", "kept_id", "why"]]
    dup_rows.extend(
        [fact.id, fact.kept_id or fact.id, "shared_pack" if fact.reason == "shared" else "exact"]
        for fact in result.originals
        if fact.status == "dup"
    )
    (memory_dir / "dropped-duplicates.tsv").write_text(_tsv(dup_rows), encoding="utf-8")
    split_rows = [["original_id", "part_id", "part", "of"]]
    for original_id, parts in sorted(result.splits.items()):
        for part in parts:
            split_rows.append([original_id, part.id, str(part.part), str(part.of)])
    (memory_dir / "split-map.tsv").write_text(_tsv(split_rows), encoding="utf-8")
    withheld = {memory_type: by_type[memory_type]["withheld"] for memory_type in MEMORY_TYPES}
    write_json(memory_dir / "withheld.json", {"by_type": withheld, "total": sum(withheld.values())})

    dedupe_ids = sorted({fact.id for fact in result.originals if fact.status != "quarantine"})
    packed_ids = sorted(fact.id for fact in result.originals if fact.status == "keep")
    (memory_dir / "dedupe-ids.txt").write_text("\n".join(dedupe_ids) + ("\n" if dedupe_ids else ""), encoding="utf-8")
    (memory_dir / "packed-ids.txt").write_text("\n".join(packed_ids) + ("\n" if packed_ids else ""), encoding="utf-8")
    if shared_pack is not None and drop_shared:
        shutil.copyfile(shared_pack / "memory" / "dedupe-ids.txt", memory_dir / "shared-dedupe-ids.txt")

    redacted_files: list[dict] = []
    denied_paths: list[dict] = []
    _write_identity(export, selection, out_dir, redacted_files, log)
    _write_files(export, selection, out_dir, denied_paths, redacted_files, log)

    report = {
        "findings": scrub_findings,
        "denied_paths": denied_paths,
        "redacted_files": redacted_files,
        "released": [{"id": item["id"], "reason": "released"} for item in released],
    }
    logs = out_dir / "logs"
    logs.mkdir(parents=True)
    write_json(logs / "scrub-report.json", report)
    log.append(
        f"{_now()} scrub findings={len(scrub_findings)} denied_paths={len(denied_paths)} "
        f"redacted={len(redacted_files)} released={len(released)}"
    )
    (logs / "pipeline.log").write_text("\n".join(log) + "\n", encoding="utf-8")

    problems = scan_tree(out_dir, result.released_texts)
    if problems:
        raise BotmoveError("the pack still looks sensitive and was not kept: " + "; ".join(problems))

    selection_bytes = dumps(selection).encode("utf-8")
    (out_dir / "selection.json").write_bytes(selection_bytes)
    content_hashes = {rel: digest for rel, digest in hashes_of(out_dir)}
    manifest = _manifest(
        export=export,
        selection=selection,
        selection_sha256=hashlib.sha256(selection_bytes).hexdigest(),
        out_dir=out_dir,
        by_type=by_type,
        content_hashes=content_hashes,
        shared_pack_id=shared_pack_id,
        shared_index_md5=shared_index_md5,
        shared_ids=len(shared_ids),
        designated=designated,
        scrub=report,
    )
    write_json(out_dir / "manifest.json", manifest)
    (out_dir / "LOAD-PROMPT.md").write_text(render_load_prompt(manifest), encoding="utf-8")
    (out_dir / "CHECKLIST.md").write_text(render_checklist(manifest), encoding="utf-8")
    (out_dir / "README-LOAD.md").write_text(render_readme(manifest), encoding="utf-8")
    # Prompts are written after the manifest hash list. Rebuild the manifest so
    # their hashes are recorded, then checksum the finished folder.
    for name in ("LOAD-PROMPT.md", "CHECKLIST.md", "README-LOAD.md"):
        content_hashes[name] = md5_file(out_dir / name)
    manifest["files"] = [
        {"path": rel, "bytes": (out_dir / rel).stat().st_size, "md5": digest}
        for rel, digest in sorted(content_hashes.items())
    ]
    write_json(out_dir / "manifest.json", manifest)
    manifest_md5 = md5_file(out_dir / "manifest.json")
    manifest["files"].append({"path": "manifest.json", "bytes": (out_dir / "manifest.json").stat().st_size, "md5": manifest_md5})
    manifest["files"].sort(key=lambda item: item["path"])
    write_json(out_dir / "manifest.json", manifest)
    # The manifest hash changes when it records itself. Record content files only.
    # MD5SUMS.txt is the checksum of record and covers the manifest bytes on disk.
    content_hashes = {rel: digest for rel, digest in hashes_of(out_dir, skip={"MD5SUMS.txt"})}
    # hashes_of now includes manifest.json. Point files at those bytes, excluding
    # a self-hash that cannot stay stable. Drop manifest.json from the list.
    manifest["files"] = [
        {"path": rel, "bytes": (out_dir / rel).stat().st_size, "md5": digest}
        for rel, digest in sorted(content_hashes.items())
        if rel != "manifest.json"
    ]
    write_json(out_dir / "manifest.json", manifest)
    write_md5sums(out_dir)
    problems = scan_tree(out_dir, result.released_texts)
    if problems:
        raise BotmoveError("the pack still looks sensitive and was not kept: " + "; ".join(problems))
    return read_json(out_dir / "manifest.json")


def fresh_dir(parent: Path, slug: str) -> Path:
    """A new dated folder. An existing folder is left untouched."""
    parent.mkdir(parents=True, exist_ok=True)
    day = datetime.now(timezone.utc).strftime("%Y%m%d")
    candidate = parent / f"{slug}-{day}"
    number = 2
    while candidate.exists():
        candidate = parent / f"{slug}-{day}-{number}"
        number += 1
    return candidate


def _write_identity(
    export: Export,
    selection: dict,
    out_dir: Path,
    redacted_files: list[dict],
    log: list[str],
) -> None:
    if selection["profile"] == "keep" and export.profile is not None:
        redacted, reasons = _redact_strings(export.profile)
        write_json(out_dir / "profile" / "profile.json", redacted)
        if reasons:
            redacted_files.append({"path": "profile/profile.json", "reason": reasons[0]})
    if selection["persona"] == "keep" and export.persona is not None:
        redacted, reasons = redact_text(export.persona)
        persona = out_dir / "profile" / "persona.md"
        persona.parent.mkdir(parents=True, exist_ok=True)
        persona.write_text(redacted, encoding="utf-8")
        if reasons:
            redacted_files.append({"path": "profile/persona.md", "reason": reasons[0]})
    if selection["skills"]["mode"] == "keep":
        names = None
    elif selection["skills"]["mode"] == "items":
        names = set(selection["skills"].get("names") or [])
    else:
        names = set()
    if names is None or names:
        for name, path in export.skills:
            if names is not None and name not in names:
                continue
            text = path.read_text(encoding="utf-8")
            redacted, reasons = redact_text(text)
            target = out_dir / "skills" / name / "SKILL.md"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(redacted, encoding="utf-8")
            if reasons:
                redacted_files.append({"path": f"skills/{name}/SKILL.md", "reason": reasons[0]})
    kept_routines = []
    skipped_inbox = []
    mode = selection["routines"]["mode"]
    chosen = set(selection["routines"].get("ids") or [])
    skip_inbox = bool(selection["routines"].get("skip_tied_to_old_inbox", True))
    if mode != "skip":
        for routine in export.routines:
            if mode == "items" and routine.get("id") not in chosen:
                continue
            if skip_inbox and routine.get("tied_to_inbox"):
                skipped_inbox.append(routine.get("id"))
                continue
            redacted, reasons = _redact_strings(routine)
            kept_routines.append(redacted)
            if reasons:
                redacted_files.append({"path": "routines/routines.json", "reason": reasons[0]})
        if kept_routines or skipped_inbox:
            target = out_dir / "routines" / "routines.json"
            write_json(target, {"routines": kept_routines, "skipped_tied_to_inbox": skipped_inbox})
            log.append(f"{_now()} routines packed={len(kept_routines)} skipped_inbox={len(skipped_inbox)}")
    if selection["voice"] == "keep" and export.voice is not None:
        redacted, reasons = _redact_strings(export.voice)
        write_json(out_dir / "voice" / "voice.json", redacted)
        if reasons:
            redacted_files.append({"path": "voice/voice.json", "reason": reasons[0]})
    if selection["avatar"] == "keep" and export.avatar:
        avatar_dir = out_dir / "avatar"
        avatar_dir.mkdir(parents=True)
        lines = []
        for path in export.avatar:
            data = path.read_bytes()
            target = avatar_dir / path.name
            target.write_bytes(data)
            lines.append(f"{hashlib_md5(data)}  {path.name}")
        (avatar_dir / "avatar.md5").write_text("\n".join(lines) + "\n", encoding="utf-8")


def hashlib_md5(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()


def _write_files(
    export: Export,
    selection: dict,
    out_dir: Path,
    denied_paths: list[dict],
    redacted_files: list[dict],
    log: list[str],
) -> None:
    for path in export.files:
        relative = path.relative_to(export.root).as_posix()
        reason = deny_reason(path, export.root)
        if reason:
            denied_paths.append({"path": relative, "rule": reason})
    if selection["files"]["mode"] == "skip":
        log.append(f"{_now()} files skipped denied={len(denied_paths)}")
        return
    roots = list(selection["files"].get("roots") or [])
    if selection["files"]["mode"] == "items":
        roots = list(selection["files"].get("roots") or [])
    if not roots:
        log.append(f"{_now()} files keep requested but no roots were listed")
        return
    staging = out_dir / ".file-staging"
    staging.mkdir()
    packed = 0
    for path in export.files:
        relative = path.relative_to(export.root).as_posix()
        if deny_reason(path, export.root) or not _under_root(relative, roots):
            continue
        if not path.is_file() or path.is_symlink():
            denied_paths.append({"path": relative, "rule": "not_a_regular_file"})
            continue
        target = staging / Path(relative).relative_to("files") if relative.startswith("files/") else staging / Path(relative).name
        target.parent.mkdir(parents=True, exist_ok=True)
        if is_text_path(path) or path.suffix.lower() in _TEXT_SUFFIXES_PACK:
            redacted, reasons = redact_text(path.read_text(encoding="utf-8", errors="replace"))
            target.write_text(redacted, encoding="utf-8")
            if reasons:
                redacted_files.append({"path": relative, "reason": reasons[0]})
        else:
            shutil.copy2(path, target)
        packed += 1
    if packed:
        archive_path = out_dir / "files" / "files-1.tar.zst"
        _write_archive(staging, archive_path)
        if not archive_path.exists():
            # zstd was missing and the helper renamed the archive.
            pass
    shutil.rmtree(staging, ignore_errors=True)
    log.append(f"{_now()} files packed={packed} denied={len(denied_paths)}")


def _manifest(
    *,
    export: Export,
    selection: dict,
    selection_sha256: str,
    out_dir: Path,
    by_type: dict,
    content_hashes: dict[str, str],
    shared_pack_id: str,
    shared_index_md5: str,
    shared_ids: int,
    designated: str,
    scrub: dict,
) -> dict:
    sources = list(export.sources)
    if shared_pack_id:
        sources.append(
            {
                "label": "src-shared-pack",
                "kind": "shared_owner_pool",
                "file": "memory/shared-dedupe-ids.txt",
                "md5": shared_index_md5,
                "count": shared_ids,
            }
        )
    total_packed = sum(counts["packed"] for counts in by_type.values())
    if export.kind == "shared_memory":
        shared_section = {
            "role": "account_pool",
            "load_once": True,
            "load_before_bot_packs": True,
            "designated_bot": designated,
            "total_packed": total_packed,
            "by_type": {memory_type: by_type[memory_type]["packed"] for memory_type in MEMORY_TYPES},
        }
    elif shared_pack_id:
        shared_section = {
            "role": "deduped_against_pack",
            "shared_pack_id": shared_pack_id,
            "dropped_dup_shared": sum(by_type[memory_type]["dropped_dup_shared"] for memory_type in MEMORY_TYPES),
            "load_after_shared_pack": True,
        }
    else:
        shared_section = {"role": "none", "dropped_dup_shared": 0}
    categories = {
        "profile": selection["profile"],
        "persona": selection["persona"],
        "skills": selection["skills"]["mode"],
        "routines": selection["routines"]["mode"],
        "avatar": selection["avatar"],
        "voice": selection["voice"],
        "files": selection["files"]["mode"],
    }
    for memory_type in MEMORY_TYPES:
        categories[memory_type] = selection["memory"][memory_type]["mode"]
    return {
        "schema": "botmove.manifest/1",
        "pack_id": out_dir.name,
        "created": _now(),
        "tool_version": __version__,
        "bot": {
            "name": export.name,
            "slug": export.slug,
            "kind": export.kind,
            "title": export.title,
        },
        "selection_sha256": selection_sha256,
        "sources": sources,
        "memory": {
            "by_type": by_type,
            "total_packed": total_packed,
            "expected_after_load_delta": total_packed,
        },
        "shared_memory": shared_section,
        "categories": categories,
        "files": [
            {"path": rel, "bytes": (out_dir / rel).stat().st_size, "md5": digest}
            for rel, digest in sorted(content_hashes.items())
        ],
        "scrub": {
            "findings": len(scrub["findings"]),
            "quarantined_items": len(scrub["findings"]),
            "denied_paths": len(scrub["denied_paths"]),
            "released": len(scrub["released"]),
            "report": "logs/scrub-report.json",
        },
        "archive": {
            "encrypt": "off",
            "destinations": list(selection.get("destinations") or []),
        },
        "owner_gate": {
            "required": True,
            "approved_by": None,
            "approved_at": None,
            "approval_text": None,
        },
        "load": {"status": "not_loaded", "before": None, "after": None},
    }

