"""Scrub, hold back cut-off facts, dedupe, apply a selection, then split.

Every original fact ends with exactly one status. Counts reconcile with
``collected = kept + dropped + quarantined + withheld + skipped + held``
and ``packed = kept - split_in + split_out_parts``.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from botmove.errors import BotmoveError
from botmove.models import MEMORY_TYPES, Fact, empty_counts
from botmove.scrub import scan_reasons
from botmove.split import looks_truncated, split_text


@dataclass
class Classified:
    originals: list[Fact]
    packed: list[Fact]
    splits: dict[str, list[Fact]] = field(default_factory=dict)
    released_texts: list[str] = field(default_factory=list)


def _as_list(value: object) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise BotmoveError("selection lists must be lists of strings")
    return list(value)


def _selection_decision(fact: Fact, selection: dict) -> str:
    block = selection["memory"][fact.type]
    mode = block["mode"]
    if mode == "skip":
        return "skip"
    if fact.id in set(_as_list(block.get("exclude_ids"))):
        return "skip"
    excluded = set(_as_list(block.get("exclude_tags")))
    if excluded and set(fact.tags) & excluded:
        return "withheld"
    if mode == "items" and fact.id not in set(_as_list(block.get("include_ids"))):
        return "skip"
    if fact.date:
        date_from = block.get("date_from")
        date_to = block.get("date_to")
        if isinstance(date_from, str) and fact.date < date_from:
            return "skip"
        if isinstance(date_to, str) and fact.date > date_to:
            return "skip"
    return "keep"


def classify(
    facts: list[Fact],
    selection: dict,
    shared_ids: set[str] | None = None,
    release_ids: set[str] | None = None,
) -> Classified:
    """Return originals with a status, and the facts that should be packed."""
    shared_ids = shared_ids or set()
    release_ids = release_ids or set()
    known = {fact.id for fact in facts}
    for memory_type in MEMORY_TYPES:
        block = selection["memory"][memory_type]
        unknown = [item for item in _as_list(block.get("include_ids")) + _as_list(block.get("exclude_ids")) if item not in known]
        if unknown:
            raise BotmoveError(f"selection ids are not in this export: {', '.join(unknown)}")
    missing_release = sorted(release_ids - known)
    if missing_release:
        raise BotmoveError(f"release ids are not in this export: {', '.join(missing_release)}")

    originals: list[Fact] = []
    seen: dict[str, str] = {}
    for source in facts:
        fact = Fact(
            type=source.type,
            text=source.text,
            source=source.source,
            date=source.date,
            tags=list(source.tags),
            id=source.id,
            flags=list(source.flags),
        )
        reasons = scan_reasons(fact.text)
        if reasons and fact.id in release_ids:
            fact.flags.append("released")
        elif reasons:
            fact.status = "quarantine"
            fact.reason = reasons[0]
            originals.append(fact)
            continue
        if looks_truncated(fact.text):
            fact.status = "truncated"
            fact.reason = "truncated"
            fact.flags.append("possibly_truncated")
            originals.append(fact)
            continue
        if fact.id in shared_ids:
            fact.status = "dup"
            fact.reason = "shared"
            fact.kept_id = fact.id
            originals.append(fact)
            continue
        if fact.id in seen:
            fact.status = "dup"
            fact.reason = "other"
            fact.kept_id = seen[fact.id]
            originals.append(fact)
            continue
        seen[fact.id] = fact.id
        decision = _selection_decision(fact, selection)
        if decision == "skip":
            fact.status = "skip"
            fact.reason = "owner"
        elif decision == "withheld":
            fact.status = "withheld"
            fact.reason = "tag"
        else:
            fact.status = "keep"
        originals.append(fact)

    packed: list[Fact] = []
    splits: dict[str, list[Fact]] = {}
    released_texts: list[str] = []
    for fact in originals:
        if fact.status != "keep":
            continue
        pieces = split_text(fact.text) if len(fact.text) > 450 else [fact.text]
        if len(pieces) == 1:
            packed.append(fact)
            if "released" in fact.flags:
                released_texts.append(fact.text)
            continue
        parts: list[Fact] = []
        for index, piece in enumerate(pieces, start=1):
            part = Fact(
                type=fact.type,
                text=piece,
                source=fact.source,
                date=fact.date,
                tags=list(fact.tags),
                orig_id=fact.id,
                part=index,
                of=len(pieces),
                flags=list(fact.flags) + [f"split_from:{fact.id}"],
                status="keep",
            )
            if scan_reasons(part.text) and "released" not in fact.flags:
                raise BotmoveError("a split part still looks like a secret and was not packed")
            parts.append(part)
            packed.append(part)
        splits[fact.id] = parts
        if "released" in fact.flags:
            released_texts.append(fact.text)
            released_texts.extend(part.text for part in parts)
    return Classified(originals=originals, packed=packed, splits=splits, released_texts=released_texts)


def tally(result: Classified) -> dict[str, dict[str, int]]:
    by_type = {memory_type: empty_counts() for memory_type in MEMORY_TYPES}
    for fact in result.originals:
        counts = by_type[fact.type]
        counts["collected"] += 1
        if fact.status == "dup" and fact.reason == "shared":
            counts["dropped_dup_shared"] += 1
        elif fact.status == "dup":
            counts["dropped_dup_other"] += 1
        elif fact.status == "quarantine":
            counts["quarantined"] += 1
        elif fact.status == "withheld":
            counts["withheld"] += 1
        elif fact.status == "skip":
            counts["skipped_by_owner"] += 1
        elif fact.status == "truncated":
            counts["held_truncated"] += 1
        elif fact.status != "keep":
            raise BotmoveError(f"unknown fact status {fact.status}")
        if fact.id in result.splits:
            counts["split_in"] += 1
    for fact in result.packed:
        counts = by_type[fact.type]
        counts["packed"] += 1
        if fact.part:
            counts["split_out_parts"] += 1
    return by_type


def equation_errors(counts: dict[str, int]) -> list[str]:
    kept = (
        counts["collected"]
        - counts["dropped_dup_shared"]
        - counts["dropped_dup_other"]
        - counts["quarantined"]
        - counts["withheld"]
        - counts["skipped_by_owner"]
        - counts["held_truncated"]
    )
    errors = []
    if kept < 0:
        errors.append("kept count is negative")
    expected = kept - counts["split_in"] + counts["split_out_parts"]
    if expected != counts["packed"]:
        errors.append(f"packed {counts['packed']} does not match {expected}")
    if counts["split_in"] and counts["split_out_parts"] <= counts["split_in"]:
        errors.append("a split fact did not produce more than one part")
    return errors


def assert_equations(by_type: dict[str, dict[str, int]]) -> None:
    problems = []
    for memory_type, counts in by_type.items():
        for error in equation_errors(counts):
            problems.append(f"{memory_type}: {error}")
    if problems:
        raise BotmoveError("; ".join(problems))
