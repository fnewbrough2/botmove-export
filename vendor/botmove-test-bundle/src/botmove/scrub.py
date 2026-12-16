"""Secret scanner.

Memory facts that match are quarantined whole. File text is copied with each
match replaced by X characters of the same length, and the original is left
out. Reasons are names such as ``openai_style_key``. Matched values are never
returned.
"""

from __future__ import annotations

import io
import math
import re
import shutil
import subprocess
import tarfile
from collections import Counter
from pathlib import Path

Span = tuple[int, int, str]

_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "private_key",
        re.compile(
            r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----"
            r"|-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"
        ),
    ),
    ("openai_style_key", re.compile(r"\bsk-[A-Za-z0-9]{16,}\b")),
    ("github_token", re.compile(r"\b(?:ghp_|github_pat_)[A-Za-z0-9_]{16,}\b")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("slack_token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}")),
    ("bearer_token", re.compile(r"(?i)\bbearer\s+[A-Za-z0-9\-._~+/]{16,}={0,2}")),
    (
        "jwt",
        re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"),
    ),
    (
        "connection_string",
        re.compile(r"(?i)\b(?:postgres|postgresql|mysql|mongodb(?:\+srv)?|redis|amqp)://[^\s/@:]+:[^\s/@]+@"),
    ),
    (
        "otp",
        re.compile(
            r"(?i)\b(?:otp|one-time code|verification code)\b(?:\s*(?:is|:))?\s*\d{4,8}\b"
        ),
    ),
]

_ASSIGNMENT = re.compile(
    r"(?i)\b(?:password|passwd|secret|api[_-]?key|access[_-]?key|client[_-]?secret|token)\s*[=:]\s*['\"]?[^\s'\"]{8,}"
)
_CARD = re.compile(r"(?<!\d)\d(?:[ -]?\d){12,18}(?!\d)")
_ENTROPY = re.compile(r"[A-Za-z0-9+/_=-]{24,}")
_KEY_LINE = re.compile(
    r"(?i)\b(?:api[_-]?key|access[_-]?key|secret|token|password|private[_-]?key)\b"
)


def _value_looks_secret(value: str) -> bool:
    if any(char.isdigit() for char in value) and len(value) >= 8:
        return True
    return len(value) >= 20


def _luhn(number: str) -> bool:
    digits = [int(char) for char in number]
    total = 0
    for index, digit in enumerate(reversed(digits)):
        if index % 2 == 1:
            digit *= 2
            if digit > 9:
                digit -= 9
        total += digit
    return total % 10 == 0


def _entropy(value: str) -> float:
    counts = Counter(value)
    length = len(value)
    return -sum((count / length) * math.log2(count / length) for count in counts.values())


def _overlaps(spans: list[Span], start: int, end: int) -> bool:
    return any(start < existing_end and end > existing_start for existing_start, existing_end, _ in spans)


def find_spans(text: str) -> list[Span]:
    """Locate secret-shaped spans. The caller must not log the slices."""
    spans: list[Span] = []
    for reason, pattern in _PATTERNS:
        for match in pattern.finditer(text):
            spans.append((match.start(), match.end(), reason))
    for match in _ASSIGNMENT.finditer(text):
        raw = match.group(0)
        value = re.split(r"[=:]", raw, maxsplit=1)[1].strip().strip("'\"")
        if _value_looks_secret(value):
            spans.append((match.start(), match.end(), "assignment"))
    for match in _CARD.finditer(text):
        digits = re.sub(r"\D", "", match.group(0))
        if 13 <= len(digits) <= 19 and _luhn(digits):
            spans.append((match.start(), match.end(), "card_number"))
    for line_match in re.finditer(r"[^\n]*", text):
        line = line_match.group(0)
        if not _KEY_LINE.search(line):
            continue
        for token in _ENTROPY.finditer(line):
            value = token.group(0)
            if not (any(char.isalpha() for char in value) and any(char.isdigit() for char in value)):
                continue
            if _entropy(value) < 3.5:
                continue
            start = line_match.start() + token.start()
            end = line_match.start() + token.end()
            if not _overlaps(spans, start, end):
                spans.append((start, end, "high_entropy"))
    spans.sort(key=lambda item: (item[0], -(item[1] - item[0])))
    merged: list[Span] = []
    for start, end, reason in spans:
        if merged and start < merged[-1][1]:
            prev_start, prev_end, prev_reason = merged[-1]
            merged[-1] = (prev_start, max(prev_end, end), prev_reason)
            continue
        if merged and start == merged[-1][0]:
            continue
        merged.append((start, end, reason))
    return merged


def scan_reasons(text: str) -> list[str]:
    reasons: list[str] = []
    for _start, _end, reason in find_spans(text):
        if reason not in reasons:
            reasons.append(reason)
    return reasons


def redact_text(text: str) -> tuple[str, list[str]]:
    """Replace each match with X characters. Returns the copy and the reasons."""
    spans = find_spans(text)
    if not spans:
        return text, []
    chars = list(text)
    reasons: list[str] = []
    for start, end, reason in spans:
        if reason not in reasons:
            reasons.append(reason)
        for index in range(start, end):
            chars[index] = "X"
    return "".join(chars), reasons


_TEXT_SUFFIXES = {
    ".txt",
    ".md",
    ".json",
    ".jsonl",
    ".yaml",
    ".yml",
    ".toml",
    ".csv",
    ".tsv",
    ".py",
    ".html",
    ".css",
    ".js",
    ".xml",
}


def is_text_path(path: Path) -> bool:
    if path.suffix.lower() not in _TEXT_SUFFIXES and path.suffix != "":
        return False
    sample = path.read_bytes()[:4096]
    return b"\x00" not in sample


def blind(text: str, exempt: list[str]) -> str:
    """Blank exact exempt strings so a second pass can ignore released facts."""
    for item in exempt:
        if item:
            text = text.replace(item, " " * len(item))
    return text


def _open_tar(path: Path) -> tarfile.TarFile:
    if path.name.endswith(".tar.zst"):
        if shutil.which("zstd") is None:
            raise OSError("zstd is not installed")
        raw = subprocess.check_output(["zstd", "-d", "-c", str(path)])
        return tarfile.open(fileobj=io.BytesIO(raw), mode="r:")
    return tarfile.open(path, mode="r:")


def scan_tree(root: Path, released_texts: list[str] | None = None) -> list[str]:
    """Return safe problem lines for a finished pack. Matched values are not included."""
    from botmove.denylist import reason_for_parts

    released_texts = released_texts or []
    problems: list[str] = []

    def check_name(relative: str) -> None:
        reason = reason_for_parts(relative.split("/"))
        if reason:
            problems.append(f"{relative} matches {reason}")

    def check_text(relative: str, text: str) -> None:
        reasons = scan_reasons(blind(text, released_texts))
        if reasons:
            problems.append(f"{relative} matches {reasons[0]}")

    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        relative = path.relative_to(root).as_posix()
        check_name(relative)
        if path.name.endswith((".tar", ".tar.zst")):
            try:
                handle = _open_tar(path)
            except (OSError, tarfile.TarError):
                problems.append(f"{relative} could not be opened")
                continue
            with handle:
                for member in handle.getmembers():
                    if member.name.startswith("/") or ".." in Path(member.name).parts:
                        problems.append(f"{relative} has an unsafe member")
                        continue
                    check_name(member.name)
                    if not member.isfile():
                        continue
                    suffix = Path(member.name).suffix.lower()
                    if suffix not in _TEXT_SUFFIXES and suffix != "":
                        continue
                    extracted = handle.extractfile(member)
                    if extracted is None:
                        continue
                    data = extracted.read()
                    if b"\x00" in data[:4096]:
                        continue
                    check_text(f"{relative}:{member.name}", data.decode("utf-8", errors="replace"))
            continue
        if is_text_path(path):
            check_text(relative, path.read_text(encoding="utf-8", errors="replace"))
    return problems
