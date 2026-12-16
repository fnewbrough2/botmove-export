"""Where a pack is copied.

A destination is either a local folder (a disk, an external drive, or any
mounted network share) or an rclone remote:path. rclone covers S3-compatible
stores, Google Drive, Dropbox, OneDrive, Box, Azure Blob, and the other
remotes rclone supports. Credentials stay in the user's rclone config.

Add a backend by subclassing nothing: implement ``nonempty``, ``put_tree``,
and ``get_tree``, then call ``register_backend``.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from botmove.errors import BotmoveError
from botmove.scrub import redact_text

_RCLONE_REMOTE = re.compile(r"^[A-Za-z][A-Za-z0-9_+.-]*:")
_WINDOWS_DRIVE = re.compile(r"^[A-Za-z]:[\\/]")


@dataclass(frozen=True)
class Destination:
    kind: str
    dest: str
    raw: str


def parse_destination(raw: str) -> Destination:
    text = raw.strip()
    if not text:
        raise BotmoveError("destination is empty")
    if text.startswith("rclone:"):
        remote = text[len("rclone:") :]
        if ":" not in remote:
            raise BotmoveError("an rclone destination looks like remote:path")
        return Destination("rclone", remote, text)
    if text.startswith("local:"):
        return Destination("local", text[len("local:") :], text)
    if _WINDOWS_DRIVE.match(text) or text.startswith(("/", "./", "../", "~")):
        return Destination("local", text, text)
    if text.startswith(":") or _RCLONE_REMOTE.match(text):
        return Destination("rclone", text, text)
    return Destination("local", text, text)


def place(destination: Destination, pack_name: str) -> Destination:
    """Put the pack in ``<dest>/<pack name>`` unless the dest already ends with it."""
    bare = destination.dest.rstrip("/\\")
    if bare.endswith("/" + pack_name) or bare.endswith("\\" + pack_name) or bare == pack_name:
        target = bare
    elif destination.kind == "rclone":
        target = f"{bare}/{pack_name}"
    else:
        target = str(Path(bare) / pack_name)
    return Destination(destination.kind, target, destination.raw)


class Backend:
    """The three operations every storage backend implements."""

    kind = "base"

    def nonempty(self, dest: str) -> bool:
        raise NotImplementedError

    def put_tree(self, source: Path, dest: str) -> None:
        raise NotImplementedError

    def get_tree(self, dest: str, target: Path) -> None:
        raise NotImplementedError


class LocalBackend(Backend):
    """A folder on a local disk, an external drive, or a mounted share."""

    kind = "local"

    def _path(self, dest: str) -> Path:
        return Path(dest).expanduser()

    def nonempty(self, dest: str) -> bool:
        path = self._path(dest)
        return path.exists() and any(path.iterdir())

    def put_tree(self, source: Path, dest: str) -> None:
        target = self._path(dest)
        if self.nonempty(dest):
            raise BotmoveError(f"{target} already has files. Botmove does not overwrite a pack.")
        target.mkdir(parents=True, exist_ok=True)
        for item in source.iterdir():
            destination = target / item.name
            if item.is_dir():
                shutil.copytree(item, destination)
            else:
                shutil.copy2(item, destination)

    def get_tree(self, dest: str, target: Path) -> None:
        source = self._path(dest)
        if not source.is_dir():
            raise BotmoveError(f"nothing to read at {source}")
        target.mkdir(parents=True, exist_ok=True)
        for item in source.iterdir():
            destination = target / item.name
            if item.is_dir():
                shutil.copytree(item, destination)
            else:
                shutil.copy2(item, destination)


class RcloneError(BotmoveError):
    def __init__(self, returncode: int, message: str) -> None:
        super().__init__(message)
        self.returncode = returncode


class RcloneBackend(Backend):
    """Copy through the ``rclone`` binary. Auth stays in the user's rclone config."""

    kind = "rclone"

    def __init__(self, executable: str = "rclone") -> None:
        self.executable = executable

    def _run(self, args: list[str]) -> subprocess.CompletedProcess[str]:
        if shutil.which(self.executable) is None and self.executable == "rclone":
            raise BotmoveError(
                "rclone is not installed. Install it and run rclone config. "
                "Botmove does not store cloud credentials."
            )
        try:
            return subprocess.run(
                [self.executable, *args],
                check=False,
                capture_output=True,
                text=True,
            )
        except OSError as exc:
            raise BotmoveError("could not run rclone") from exc

    def _ok(self, proc: subprocess.CompletedProcess[str], dest: str) -> None:
        if proc.returncode == 0:
            return
        message, _reasons = redact_text((proc.stderr or proc.stdout or "rclone failed").strip())
        lowered = message.lower()
        if proc.returncode != 0 and "not found" in lowered:
            raise RcloneError(proc.returncode, message or "directory not found")
        raise BotmoveError(f"rclone failed for {dest}: {message or 'unknown error'}")

    def nonempty(self, dest: str) -> bool:
        proc = self._run(["lsf", dest, "--recursive", "--files-only"])
        if proc.returncode == 0:
            return bool(proc.stdout.strip())
        message, _reasons = redact_text(proc.stderr or "")
        if "not found" in message.lower():
            return False
        raise BotmoveError(f"could not list {dest}: {message or 'rclone failed'}")

    def put_tree(self, source: Path, dest: str) -> None:
        proc = self._run(["copy", str(source), dest])
        self._ok(proc, dest)

    def get_tree(self, dest: str, target: Path) -> None:
        target.mkdir(parents=True, exist_ok=True)
        proc = self._run(["copy", dest, str(target)])
        self._ok(proc, dest)


_REGISTRY: dict[str, type[Backend]] = {
    "local": LocalBackend,
    "rclone": RcloneBackend,
}


def register_backend(kind: str, backend: type[Backend]) -> None:
    """Register another storage kind. ``kind`` is the name ``parse`` would return."""
    _REGISTRY[kind] = backend


def open_backend(kind: str) -> Backend:
    try:
        cls = _REGISTRY[kind]
    except KeyError as exc:
        known = ", ".join(sorted(_REGISTRY))
        raise BotmoveError(f"unknown storage backend {kind}. Known backends: {known}") from exc
    return cls()
