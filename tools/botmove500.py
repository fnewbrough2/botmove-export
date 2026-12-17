"""Run Botmove with its split threshold raised from 450 to 500 (design decision: match the memory-length rule).

vendor/ stays untouched: this wrapper replaces botmove.pipeline.split_text and botmove.pipeline.looks_truncated
in memory only. Facts strictly under 500 characters pack as exactly one fact with no part label (451-499 warn
toward the 450 target; they are not split). A fact of 500 or more is not split here by default
(split-in-memory-first: the exporter holds it). --split-at-export (legacy dumps) is the only opt-in: those parts
are tagged unreviewed. With the memory-length rule off, a fact over 500 still goes through Botmove's own splitter.
Vendor looks_truncated treats every fact of 490-500 characters as cut; here a fact in that band is cut only when
it does not end cleanly (review, 13 Dec 2026). Every other case keeps vendor's rule, so genuinely cut text is still
held. (The exporter never ships source facts it knows are cut; it holds them in HELD-CUT.tsv.)
0.4.6 TEMPORARY memory-length rule (src/bmexport/memrule.py; remove once long
memories are no longer cut): while it is on, facts must be strictly under 500 characters (target 450 or fewer).
A fact of 500 or more is held so it can be split in memory first, not split at pack time, unless --split-at-export
is set. Every pack gets the hard-rule behavior fact (forced past selection and shared-pack dedupe) and the
LOAD-PROMPT hard-rule step after Step 0 (including the load-time held_length gate). verify (also the check that
runs after pack) fails a pack that lacks either, has a fact of 500 or more, has a cut marker, or has a mid-word
or unpunctuated ending (memrule.looks_cut). Turn the rule off for one run with --no-memory-length-rule
(anywhere in argv) or BMX_MEMORY_LENGTH_RULE=off.
Usage: python3 tools/botmove500.py <any botmove command and flags>, e.g. pack --exports ... --selection ...
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "vendor/botmove-test-bundle/src"))
sys.path.insert(1, str(ROOT / "src"))
sys.dont_write_bytecode = True

import re  # noqa: E402
import shutil  # noqa: E402

import botmove.pipeline as pipeline  # noqa: E402
from botmove import split  # noqa: E402
from botmove.ids import fact_id  # noqa: E402
from botmove.models import Fact  # noqa: E402
from bmexport import memrule  # noqa: E402  (TEMPORARY memory-length rule; one config spot)

LIMIT = split.HARD_CAP  # 500
_vendor_split = split.split_text
_vendor_looks_truncated = split.looks_truncated
CLEAN_END = re.compile(r'[.!?]["\'\u201d)\]]*$')


def looks_truncated_500(text: str) -> bool:
    if 490 <= len(text) <= LIMIT:
        return not CLEAN_END.search(text.rstrip())
    return _vendor_looks_truncated(text)


def split_text_500(text: str, limit: int = LIMIT) -> list[str]:
    """Strictly under 500: one fact, no part label. 500+ is left whole (split-in-memory-first) unless
    --split-at-export is on, in which case memrule.split_fact runs and the caller tags parts unreviewed.
    With the memory-length rule off, a fact over 500 uses vendor's splitter."""
    if memrule.enabled():
        if len(text) >= memrule.MEMORY_FACT_MAX_CHARS and memrule.split_at_export():
            return memrule.split_fact(text)
        return [text]
    if len(text) <= LIMIT:
        return [text]
    return _vendor_split(text, LIMIT)


import botmove.pack as _pack  # noqa: E402

_vendor_render_load_prompt = _pack.render_load_prompt
LOADER_RX = re.compile(r"with \*\*([A-Za-z0-9][\w.-]*)\*\*")


def render_load_prompt_step0(manifest: dict) -> str:
    """Round 8 (design decision): every LOAD-PROMPT opens with the fresh-bot Step 0 check. Vendor's pack.py writes
    packs/*/LOAD-PROMPT.md from botmove.prompts.render_load_prompt; this wraps it (vendor/ untouched) with the
    exporter's render_load_prompt. A shared pack names the bot that loads it (its designated loader)."""
    sys.path.insert(0, str(ROOT / "src"))
    from bmexport.exporter import render_load_prompt as with_step0
    body = _vendor_render_load_prompt(manifest)
    bot = manifest.get("bot") or {}
    name = bot.get("name") or bot.get("slug") or "this bot"
    if bot.get("kind") == "shared_memory":
        m = LOADER_RX.search(body)
        slug = m.group(1) if m else ""
        try:
            from bmexport.exporter import bot_roster
            name = (bot_roster().get(slug) or {}).get("full") or slug or "the bot that loads this shared pack"
        except Exception:  # noqa: BLE001
            name = slug or "the bot that loads this shared pack"
        from bmexport.exporter import SHARED_SAME_ACCOUNT
        text = with_step0(name, SHARED_SAME_ACCOUNT + "\n" + body.lstrip())   # 0.4.3: same account, skip it
        first, rest = text.split("\n", 1)
        # round 9: say plainly that this is the shared owner facts pack, loaded by the bot being created
        return f"# LOAD-PROMPT: shared owner facts, for the bot being created as {name} (start here)\n" + rest
    from bmexport.exporter import identity_load_steps
    extra = identity_load_steps(manifest)   # 0.4.3: memory names, profile, then picture and voice (only if customized)
    return with_step0(name, body.rstrip() + "\n\n" + extra if extra else body)


_vendor_fact_record = _pack._fact_record
META_TAG = re.compile(r"^meta\.(kind|name):(.+)$")


def fact_record_meta(fact) -> dict:
    """0.4.3: vendor's pack line plus "meta" for workstream and world facts, read from the exporter's meta.* tags
    (null when unknown, so the loader derives a title and logs it)."""
    rec = _vendor_fact_record(fact)
    if fact.type in ("workstream", "world"):
        meta = {}
        for tag in fact.tags:
            m = META_TAG.match(tag)
            if m:
                meta[m.group(1)] = m.group(2)
        rec["meta"] = meta if meta.get("name") else None
    return rec


import botmove.verify as _verify  # noqa: E402
from botmove.scrub import blind as _blind, scan_reasons as _scan_reasons  # noqa: E402

_vendor_scan_tree = _pack.scan_tree
HEX_DIGEST = re.compile(r"\b(?:[0-9a-f]{32}|[0-9a-f]{40}|[0-9a-f]{64})\b")
CHECKSUM_FILES = ("MD5SUMS.txt", "manifest.json")


def scan_tree_digests(root, released_texts=None):
    """0.4.3: vendor's final scan, except that a card_number hit in MD5SUMS.txt or manifest.json is rechecked with
    the hex checksums blanked out (digits inside md5/sha digests could match the card pattern at random). Any other
    hit, or a hit that survives the recheck, still fails the pack."""
    problems = _vendor_scan_tree(root, released_texts)
    keep = []
    for prob in problems:
        name, _, reason = prob.partition(" matches ")
        if name in CHECKSUM_FILES and reason == "card_number":
            text = HEX_DIGEST.sub("", (Path(root) / name).read_text(encoding="utf-8", errors="replace"))
            reasons = _scan_reasons(_blind(text, released_texts or []))
            if not reasons:
                continue
            prob = f"{name} matches {reasons[0]}"
        keep.append(prob)
    return keep


_vendor_write_identity = _pack._write_identity
VOICE_EXTRA = re.compile(r"^(?:voice-map-row\.md|speak-entry\.json|in-app-voice\.json|[A-Za-z0-9][\w.-]*-intro\.mp3)$")


def write_identity_voice(export, selection, out_dir, redacted_files, log):
    """0.4.4: vendor's identity files, plus the exporter's voice/ extras (speak.sh entry, voice-map row, intro sample,
    in-app voice), copied before the pack is hashed and scanned so they land in MD5SUMS, manifest.json and the final
    scan. Text files go through vendor's redaction; names go through vendor's deny-list. vendor/ is not edited."""
    _vendor_write_identity(export, selection, out_dir, redacted_files, log)
    src = Path(export.root) / "voice"
    if selection.get("voice") != "keep" or not src.is_dir():
        return
    from botmove.scrub import is_text_path
    for path in sorted(src.iterdir()):
        if path.is_symlink() or not path.is_file() or not VOICE_EXTRA.match(path.name):
            continue
        rel = f"voice/{path.name}"
        if _pack.deny_reason(path, export.root):
            continue
        target = out_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if is_text_path(path):
            redacted, reasons = _pack.redact_text(path.read_text(encoding="utf-8"))
            target.write_text(redacted, encoding="utf-8")
            if reasons:
                redacted_files.append({"path": rel, "reason": reasons[0]})
        else:
            shutil.copyfile(path, target)
        log.append(f"voice extra {rel}")


_vendor_classify = _pack.classify
_vendor_manifest = _pack._manifest
_vendor_verify_pack = _verify.verify_pack
RULE_STATE: dict = {}


def classify_rule(facts, selection, shared_ids=None, release_ids=None):
    """0.4.6 TEMPORARY memory-length rule: vendor's classify, then make sure the pack carries the hard-rule behavior
    fact. Deduped when a rule fact is already packed; a copy dropped by the selection or the shared-pack dedupe is
    put back (the rule is per bot, so it can't live only in the shared pack); otherwise it is added. Counts stay
    balanced (it is one more collected, kept and packed fact)."""
    facts = [f for f in facts if not memrule.is_canary(f.text)]   # 0.4.7: the probe's test fact never ships
    result = _vendor_classify(facts, selection, shared_ids, release_ids)
    if memrule.enabled() and memrule.split_at_export():
        for fact in result.packed:
            if fact.orig_id or any(str(fl).startswith("split_from:") for fl in fact.flags):
                if memrule.UNREVIEWED_TAG not in fact.tags:
                    fact.tags.append(memrule.UNREVIEWED_TAG)
                if memrule.SPLIT_TAG not in fact.tags:
                    fact.tags.append(memrule.SPLIT_TAG)
    RULE_STATE.clear()
    if not memrule.enabled():
        return result
    RULE_STATE.update({"enforced": True, "max_chars": memrule.MEMORY_FACT_MAX_CHARS, "temporary": True,
                       "split": [{"id": k, "parts": len(v)} for k, v in sorted(result.splits.items())]})
    if any(f.type == "behavior" and memrule.is_rule(f.text) for f in result.packed):
        RULE_STATE["rule_fact"] = "present"
        return result
    text = memrule.rule_text()
    rid = fact_id(text)
    for f in result.originals:
        if f.id == rid and f.status in ("skip", "withheld") or (f.id == rid and f.status == "dup" and f.reason == "shared"):
            f.status, f.reason, f.kept_id = "keep", None, None
            f.flags.append("forced:memory-length-rule")
            result.packed.append(f)
            RULE_STATE.update(rule_fact="restored", rule_fact_id=rid)
            return result
    fact = Fact(type="behavior", text=text, source="src-exporter", date=memrule.RULE_DATE,
                tags=[memrule.RULE_TAG, "privacy:work"], flags=["added:memory-length-rule"])
    result.originals.append(fact)
    result.packed.append(fact)
    RULE_STATE.update(rule_fact="added", rule_fact_id=rid)
    return result


def manifest_rule(*args, **kwargs) -> dict:
    """0.4.6: vendor's manifest plus "memory_length_rule" (rule fact status and every split fact)."""
    manifest = _vendor_manifest(*args, **kwargs)
    if RULE_STATE:
        manifest["memory_length_rule"] = dict(RULE_STATE)
    return manifest


def verify_pack_rule(pack, load_report=None, after_export=None) -> dict:
    """0.4.6: vendor's verify, which also fails a pack with no hard-rule fact, no hard-rule load step after Step 0,
    any fact of 500+ characters, a cut marker, or a mid-word / unpunctuated ending (memrule.looks_cut, while the
    TEMPORARY memory-length rule is on)."""
    report = _vendor_verify_pack(pack, load_report, after_export)
    extra = memrule.check_pack(Path(pack))
    if extra:
        report["errors"] = list(report["errors"]) + extra
        report["ok"] = False
    return report


def install() -> None:
    pipeline.split_text = split_text_500
    pipeline.looks_truncated = looks_truncated_500
    _pack.render_load_prompt = render_load_prompt_step0
    _pack._fact_record = fact_record_meta
    _pack.scan_tree = scan_tree_digests
    _verify.scan_tree = scan_tree_digests
    _pack._write_identity = write_identity_voice
    _pack.classify = classify_rule
    _pack._manifest = manifest_rule
    _verify.verify_pack = verify_pack_rule
    import botmove.cli as _cli
    _cli.verify_pack = verify_pack_rule


def uninstall() -> None:
    pipeline.split_text = _vendor_split
    pipeline.looks_truncated = _vendor_looks_truncated
    _pack.render_load_prompt = _vendor_render_load_prompt
    _pack._fact_record = _vendor_fact_record
    _pack.scan_tree = _vendor_scan_tree
    _verify.scan_tree = _vendor_scan_tree
    _pack._write_identity = _vendor_write_identity
    _pack.classify = _vendor_classify
    _pack._manifest = _vendor_manifest
    _verify.verify_pack = _vendor_verify_pack
    import botmove.cli as _cli
    _cli.verify_pack = _vendor_verify_pack


def main(argv: list[str] | None = None) -> int:
    argv = memrule.strip_split_flag(memrule.strip_off_flag(list(sys.argv[1:] if argv is None else argv)))
    if argv[:1] == ["probe-memory-length"]:   # 0.4.7: is the platform still cutting memory facts at 500?
        return memrule.probe_cli(argv[1:])
    install()
    from botmove.cli import main as botmove_main
    return botmove_main(argv)


if __name__ == "__main__":
    sys.exit(main())
