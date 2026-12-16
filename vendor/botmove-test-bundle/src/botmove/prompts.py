"""Loader instructions. A bot saves its own memories. This tool only prepares them."""

from __future__ import annotations

from botmove.models import MEMORY_TYPES


def _count_table(manifest: dict) -> str:
    lines = ["| Type | Packed |", "| --- | --- |"]
    for memory_type in MEMORY_TYPES:
        packed = manifest["memory"]["by_type"][memory_type]["packed"]
        lines.append(f"| {memory_type} | {packed} |")
    lines.append(f"| total | {manifest['memory']['total_packed']} |")
    return "\n".join(lines)


def _shared_rules(manifest: dict) -> str:
    shared = manifest.get("shared_memory") or {}
    if manifest["bot"]["kind"] == "shared_memory":
        bot = shared.get("designated_bot") or "the designated bot"
        return (
            f"This pack is the account shared memory. Load it **once**, with **{bot}**, "
            "on the target account. Do that **before** any per-bot pack. "
            "No other bot should load this pack."
        )
    return (
        "Load this bot pack only after the shared memory pack has been loaded once "
        "on the target account and its before/after counts have been checked. "
        "Facts that already live in the shared pack were left out of this pack on purpose."
    )


def render_load_prompt(manifest: dict) -> str:
    name = manifest["bot"]["name"]
    return f"""# Load prompt: {name}

{_shared_rules(manifest)}

You can save memories only with your own memory tool. An outside tool cannot write them for you.

## Before
1. Check `MD5SUMS.txt` (`md5sum -c MD5SUMS.txt`). Stop if any line fails.
2. Count your current memories of each type: user_profile, behavior, workstream, world. These are the before counts.

## Load
3. Read every line in `memory/*.jsonl`.
4. Save each fact word for word. Do not summarise, merge, or rewrite it. Keep any "(part N of M)" label exactly as written.
5. If you already have that fact, skip it. Do not overwrite it. Record its id under skipped_existing.

## After
6. Count each memory type again.
7. For every type, check: after = before + packed − skipped_existing. Packed counts are below and in `manifest.json`.
8. Write `load-report.json` with `before`, `after`, and `skipped_existing` objects, one number per type.
9. If the equation fails, stop and name the type. Do not keep loading.

{_count_table(manifest)}
"""


def render_checklist(manifest: dict) -> str:
    name = manifest["bot"]["name"]
    shared = manifest.get("shared_memory") or {}
    if manifest["bot"]["kind"] == "shared_memory":
        opener = (
            f"Designated bot: `{shared.get('designated_bot') or '(set this before loading)'}`\n\n"
            "- [ ] One bot on the target account is chosen to load this pack\n"
            "- [ ] This pack is loaded once, before any per-bot pack\n"
            "- [ ] No second bot loads this pack"
        )
    else:
        opener = (
            "- [ ] The shared memory pack was loaded once, and its counts were checked\n"
            "- [ ] This bot pack is loaded only after that"
        )
    category_lines = []
    for key, value in manifest.get("categories", {}).items():
        if isinstance(value, str):
            category_lines.append(f"- [ ] {key}: {value}")
    categories = "\n".join(category_lines)
    return f"""# Checklist: {name}

The target bot saves its own memories, avatar, voice, routines, and profile. This pack only prepares the material and the expected counts.

{opener}
- [ ] `md5sum -c MD5SUMS.txt` passed
- [ ] Before counts were written down, per memory type
- [ ] Each packed fact was saved word for word, including "(part N of M)" labels
- [ ] Existing facts were left as they were, and their ids were listed as skipped
- [ ] After counts match: after = before + packed − skipped_existing

## Expected packed counts

{_count_table(manifest)}

## Categories

{categories}

Quarantined facts and files on the deny-list are not in this pack. Counts of held-back items are in `manifest.json` and `logs/scrub-report.json`. The report has ids and reasons, not the held-back text.
"""


def render_readme(manifest: dict) -> str:
    return f"""# How to load {manifest['bot']['name']}

{_shared_rules(manifest)}

1. Read `CHECKLIST.md` and `LOAD-PROMPT.md`.
2. Send `LOAD-PROMPT.md` to the bot that should load this pack. For the shared pack, that is one designated bot, and it happens before the other packs.
3. The bot records before counts, saves each memory itself, then records after counts.
4. Run `botmove verify` with the bot's `load-report.json`.
5. Set avatar, voice, routines, skills, and profile from the files in this pack. A routine tied to the old inbox is listed so it can be left behind.
6. Sign in to connectors on the new account yourself. Secrets are not in this pack.

Pack id: `{manifest['pack_id']}`
"""


def render_readable(packed: list) -> str:
    by_type: dict[str, list] = {memory_type: [] for memory_type in MEMORY_TYPES}
    for fact in packed:
        by_type[fact.type].append(fact)
    lines = ["# Memories", "", f"Packed {len(packed)} facts.", ""]
    for memory_type in MEMORY_TYPES:
        facts = by_type[memory_type]
        lines.append(f"## {memory_type} ({len(facts)})")
        lines.append("")
        for fact in facts:
            date = fact.date or "undated"
            lines.append(f"### {date} `{fact.id}`")
            lines.append("")
            lines.append(fact.text)
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"
