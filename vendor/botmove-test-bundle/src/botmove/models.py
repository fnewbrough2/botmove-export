"""Shared data shapes for an export and a memory fact."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from botmove.ids import fact_id

MEMORY_TYPES = ("user_profile", "behavior", "workstream", "world")

COUNT_FIELDS = (
    "collected",
    "dropped_dup_shared",
    "dropped_dup_other",
    "split_in",
    "split_out_parts",
    "quarantined",
    "withheld",
    "skipped_by_owner",
    "held_truncated",
    "packed",
)


def empty_counts() -> dict[str, int]:
    return {name: 0 for name in COUNT_FIELDS}


@dataclass
class Fact:
    type: str
    text: str
    source: str
    date: str | None = None
    tags: list[str] = field(default_factory=list)
    id: str = ""
    orig_id: str | None = None
    part: int | None = None
    of: int | None = None
    flags: list[str] = field(default_factory=list)
    status: str = "keep"
    reason: str | None = None
    kept_id: str | None = None

    def __post_init__(self) -> None:
        if self.type not in MEMORY_TYPES:
            raise ValueError(f"unknown memory type {self.type}")
        if not self.id:
            self.id = fact_id(self.text)


@dataclass
class Export:
    root: Path
    slug: str
    kind: str
    name: str
    title: str
    facts: list[Fact]
    sources: list[dict]
    profile: dict | None
    persona: str | None
    skills: list[tuple[str, Path]]
    routines: list[dict]
    voice: dict | None
    avatar: list[Path]
    files: list[Path]
