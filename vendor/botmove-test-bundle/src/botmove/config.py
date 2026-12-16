"""Local settings. The example file is committed. The real file is git-ignored.

Cloud credentials do not belong here. rclone keeps its own config, and an
age identity stays in the file the user already has.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from botmove.errors import BotmoveError

_FORBIDDEN_KEYS = {
    "token",
    "password",
    "secret",
    "api_key",
    "access_key",
    "credentials",
    "rclone_config",
    "secret_key",
    "private_key",
    "client_secret",
}


@dataclass
class Config:
    exports: str = "./exports"
    scratch: str = "./scratch"
    destinations: list[str] = field(default_factory=lambda: ["./archive"])
    owner_label: str = "owner"
    designated_bot: str = ""
    batch_size: int = 1
    encrypt: str = "off"
    age_recipient: str = ""
    age_identity: str = ""
    path: Path | None = None


def _reject(value: object, prefix: str = "") -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            if str(key).lower() in _FORBIDDEN_KEYS:
                raise BotmoveError(
                    f"config key {prefix}{key} is not allowed. "
                    "Keep credentials in rclone or age, not in botmove.toml."
                )
            _reject(item, f"{prefix}{key}.")
    elif isinstance(value, list):
        for item in value:
            _reject(item, prefix)
    elif isinstance(value, str) and ("PRIVATE KEY" in value or "AGE-SECRET-KEY" in value):
        raise BotmoveError("config contains key material. Remove it and leave only a public recipient or a path.")


def load_config(path: Path | None = None) -> Config:
    chosen = path if path is not None else Path("botmove.toml")
    if path is None and not chosen.exists():
        return Config()
    if not chosen.is_file():
        raise BotmoveError(f"config file not found: {chosen.name}")
    try:
        data = tomllib.loads(chosen.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise BotmoveError(f"could not read {chosen.name}") from exc
    if not isinstance(data, dict):
        raise BotmoveError("config must be a table")
    _reject(data)
    paths = data.get("paths") or {}
    owner = data.get("owner") or {}
    load = data.get("load") or {}
    batch = data.get("batch") or {}
    archive = data.get("archive") or {}
    destinations = archive.get("destinations", ["./archive"])
    if isinstance(destinations, str):
        destinations = [destinations]
    if not isinstance(destinations, list) or not all(isinstance(item, str) for item in destinations):
        raise BotmoveError("archive.destinations must be a list of strings")
    encrypt = str(archive.get("encrypt", "off"))
    if encrypt not in {"off", "age", "rclone-crypt"}:
        raise BotmoveError("archive.encrypt must be off, age, or rclone-crypt")
    try:
        batch_size = int(batch.get("size", 1))
    except (TypeError, ValueError) as exc:
        raise BotmoveError("batch.size must be a number from 1 to 3") from exc
    if not 1 <= batch_size <= 3:
        raise BotmoveError("batch.size must be from 1 to 3")
    return Config(
        exports=str(paths.get("exports", "./exports")),
        scratch=str(paths.get("scratch", "./scratch")),
        destinations=list(destinations),
        owner_label=str(owner.get("label", "owner")),
        designated_bot=str(load.get("designated_bot", "")),
        batch_size=batch_size,
        encrypt=encrypt,
        age_recipient=str(archive.get("age_recipient", "")),
        age_identity=str(archive.get("age_identity", "")),
        path=chosen,
    )
