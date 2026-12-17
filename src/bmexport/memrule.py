"""Memory-length rule (design decision, 0.4.6; hold-by-default, 0.4.8): every exported bot carries the under-500-character memory rule as a hard rule.

TEMPORARY WORKAROUND. Memory facts of 500 or more characters have been observed being cut off at 500 in memory exports, so every memory fact must be
one self-contained fact strictly under 500 characters (target 450 or fewer). The owner: keep this "until this problem is fixed". To retire it once the
platform stores long memories, set ENFORCE_MEMORY_LENGTH_RULE = False below (one place), or per run pass
--no-memory-length-rule (export-bot.sh pass 1, tools/botmove500.py pack and verify) or set BMX_MEMORY_LENGTH_RULE=off.
Then delete this module and its hooks (exporter.emit/finalize/render_load_prompt, botmove500 install()).

What it does while on:
  a) every package gets the rule fact (behavior), deduped if one is already there;
  b) every LOAD-PROMPT gets the hard-rule step right after Step 0, including a load-time gate: a fact that is not
     strictly under 500 characters, or that looks cut, is not saved and is listed under held_length;
  c) a fact of MEMORY_FACT_MAX_CHARS or more is held (held:split-in-memory-first) so the owner splits it in memory
     before the next export. Automatic export-time splitting is opt-in only (--split-at-export, for legacy dumps);
     those parts are tagged unreviewed. split_fact is that opt-in splitter (sentence groups, never truncated);
  d) verify fails a pack with no rule fact, no load step, any fact of MEMORY_FACT_MAX_CHARS or more, a cut marker,
     or a mid-word / unpunctuated ending (looks_cut, the same helper the exporter uses).
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

# ---- the one config spot (temporary workaround: remove once long memories are no longer cut) ----------------------
MEMORY_FACT_MAX_CHARS = 500          # every fact must be strictly UNDER this many characters
MEMORY_FACT_TARGET_CHARS = 450       # aim for this or fewer; 451-499 is a warning, not a ship block
MID_WORD_MIN_CHARS = 120             # mid-word / missing-final-punctuation checks apply above this length
ENFORCE_MEMORY_LENGTH_RULE = True    # default on; False (or --no-memory-length-rule) turns the whole rule off
RULE_DATE = "2026-12-16"
OFF_FLAG = "--no-memory-length-rule"
SPLIT_FLAG = "--split-at-export"     # opt-in: split 500+ facts at export time (legacy dumps); parts are unreviewed
ENV = "BMX_MEMORY_LENGTH_RULE"       # off/0/false/no turns it off for a run
SPLIT_TAG = "split:memory-length-rule"
UNREVIEWED_TAG = "unreviewed"        # export-time split parts (--split-at-export only) are not owner-reviewed
RULE_TAG = "memory-length-rule"
STEP_TITLE = "## Step 0b: Hard rule, memory length (do this before step 1)"
RULE_RX = re.compile(r"HARD RULE\b.{0,80}\bmemory length", re.I | re.S)

_forced_off = False
_split_at_export = False


def _owner() -> str:
    """Owner label for the rule text. The public build names the configured owner (settings), else "your owner"."""
    try:
        from bmexport import settings  # type: ignore[attr-defined]  # public build only
        names = list(getattr(settings, "OWNER_FIRST_NAMES", []) or [])
        return names[0] if names else ""
    except ImportError:
        return ""


def enabled() -> bool:
    if _forced_off or not ENFORCE_MEMORY_LENGTH_RULE:
        return False
    return os.environ.get(ENV, "on").strip().lower() not in ("off", "0", "false", "no")


def disable() -> None:
    global _forced_off
    _forced_off = True


def enable() -> None:
    global _forced_off
    _forced_off = False


def strip_off_flag(argv: list[str]) -> list[str]:
    """Remove --no-memory-length-rule from argv (turning the rule off for this run) and return the rest."""
    if OFF_FLAG in argv:
        disable()
    return [a for a in argv if a != OFF_FLAG]


def set_split_at_export(on: bool) -> None:
    """Turn export-time splitting on or off for this process. Default is off (split in memory first)."""
    global _split_at_export
    _split_at_export = bool(on)


def split_at_export() -> bool:
    """True only when this run opted in (--split-at-export or BMX_SPLIT_AT_EXPORT)."""
    if _split_at_export:
        return True
    return os.environ.get("BMX_SPLIT_AT_EXPORT", "").strip().lower() in ("1", "on", "true", "yes")


def strip_split_flag(argv: list[str]) -> list[str]:
    """Remove --split-at-export from argv (opting in for this run) and return the rest."""
    if SPLIT_FLAG in argv:
        set_split_at_export(True)
    else:
        set_split_at_export(False)
    return [a for a in argv if a != SPLIT_FLAG]


def rule_text(owner: str | None = None) -> str:
    owner = _owner() if owner is None else owner
    who, until = (f"from {owner} ", owner) if owner else ("", "your owner")
    n, target = MEMORY_FACT_MAX_CHARS, MEMORY_FACT_TARGET_CHARS
    text = (f"HARD RULE {who}(16 Dec 2026), memory length, temporary: every memory fact must be one self-contained "
            f"fact strictly under {n} characters (target {target} or fewer). Split anything longer in memory first into "
            f"several facts that each make sense alone, or keep it in a file or skill; never let a fact be cut off. "
            f"It works around long memories having been observed cut off at {n} characters and stays in force until "
            f"{until} says that issue is fixed.")
    assert len(text) < n, "the rule fact itself must be under the limit"
    return text


def is_rule(text: str) -> bool:
    return bool(RULE_RX.search(text or ""))


def load_step(owner: str | None = None) -> str:
    owner = _owner() if owner is None else owner
    who = owner or "your owner"
    n = MEMORY_FACT_MAX_CHARS
    return (
        f"{STEP_TITLE}\n\n"
        f"This is a hard rule from {who}, not a preference. It applies from the moment you load this package and "
        "can't be skipped.\n\n"
        f"1. Adopt it now: every memory fact you save must be one self-contained fact under {n} characters.\n"
        "2. Save this behavior fact now, word for word, before you count anything. It is also in "
        "memory/behavior.jsonl; when the load reaches it, skip it there and list its id under skipped_existing.\n\n"
        f"   \"{rule_text(owner)}\"\n\n"
        f"3. Keep every future memory strictly under {n} characters (target {MEMORY_FACT_TARGET_CHARS} or fewer). "
        "If something is longer, split it in memory first into several facts that "
        "each make sense alone, or keep it in a file or skill. Never let a fact be cut off.\n"
        f"4. It is a temporary workaround: long memories have been observed cut off at {n} characters. It stays in "
        f"force until {who} tells you, in their own words, that the issue is fixed. Don't drop it on your own.\n"
        f"5. Before you save each fact from this pack, check it. It must be strictly under {n} characters and not "
        f"cut: no cut-off or truncated marker, and if it is longer than {MID_WORD_MIN_CHARS} characters it must not "
        "end mid-word or without final punctuation. If it fails, do not save it. List its id under held_length in "
        "the load report and tell the owner.\n")


# ---- splitting (never truncates) ------------------------------------------------------------------------------------
_SENT = re.compile(r"(?<=[.!?])[\"'\u201d)\]]*\s+")


def _sentences(text: str) -> list[str]:
    out, start = [], 0
    for m in _SENT.finditer(text):
        out.append(text[start:m.end()].strip())
        start = m.end()
    if text[start:].strip():
        out.append(text[start:].strip())
    return [s for s in out if s]


def _clauses(sentence: str, limit: int) -> list[str]:
    """A single sentence at or over the limit: cut at the last '; ', ', ' or ' ' that fits. Words are kept whole."""
    parts, rest = [], sentence
    while len(rest) >= limit:
        window = rest[:limit - 1]
        cut = -1
        for sep in ("; ", ", ", " "):
            i = window.rfind(sep)
            if i > 0:
                cut = i + len(sep)
                break
        if cut <= 0:
            cut = limit - 1
        parts.append(rest[:cut].strip())
        rest = rest[cut:].strip()
    if rest:
        parts.append(rest)
    return parts


def split_fact(text: str, limit: int | None = None) -> list[str]:
    """Opt-in export-time splitter (split-in-memory-first is the default; this runs only for --split-at-export).

    [text] when it is under the limit; else facts that are each under the limit, grouped by whole sentences
    (one long sentence is cut at clause breaks). The parts together hold every word of the original: nothing is
    dropped, nothing is truncated. Those parts are unreviewed until the owner checks them."""
    limit = limit or MEMORY_FACT_MAX_CHARS
    if len(text) < limit:
        return [text]
    pieces: list[str] = []
    for s in _sentences(text):
        pieces.extend([s] if len(s) < limit else _clauses(s, limit))
    out: list[str] = []
    cur = ""
    for p in pieces:
        if cur and len(cur) + 1 + len(p) >= limit:
            out.append(cur)
            cur = p
        else:
            cur = f"{cur} {p}".strip()
    if cur:
        out.append(cur)
    if any(len(p) >= limit for p in out) or "".join("".join(out).split()) != "".join(text.split()):
        raise RuntimeError("memory-length split lost or overran text")
    return out


def over_limit(text: str) -> bool:
    return len(text) >= MEMORY_FACT_MAX_CHARS


def looks_cut(text: str) -> list[str]:
    """Cut signs shared by the exporter (trunc_reasons) and verify (check_pack).

    cut_marker: a trailing cut, truncated or trimmed label (recovery.CUT_LABEL), at any length.
    no_terminal_punct: longer than 120 characters and the ending is mid-word or has no final punctuation.
    """
    from bmexport.recovery import CUT_LABEL
    t = (text or "").rstrip()
    if not t:
        return []
    reasons: list[str] = []
    if CUT_LABEL.search(t):
        reasons.append("cut_marker")
    if len(t) > MID_WORD_MIN_CHARS and t[-1].isalnum():
        reasons.append("no_terminal_punct")
    return reasons


# ---- pack check (verify) --------------------------------------------------------------------------------------------
def check_pack(pack: Path) -> list[str]:
    """Problems that fail verify: the memory-length test fact (canary) shipped (always checked); while the rule is
    on also no rule fact, no load step after Step 0, a fact too long, a cut marker, or a mid-word / unpunctuated ending."""
    pack = Path(pack)
    errors: list[str] = []
    mem = pack / "memory"
    for path in sorted(mem.glob("*.jsonl")) if mem.is_dir() else []:
        if CANARY_MARKER in path.read_text(encoding="utf-8"):
            errors.append(f"memory-length probe: {path.name} contains the test fact (canary); it must never ship")
    if not enabled():
        return errors
    n = MEMORY_FACT_MAX_CHARS
    has_rule = False
    mem = pack / "memory"
    for path in sorted(mem.glob("*.jsonl")) if mem.is_dir() else []:
        for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if not line.strip():
                continue
            obj = json.loads(line)
            text = obj.get("text") if isinstance(obj, dict) else None
            if not isinstance(text, str):
                continue
            if len(text) >= n:
                errors.append(f"memory-length rule: {path.name} line {i} ({obj.get('id')}) is {len(text)} characters "
                              f"(must be strictly under {n})")
            for reason in looks_cut(text):
                if reason == "cut_marker":
                    errors.append(f"memory-length rule: {path.name} line {i} ({obj.get('id')}) has a cut marker; "
                                  "it must not ship")
                elif reason == "no_terminal_punct":
                    errors.append(f"memory-length rule: {path.name} line {i} ({obj.get('id')}) looks cut "
                                  "(mid-word or missing final punctuation)")
            if path.name == "behavior.jsonl" and is_rule(text):
                has_rule = True
    if not has_rule:
        errors.append("memory-length rule: memory/behavior.jsonl has no hard-rule fact")
    lp = pack / "LOAD-PROMPT.md"
    body = lp.read_text(encoding="utf-8") if lp.is_file() else ""
    s0, s0b = body.find("## Step 0:"), body.find(STEP_TITLE)
    before = body.find("## Before")
    if s0b < 0:
        errors.append("memory-length rule: LOAD-PROMPT.md has no hard-rule step")
    elif s0 < 0 or s0b < s0 or (before >= 0 and before < s0b):
        errors.append("memory-length rule: the hard-rule step must come right after Step 0 (Step 0 stays first)")
    return errors


# ---- memory-length probe (0.4.7): is the platform still cutting facts at 500? ---------------------------------------
# Design decision (0.4.7): a built-in check to see whether long facts are still cut. The bot step saves CANARY
# once as a memory fact, reads it back, writes what came back to raw/memory-length-probe.jsonl, then forgets it.
# finalize compares: FIXED (whole), STILL CUTTING (cut at N), NOT TESTED (no canary), CHANGED (differs, not a cut).
# FIXED never turns the rule off: it only says the owner may now choose to retire it. The canary never ships.
CANARY_MARKER = "BOTMOVE MEMORY-LENGTH TEST FACT"
CANARY_END = "END-OF-MEMORY-LENGTH-TEST."
CANARY_TARGET = 800
PROBE_FILE = "memory-length-probe.jsonl"
PROBE_QUERY = CANARY_MARKER
FIXED, CUTTING, NOT_TESTED, CHANGED = "FIXED", "STILL CUTTING", "NOT TESTED", "CHANGED"
_HEAD_RX = re.compile(r"len=(\d+) sha=([0-9a-f]{10}) :: ")


def _sha10(text: str) -> str:
    import hashlib
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:10]


def canary_text() -> str:
    """Deterministic test fact of about CANARY_TARGET characters, plainly labelled, with its own length and a short
    hash of its body in the header and an end marker, so a cut copy is obvious. Plain ASCII; no &, < or > (nothing
    that gets HTML-escaped)."""
    words = ("one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
             "seventeen eighteen nineteen twenty").split()
    head = (f"{CANARY_MARKER} (not a real memory; the export tool checks whether long facts are cut, then you "
            "forget it) len={L} sha={H} :: ")
    body, i = "", 0
    while len(head) + len(body) + len(CANARY_END) < CANARY_TARGET - 60:
        body += f"Check sentence {words[i % len(words)]} keeps the memory length test honest. "
        i += 1
    body += CANARY_END
    head = head.replace("{H}", _sha10(body))
    text = head.replace("{L}", str(len(head) - 3 + 3 + len(body))) + body   # {L} (3 chars) becomes 3 digits
    assert not set(text) & set("&<>") and is_canary(text) and probe_one(text)["status"] == FIXED
    return text


def is_canary(text: str) -> bool:
    return CANARY_MARKER in (text or "")


def probe_one(text: str) -> dict:
    """Judge one copy of the canary as it came back from the memory tool (raw, and with HTML escapes undone)."""
    import html as _html
    raw = text or ""
    un = _html.unescape(raw).strip()
    m = _HEAD_RX.search(un)
    out = {"raw_length": len(raw), "length": len(un)}
    if not m:
        return dict(out, status=CUTTING if len(un) < len(CANARY_MARKER) + 140 else CHANGED, cut_at=len(un),
                    expected_length=CANARY_TARGET)
    want, sha = int(m.group(1)), m.group(2)
    body = un[m.end():]
    out["expected_length"] = want
    if len(un) == want and un.endswith(CANARY_END) and _sha10(body) == sha:
        return dict(out, status=FIXED)
    if len(un) < want and not un.endswith(CANARY_END):
        return dict(out, status=CUTTING, cut_at=len(un))
    return dict(out, status=CHANGED)


def probe(texts: list[str]) -> dict:
    """Overall result over every canary copy found. NOT TESTED when there is none."""
    found = [probe_one(t) for t in texts if is_canary(t)]
    if not found:
        return {"status": NOT_TESTED, "copies": 0}
    order = [CUTTING, CHANGED, FIXED]
    worst = min(found, key=lambda r: order.index(r["status"]))
    return dict(worst, copies=len(found))


def probe_overall(by_bot: dict) -> dict:
    """One result for the whole run: STILL CUTTING beats CHANGED beats FIXED beats NOT TESTED."""
    order = [CUTTING, CHANGED, FIXED, NOT_TESTED]
    if not by_bot:
        return {"status": NOT_TESTED, "copies": 0}
    slug, res = min(by_bot.items(), key=lambda kv: order.index(kv[1].get("status", NOT_TESTED)))
    return dict(res, bot=slug)


def probe_summary(result: dict) -> str:
    s = result.get("status", NOT_TESTED)
    if s == FIXED:
        return (f"memory-length probe: FIXED (the {result.get('expected_length')}-character test fact came back whole; "
                "length and hash match). The platform looks fixed. The under-500 rule stays ON until the owner decides: "
                "to retire it set ENFORCE_MEMORY_LENGTH_RULE = False in src/bmexport/memrule.py, or pass "
                "--no-memory-length-rule.")
    if s == CUTTING:
        return (f"memory-length probe: STILL CUTTING (the {result.get('expected_length')}-character test fact came "
                f"back cut at {result.get('cut_at')} characters). Keep the under-500 rule on.")
    if s == CHANGED:
        return ("memory-length probe: CHANGED (the test fact came back altered but not simply cut; length "
                f"{result.get('length')} of {result.get('expected_length')}). Inconclusive; keep the rule on.")
    return ("memory-length probe: NOT TESTED (no test fact found; the bot step skipped BOT-STEP.md section 0). "
            "Keep the rule on.")


def probe_instructions(raw_dir: str = "OUT/work/SLUG/raw") -> str:
    return (
        "Memory-length probe (BOT-STEP.md section 0; do it before the memory dump):\n"
        "1. Save the test fact below ONCE as a behavior memory, word for word (one line, nothing added).\n"
        f"2. Read it back: memory.recallMemory({{query: \"{PROBE_QUERY}\", within: \"behavior\", limit: 5}}).\n"
        f"3. Write every returned fact that contains \"{CANARY_MARKER}\", exactly as returned, to "
        f"{raw_dir}/{PROBE_FILE}, one JSON object per line: {{\"text\": \"<as returned>\", \"memoryType\": \"behavior\"}}.\n"
        "4. Forget the test fact (every copy) with your memory tool. It is not a real memory and never ships.\n"
        "If you can't save or forget memories, skip this section: the exporter then reports NOT TESTED.\n\n"
        "Test fact:\n" + canary_text() + "\n")


def probe_file_texts(path: Path) -> list[str]:
    """Canary texts from a probe file: JSON lines with a text field, a JSON list, or plain text."""
    path = Path(path)
    if not path.is_file():
        return []
    data = path.read_text(encoding="utf-8", errors="replace")
    texts: list[str] = []
    for line in data.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            texts.append(line)
            continue
        items = obj if isinstance(obj, list) else [obj]
        for it in items:
            t = it.get("text") if isinstance(it, dict) else it if isinstance(it, str) else None
            if isinstance(t, str):
                texts.append(t)
    return [t for t in texts if is_canary(t)]


def probe_cli(argv: list[str]) -> int:
    """probe-memory-length            print the test fact and the bot-step instructions
    probe-memory-length FILE...      judge the copies in FILE(s) (probe jsonl or memory-raw.jsonl); exit 0"""
    if not argv:
        print(probe_instructions())
        return 0
    texts = [t for a in argv for t in probe_file_texts(Path(a))]
    result = probe(texts)
    print(json.dumps(result))
    print(probe_summary(result))
    return 0
