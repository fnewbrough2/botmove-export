"""Validate a selection file. Unknown keys are rejected."""

from __future__ import annotations

import re
from typing import Any

from botmove.errors import BotmoveError
from botmove.models import MEMORY_TYPES

SCHEMA = "botmove.selection/1"
_SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
_TOP = {
    "schema",
    "selection_id",
    "source_kind",
    "bot",
    "owner_pool",
    "memory",
    "profile",
    "persona",
    "skills",
    "routines",
    "avatar",
    "voice",
    "files",
    "shared_memory",
    "destinations",
    "release_ids",
    "decided_by",
    "decided_at",
}
_MEMORY = {"mode", "exclude_ids", "include_ids", "exclude_tags", "date_from", "date_to"}
_MODES = {"keep", "skip", "items"}
_SWITCH = {"keep", "skip"}


def _object(value: Any, label: str) -> dict:
    if not isinstance(value, dict):
        raise BotmoveError(f"{label} must be an object")
    return value


def _unknown(obj: dict, allowed: set[str], label: str) -> None:
    extra = sorted(set(obj) - allowed)
    if extra:
        raise BotmoveError(f"{label} has unknown keys: {', '.join(extra)}")


def validate_selection(data: Any) -> dict:
    selection = _object(data, "selection")
    _unknown(selection, _TOP, "selection")
    if selection.get("schema") != SCHEMA:
        raise BotmoveError(f"selection schema must be {SCHEMA}")
    for key in ("selection_id", "source_kind", "bot", "decided_by", "decided_at"):
        if not isinstance(selection.get(key), str) or not selection[key].strip():
            raise BotmoveError(f"selection.{key} is required")
    if selection["source_kind"] not in {"bot", "shared_memory"}:
        raise BotmoveError("source_kind must be bot or shared_memory")
    if not _SLUG.fullmatch(selection["bot"]):
        raise BotmoveError("selection.bot must be a lowercase slug")
    owner = _object(selection.get("owner_pool"), "owner_pool")
    _unknown(owner, {"mode", "drop_bot_copies"}, "owner_pool")
    if owner.get("mode") != "shared_once" or not isinstance(owner.get("drop_bot_copies"), bool):
        raise BotmoveError("owner_pool needs mode shared_once and drop_bot_copies true or false")
    memory = _object(selection.get("memory"), "memory")
    _unknown(memory, set(MEMORY_TYPES), "memory")
    missing = [memory_type for memory_type in MEMORY_TYPES if memory_type not in memory]
    if missing:
        raise BotmoveError("memory is missing " + ", ".join(missing))
    for memory_type in MEMORY_TYPES:
        block = _object(memory[memory_type], f"memory.{memory_type}")
        _unknown(block, _MEMORY, f"memory.{memory_type}")
        mode = block.get("mode")
        if mode not in _MODES:
            raise BotmoveError(f"memory.{memory_type} mode must be keep, skip, or items")
        if mode == "items" and not block.get("include_ids"):
            raise BotmoveError(f"memory.{memory_type} items mode needs include_ids")
        for list_key in ("exclude_ids", "include_ids", "exclude_tags"):
            if list_key in block and (
                not isinstance(block[list_key], list) or not all(isinstance(item, str) for item in block[list_key])
            ):
                raise BotmoveError(f"memory.{memory_type}.{list_key} must be a list of strings")
        for date_key in ("date_from", "date_to"):
            if date_key in block and block[date_key] is not None and not isinstance(block[date_key], str):
                raise BotmoveError(f"memory.{memory_type}.{date_key} must be a date or null")
    for key in ("profile", "persona", "avatar", "voice"):
        if selection.get(key) not in _SWITCH:
            raise BotmoveError(f"selection.{key} must be keep or skip")
    for key in ("skills", "routines", "files"):
        block = _object(selection.get(key), key)
        _unknown(block, {"mode", "names", "ids", "roots", "skip_tied_to_old_inbox"}, key)
        if block.get("mode") not in _MODES:
            raise BotmoveError(f"{key} mode must be keep, skip, or items")
        if block["mode"] == "items":
            item_key = {"skills": "names", "routines": "ids", "files": "roots"}[key]
            values = block.get(item_key)
            if not isinstance(values, list) or not values:
                raise BotmoveError(f"{key} items mode needs {item_key}")
        if key == "routines" and "skip_tied_to_old_inbox" in block and not isinstance(
            block["skip_tied_to_old_inbox"], bool
        ):
            raise BotmoveError("routines.skip_tied_to_old_inbox must be true or false")
        if key == "files" and "roots" in block and (
            not isinstance(block["roots"], list) or not all(isinstance(item, str) for item in block["roots"])
        ):
            raise BotmoveError("files.roots must be a list of strings")
    if "shared_memory" in selection:
        shared = _object(selection["shared_memory"], "shared_memory")
        _unknown(
            shared,
            {"load_once", "designated_bot", "load_before_bot_packs", "dedupe_against"},
            "shared_memory",
        )
        bot = shared.get("designated_bot")
        if bot is not None and bot != "" and not (isinstance(bot, str) and _SLUG.fullmatch(bot)):
            raise BotmoveError("designated_bot must be a lowercase slug")
    if "destinations" in selection:
        dests = selection["destinations"]
        if not isinstance(dests, list) or not all(isinstance(item, str) and item.strip() for item in dests):
            raise BotmoveError("destinations must be a list of non-empty strings")
    if "release_ids" in selection:
        released = selection["release_ids"]
        if not isinstance(released, list) or not all(isinstance(item, str) for item in released):
            raise BotmoveError("release_ids must be a list of strings")
    if selection["source_kind"] == "shared_memory" and selection["bot"] != "shared":
        raise BotmoveError("the shared memory selection uses the slug shared")
    return selection
