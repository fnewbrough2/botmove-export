"""Anchored full-text recovery of cut memory facts from original source material (read-only).

A cut fact is recovered only when the source text STARTS with the whole cut text (minus a trailing
ellipsis or "(trimmed)"), compared in a canonical form that ignores markdown emphasis, quote/dash style
and whitespace, and exactly one distinct longer candidate exists (candidates that are prefixes of the
longest count as one). Provenance: source path and offset (line number, or JSON line:key path).
"""
from __future__ import annotations

import json
import os
import re
import unicodedata
from pathlib import Path

TEXT_SUFFIX = {".md", ".txt", ".json", ".jsonl", ".csv", ".tsv", ".yaml", ".yml", ".log", ""}
SKIP_DIRS = {"venv", ".venv", "node_modules", ".git", "site-packages", "__pycache__", ".cache"}
PREFIX = re.compile(r"^\s*(?:\|\s*)?(?:[-*•>]+|\d+[.)])?\s*(?:\((?:learned [^)]*|\d{4}-\d{2}-\d{2})\)\s*|\[\d{4}-\d{2}-\d{2}\]\s*)?(?:\*\*[^*]{0,40}\*\*:?\s*)?")
TRAIL = re.compile(r"\s*(?:\|.*)?$")


def canon(text: str) -> str:
    t = unicodedata.normalize("NFKC", text)
    t = t.translate(str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-",
                                   "\u2014": "-", "\u2212": "-", "\u00a0": " "}))
    t = re.sub(r"(\*\*|__|`)", "", t)
    return re.sub(r"\s+", " ", t).strip()


CUT_LABEL = re.compile(r"\s*(\[[^\]]{0,80}\b(cut|truncated|trimmed)\b[^\]]{0,80}\]|\((trimmed|truncated)[^)]{0,60}\))\s*$", re.I)


def strip_cut_markers(text: str) -> str:
    t = text.strip()
    while True:
        u = CUT_LABEL.sub("", re.sub(r"[*_`]+$", "", t).rstrip()).rstrip()
        if u == t:
            break
        t = u
    return re.sub(r"(\u2026|\.\.\.)$", "", t).rstrip()


def clean_unit(text: str) -> str:
    t = PREFIX.sub("", text, count=1)
    return t.strip()


def _units(path: Path):
    try:
        data = path.read_bytes().decode("utf-8", "replace")
    except OSError:
        return
    if path.suffix.lower() in (".json", ".jsonl"):
        lines = data.splitlines() if path.suffix.lower() == ".jsonl" else [data]
        for ln_no, line in enumerate(lines, start=1):
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            stack = [(obj, "$")]
            while stack:
                x, kp = stack.pop()
                if isinstance(x, str):
                    for i, sub in enumerate(x.splitlines() or [x]):
                        yield f"{ln_no}:{kp}#{i}", sub
                elif isinstance(x, dict):
                    stack.extend((v, f"{kp}.{k}") for k, v in x.items())
                elif isinstance(x, list):
                    stack.extend((v, f"{kp}[{i}]") for i, v in enumerate(x))
        return
    for ln_no, line in enumerate(data.splitlines(), start=1):
        yield f"line {ln_no}", line


class SourceIndex:
    def __init__(self, roots: list[Path], max_bytes: int = 60_000_000):
        self.by_head: dict[str, list[tuple[str, str, str]]] = {}
        self.files = 0
        for root in roots:
            paths = [root] if root.is_file() else []
            if root.is_dir():
                for dp, dns, fns in os.walk(root):
                    dns[:] = [d for d in dns if d not in SKIP_DIRS and not d.endswith("-venv")]
                    paths += [Path(dp) / f for f in fns]
            for p in paths:
                if p.is_symlink() or p.suffix.lower() not in TEXT_SUFFIX:
                    continue
                try:
                    if p.stat().st_size > max_bytes:
                        continue
                except OSError:
                    continue
                self.files += 1
                for off, unit in _units(p):
                    full = clean_unit(unit)
                    c = canon(full)
                    if len(c) >= 40:
                        self.by_head.setdefault(c[:40], []).append((c, full, f"{p}@{off}"))

    def recover(self, cut_text: str) -> tuple[str | None, str, list[str]]:
        base = canon(clean_unit(strip_cut_markers(cut_text)))
        if len(base) < 40:
            return None, "too_short", []
        cands: dict[str, tuple[str, list[str]]] = {}
        for c, full, where in self.by_head.get(base[:40], []):
            if c.startswith(base) and len(c) > len(base) + 2:
                s = strip_cut_markers(full)
                if canon(s) != canon(full) and len(canon(s)) <= len(base) + 2:
                    continue  # the candidate is itself cut no longer than ours
                key = canon(s)
                prev = cands.get(key)
                cands[key] = (s, (prev[1] if prev else []) + [where])
        if not cands:
            return None, "none", []
        longest = max(cands, key=len)
        if all(longest.startswith(k) for k in cands):
            full, where = cands[longest]
            allw = sorted({w for _, ws in cands.values() for w in ws})
            return full, "unique", allw
        return None, "ambiguous", sorted({w for _, ws in cands.values() for w in ws})
