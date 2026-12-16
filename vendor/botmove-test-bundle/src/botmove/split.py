"""Split facts that are over 450 characters.

Each part ends with `` (part N of M)``, stays at or under 450 characters
(500 is the platform cap), and the parts rejoin to the original text.
Splits fall on a sentence boundary when one fits in the budget.
"""

from __future__ import annotations

import re

DEFAULT_LIMIT = 450
HARD_CAP = 500
_LABEL = re.compile(r" \(part (\d+) of (\d+)\)$")


def part_label(number: int, total: int) -> str:
    return f" (part {number} of {total})"


def rejoin(parts: list[str]) -> str:
    """Drop the part labels and concatenate. A single unlabelled fact is returned as-is."""
    if len(parts) == 1 and not _LABEL.search(parts[0]):
        return parts[0]
    bodies: list[str] = []
    total = len(parts)
    for index, part in enumerate(parts, start=1):
        match = _LABEL.search(part)
        if not match or int(match.group(1)) != index or int(match.group(2)) != total:
            raise ValueError("part label is missing or out of order")
        bodies.append(part[: match.start()])
    return "".join(bodies)


def _best_cut(text: str, start: int, window_end: int) -> int:
    window = text[start:window_end]
    for separator in (". ", "! ", "? ", "; ", ", ", " "):
        index = window.rfind(separator)
        if index > 0:
            return start + index + len(separator)
    return -1


def _pack(text: str, budget: int) -> list[str]:
    if budget < 1:
        raise ValueError("split budget is too small")
    parts: list[str] = []
    start = 0
    length = len(text)
    while start < length:
        if length - start <= budget:
            parts.append(text[start:])
            break
        cut = _best_cut(text, start, start + budget)
        if cut <= start:
            cut = start + budget
        parts.append(text[start:cut])
        start = cut
    return parts


def split_text(text: str, limit: int = DEFAULT_LIMIT) -> list[str]:
    """Return one string, or labelled parts that each fit in ``limit``."""
    if limit > HARD_CAP:
        raise ValueError("limit cannot exceed the 500 character cap")
    if len(text) <= limit:
        return [text]
    bodies = [text]
    guess = 2
    for _ in range(16):
        label_len = len(part_label(guess, guess))
        bodies = _pack(text, limit - label_len)
        produced = len(bodies)
        if produced <= guess and all(
            len(body) + len(part_label(index, produced)) <= limit
            for index, body in enumerate(bodies, start=1)
        ):
            break
        guess = max(produced, guess + 1)
    total = len(bodies)
    labelled = [f"{body}{part_label(index, total)}" for index, body in enumerate(bodies, start=1)]
    for piece in labelled:
        if len(piece) > limit:
            raise RuntimeError("a split part is over the limit")
    if rejoin(labelled) != text:
        raise RuntimeError("split parts do not rejoin to the original text")
    return labelled


def looks_truncated(text: str) -> bool:
    """Hold back facts that look cut off by the memory store.

    A fact near 500 characters, or a long fact that ends mid-word, is not
    complete enough to split and load.
    """
    length = len(text)
    if length < 400:
        return False
    stripped = text.rstrip()
    if not stripped:
        return False
    ends_clean = stripped[-1] in ".!?\"')]"
    if 490 <= length <= HARD_CAP:
        return True
    if length > HARD_CAP and not ends_clean:
        return True
    if 451 <= length < 490 and not ends_clean:
        return True
    return False
