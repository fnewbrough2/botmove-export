"""Stable fact ids. The same wording always yields the same id."""

from __future__ import annotations

import hashlib
import re

_TRANSLATE = str.maketrans(
    {
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2013": "-",
        "\u2014": "-",
        "\u00a0": " ",
        "\u200b": "",
    }
)


def normalise(text: str) -> str:
    """Trim, collapse whitespace, and fold curly quotes and dashes."""
    text = text.translate(_TRANSLATE).strip()
    return re.sub(r"\s+", " ", text)


def fact_id(text: str) -> str:
    """Return ``f-`` plus the first 12 hex characters of the normalised text."""
    digest = hashlib.sha256(normalise(text).encode("utf-8")).hexdigest()[:12]
    return f"f-{digest}"
