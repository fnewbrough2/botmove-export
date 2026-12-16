"""MD5 sums in the GNU md5sum text layout."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from botmove.errors import BotmoveError

_LINE = re.compile(r"^([0-9a-f]{32}) [ *](.+)$")


def md5_bytes(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()


def md5_file(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def list_files(root: Path) -> list[Path]:
    files = [path for path in root.rglob("*") if path.is_file() and not path.is_symlink()]
    files.sort(key=lambda path: path.relative_to(root).as_posix())
    return files


def render_md5sums(entries: list[tuple[str, str]]) -> str:
    """``entries`` are ``(relative posix path, md5)``."""
    lines = [f"{digest}  {rel}" for rel, digest in sorted(entries, key=lambda item: item[0])]
    return "\n".join(lines) + "\n"


def write_md5sums(root: Path, filename: str = "MD5SUMS.txt") -> Path:
    entries: list[tuple[str, str]] = []
    for path in list_files(root):
        rel = path.relative_to(root).as_posix()
        if rel == filename:
            continue
        entries.append((rel, md5_file(path)))
    target = root / filename
    target.write_text(render_md5sums(entries), encoding="utf-8")
    return target


def parse_md5sums(text: str) -> list[tuple[str, str]]:
    entries: list[tuple[str, str]] = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        match = _LINE.match(line)
        if not match:
            raise BotmoveError(f"MD5SUMS line {line_no} is not a checksum line")
        rel = match.group(2)
        if rel.startswith("./"):
            rel = rel[2:]
        if rel.startswith("/") or ".." in Path(rel).parts:
            raise BotmoveError(f"MD5SUMS line {line_no} has an unsafe path")
        entries.append((rel, match.group(1)))
    return entries


def hashes_of(root: Path, skip: set[str] | None = None) -> list[tuple[str, str]]:
    skip = skip or set()
    entries = []
    for path in list_files(root):
        rel = path.relative_to(root).as_posix()
        if rel in skip:
            continue
        entries.append((rel, md5_file(path)))
    return entries
