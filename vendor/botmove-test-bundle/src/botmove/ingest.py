"""Read a bot export or the shared memory export from a folder."""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

from botmove.checksums import md5_file
from botmove.denylist import deny_reason
from botmove.errors import BotmoveError
from botmove.jsonutil import read_json
from botmove.models import MEMORY_TYPES, Export, Fact

_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")


def _read_if_allowed(path: Path, root: Path) -> str:
    reason = deny_reason(path, root)
    if reason:
        raise BotmoveError(f"refusing to read {path.name} ({reason})")
    return path.read_text(encoding="utf-8")


def _source(path: Path, root: Path, label: str, kind: str, count: int) -> dict:
    return {
        "label": label,
        "kind": kind,
        "file": path.relative_to(root).as_posix(),
        "md5": md5_file(path),
        "count": count,
    }


def parse_jsonl(path: Path, root: Path, label: str, default_type: str | None = None) -> list[Fact]:
    facts: list[Fact] = []
    text = _read_if_allowed(path, root)
    for line_no, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            raise BotmoveError(f"{path.name} line {line_no} is not JSON") from exc
        if not isinstance(obj, dict):
            raise BotmoveError(f"{path.name} line {line_no} is not an object")
        memory_type = obj.get("type", default_type)
        body = obj.get("text")
        if memory_type not in MEMORY_TYPES or not isinstance(body, str) or not body.strip():
            raise BotmoveError(f"{path.name} line {line_no} needs a type and text")
        date = obj.get("date")
        if date is not None and not (isinstance(date, str) and _DATE.fullmatch(date)):
            raise BotmoveError(f"{path.name} line {line_no} has a bad date")
        tags = obj.get("tags") or []
        if not isinstance(tags, list) or not all(isinstance(tag, str) for tag in tags):
            raise BotmoveError(f"{path.name} line {line_no} has bad tags")
        facts.append(
            Fact(
                type=memory_type,
                text=body.strip(),
                source=label,
                date=date,
                tags=list(tags),
            )
        )
    return facts


def parse_markdown(path: Path, root: Path, label: str) -> list[Fact]:
    text = _read_if_allowed(path, root)
    declared: dict[str, int] = {}
    facts: list[Fact] = []
    sections = re.split(r"(?m)^##\s+", text)
    for section in sections[1:]:
        header, _, body = section.partition("\n")
        name = header.strip().lower()
        if name == "counts":
            for match in re.finditer(r"(user_profile|behavior|workstream|world)\s*:\s*(\d+)", body):
                declared[match.group(1)] = int(match.group(2))
            continue
        if name not in MEMORY_TYPES:
            continue
        for block in re.split(r"(?m)^###\s+", body)[1:]:
            head, _, rest = block.partition("\n")
            tokens = head.split()
            date = tokens[0] if tokens and _DATE.fullmatch(tokens[0]) else None
            tags = tokens[1:] if date else tokens
            body_text = rest.strip()
            if not body_text:
                continue
            facts.append(Fact(type=name, text=body_text, source=label, date=date, tags=tags))
    if declared:
        got = Counter(fact.type for fact in facts)
        mismatches = [
            f"{memory_type}: export says {declared[memory_type]}, parsed {got[memory_type]}"
            for memory_type in MEMORY_TYPES
            if declared.get(memory_type, got[memory_type]) != got[memory_type]
        ]
        if mismatches:
            raise BotmoveError("export counts do not match the parsed facts: " + "; ".join(mismatches))
    return facts


def _load_facts(root: Path, label: str, kind: str) -> tuple[list[Fact], list[dict]]:
    jsonl = root / "memory.jsonl"
    markdown = root / "memory.md"
    folder = root / "memory"
    present = [path for path in (jsonl, markdown) if path.exists()]
    if len(present) > 1:
        raise BotmoveError(f"{root.name} has both memory.jsonl and memory.md")
    if jsonl.exists():
        facts = parse_jsonl(jsonl, root, label)
        return facts, [_source(jsonl, root, label, kind, len(facts))]
    if markdown.exists():
        facts = parse_markdown(markdown, root, label)
        return facts, [_source(markdown, root, label, kind, len(facts))]
    if folder.is_dir():
        facts: list[Fact] = []
        sources: list[dict] = []
        typed = list(folder.glob("*.jsonl"))
        if not typed:
            return [], []
        for memory_type in MEMORY_TYPES:
            path = folder / f"{memory_type}.jsonl"
            if not path.exists():
                continue
            parsed = parse_jsonl(path, root, label, default_type=memory_type)
            facts.extend(parsed)
            sources.append(_source(path, root, f"{label}-{memory_type}", kind, len(parsed)))
        return facts, sources
    return [], []


def _skills(root: Path) -> list[tuple[str, Path]]:
    folder = root / "skills"
    found: list[tuple[str, Path]] = []
    if not folder.is_dir():
        return found
    for path in sorted(folder.glob("*/SKILL.md")):
        if deny_reason(path, root):
            continue
        found.append((path.parent.name, path))
    return found


def _routines(root: Path) -> list[dict]:
    path = root / "routines.json"
    if not path.exists():
        return []
    data = read_json(path)
    if isinstance(data, dict):
        data = data.get("routines", [])
    if not isinstance(data, list):
        raise BotmoveError(f"{root.name} routines.json must be a list")
    routines = []
    for index, item in enumerate(data, start=1):
        if not isinstance(item, dict):
            raise BotmoveError(f"{root.name} routine {index} is not an object")
        routine = dict(item)
        routine.setdefault("id", f"r-{index}")
        routine["tied_to_inbox"] = bool(item.get("tied_to_inbox") or item.get("tied_to_old_inbox"))
        routines.append(routine)
    return routines


def _avatar(root: Path) -> list[Path]:
    found: list[Path] = []
    for candidate in (root / "avatar.png", root / "avatar.jpg", root / "avatar.webp"):
        if candidate.is_file():
            found.append(candidate)
    folder = root / "avatar"
    if folder.is_dir():
        for path in sorted(folder.iterdir()):
            if path.is_file() and path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
                found.append(path)
    return [path for path in found if not deny_reason(path, root)]


def _files(root: Path) -> list[Path]:
    folder = root / "files"
    if not folder.is_dir():
        return []
    found = []
    for path in folder.rglob("*"):
        if path.is_file() or path.is_symlink():
            found.append(path)
    found.sort(key=lambda path: path.relative_to(root).as_posix())
    return found


def load_export(root: Path) -> Export:
    root = root.resolve()
    if not root.is_dir():
        raise BotmoveError(f"export folder does not exist: {root.name}")
    meta_path = root / "bot.json"
    meta = read_json(meta_path) if meta_path.exists() else {}
    if not isinstance(meta, dict):
        raise BotmoveError(f"{root.name}/bot.json is not an object")
    slug = str(meta.get("slug") or root.name)
    if not _SLUG.fullmatch(slug):
        raise BotmoveError(f"slug {slug!r} must be lowercase letters, numbers, and hyphens")
    kind = str(meta.get("kind") or ("shared_memory" if slug == "shared" else "bot"))
    if kind not in {"bot", "shared_memory"}:
        raise BotmoveError(f"{slug} has an unknown kind")
    label = "src-shared-pool" if kind == "shared_memory" else "src-own-memory"
    source_kind = "shared_owner_pool" if kind == "shared_memory" else "bot_own_memory"
    facts, sources = _load_facts(root, label, source_kind)
    profile = None
    profile_path = root / "profile.json"
    if profile_path.exists():
        profile = read_json(profile_path)
        if not isinstance(profile, dict):
            raise BotmoveError(f"{slug} profile.json is not an object")
    persona = None
    persona_path = root / "persona.md"
    if persona_path.exists():
        persona = _read_if_allowed(persona_path, root)
    voice = None
    voice_path = root / "voice.json"
    if voice_path.exists():
        voice = read_json(voice_path)
        if not isinstance(voice, dict):
            raise BotmoveError(f"{slug} voice.json is not an object")
    return Export(
        root=root,
        slug=slug,
        kind=kind,
        name=str(meta.get("name") or slug),
        title=str(meta.get("title") or ""),
        facts=facts,
        sources=sources,
        profile=profile,
        persona=persona,
        skills=_skills(root),
        routines=_routines(root),
        voice=voice,
        avatar=_avatar(root),
        files=_files(root),
    )
