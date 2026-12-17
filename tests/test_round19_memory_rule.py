"""0.4.6 / 0.4.8: the TEMPORARY under-500-character memory rule (design decision) is baked into every export.
a) rule fact in every package, deduped; b) hard-rule load step right after Step 0, with a held_length gate;
c) facts of 500+ are held (split-in-memory-first) unless --split-at-export; d) verify fails a pack missing the
fact or the step, with a fact of 500+, a cut marker, or a mid-word ending. Synthetic only."""
from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from test_exporter import A1, ROOT, make_world, run  # noqa: F401
from test_round16_load import FACTS, build, lines, pack_all
from bmexport import exporter as ex
from bmexport import memrule

TOOL = [sys.executable, str(ROOT / "tools/botmove500.py")]
OWN = memrule._owner() or "your owner"     # the configured owner (or "your owner") in the public build
CLEAN500 = ("Alex Blackwood reviews the Contoso pilot plan with the pod every Monday morning. " * 7).strip()


def bm500():
    spec = importlib.util.spec_from_file_location("bm500_r19", ROOT / "tools/botmove500.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def sized(n: int) -> str:
    s = CLEAN500
    while len(s) < n:
        s += " Alex Blackwood reviews the Contoso pilot plan."
    s = s[:n - 1].rstrip() + "."
    while len(s) < n:
        s = s[:-1] + "s."
    return s


def rule_lines(objs):
    return [o for o in objs if memrule.is_rule(o.get("text", ""))]


# ---------------------------------------------------------------- the rule itself and the one config spot
def test_rule_fact_is_under_limit_and_says_temporary_until_owner():
    text = memrule.rule_text()
    assert len(text) < memrule.MEMORY_FACT_MAX_CHARS == 500
    assert "HARD RULE" in text and "under 500 characters" in text and "temporary" in text
    assert "target 450" in text
    assert f"until {OWN} says that issue is fixed" in text and "file or skill" in text
    assert memrule.is_rule(text)
    assert "until your owner says" in memrule.rule_text("")


def test_one_config_spot_and_env_turn_it_off(monkeypatch):
    assert memrule.ENFORCE_MEMORY_LENGTH_RULE is True and memrule.enabled()
    monkeypatch.setattr(memrule, "ENFORCE_MEMORY_LENGTH_RULE", False)
    assert not memrule.enabled()
    monkeypatch.setattr(memrule, "ENFORCE_MEMORY_LENGTH_RULE", True)
    monkeypatch.setenv("BMX_MEMORY_LENGTH_RULE", "off")
    assert not memrule.enabled()
    monkeypatch.delenv("BMX_MEMORY_LENGTH_RULE")
    assert memrule.strip_off_flag(["verify", "--no-memory-length-rule", "x"]) == ["verify", "x"]
    assert not memrule.enabled()
    memrule.enable()
    assert memrule.enabled()


# ---------------------------------------------------------------- b) load step right after Step 0
def test_load_step_comes_right_after_step0():
    prompt = ex.render_load_prompt("Test Bot", "# Load prompt\n\n## Before\n1. Check MD5SUMS.txt.\n")
    assert prompt.index("## Step 0:") < prompt.index(memrule.STEP_TITLE) < prompt.index("## Before")
    assert prompt.lstrip().startswith("# LOAD-PROMPT: become Test Bot")
    step = prompt[prompt.index(memrule.STEP_TITLE):prompt.index("## Before")]
    assert memrule.rule_text() in step and "skipped_existing" in step
    assert "temporary workaround" in step and f"until {OWN} tells you" in step and "Don't drop it" in step
    assert "held_length" in step and "do not save it" in step.lower()
    memrule.disable()
    try:
        assert memrule.STEP_TITLE not in ex.render_load_prompt("Test Bot", "## Before\n")
    finally:
        memrule.enable()


# ---------------------------------------------------------------- c) splitting never truncates
@pytest.mark.parametrize("n", [500, 501, 700, 1400])
def test_split_fact_under_limit_and_lossless(n):
    text = sized(n)
    assert len(text) == n
    parts = memrule.split_fact(text)
    assert len(parts) >= 2 and all(len(p) < 500 for p in parts)
    assert " ".join(parts).split() == text.split()
    assert all(p.endswith(".") for p in parts)            # whole sentences: each part stands alone
    assert memrule.split_fact(text[:499]) == [text[:499]]


def test_split_fact_one_long_sentence_keeps_every_word():
    text = ("word, " * 120).strip()
    parts = memrule.split_fact(text)
    assert all(len(p) < 500 for p in parts) and " ".join(parts).split() == text.split()


def test_pack_classify_holds_500_unless_split_at_export_and_balances_counts():
    from botmove import pipeline
    from botmove.models import Fact
    bm = bm500()
    bm.memrule.set_split_at_export(False)
    bm.install()
    try:
        sel = {"memory": {t: {"mode": "all"} for t in ("user_profile", "behavior", "workstream", "world")}}
        facts = [Fact(type="behavior", text=sized(500), source="src-own-memory", date="2026-12-15"),
                 Fact(type="workstream", text="A short workstream fact.", source="src-own-memory")]
        res = bm.classify_rule(facts, sel)
        assert not res.splits                                         # hold-by-default: do not split at pack time
        assert any(f.text == sized(500) for f in res.packed)
        assert "(part " not in " ".join(f.text for f in res.packed)
        assert len(rule_lines([{"text": f.text} for f in res.packed])) == 1
        assert bm.RULE_STATE["rule_fact"] == "added" and not bm.RULE_STATE["split"]
        pipeline.assert_equations(pipeline.tally(res))
        bm.memrule.set_split_at_export(True)
        res = bm.classify_rule(facts, sel)
        assert res.splits and all(len(f.text) < 500 for f in res.packed)
        parts = [f for f in res.packed if f.orig_id or any(str(fl).startswith("split_from:") for fl in f.flags)]
        assert len(parts) >= 2 and all(memrule.UNREVIEWED_TAG in f.tags for f in parts)
        pipeline.assert_equations(pipeline.tally(res))
        # a rule fact the selection skipped, or one dropped as a shared-pack duplicate, is put back (once)
        rule = Fact(type="behavior", text=memrule.rule_text(), source="src-own-memory")
        skip = dict(sel, memory=dict(sel["memory"], behavior={"mode": "skip"}))
        res = bm.classify_rule([rule], skip)
        assert [f.text for f in res.packed] == [rule.text] and bm.RULE_STATE["rule_fact"] == "restored"
        pipeline.assert_equations(pipeline.tally(res))
        res = bm.classify_rule([rule], sel, shared_ids={rule.id})
        assert [f.text for f in res.packed] == [rule.text]
        pipeline.assert_equations(pipeline.tally(res))
        res = bm.classify_rule([rule], sel)                                  # already there: deduped
        assert len(res.packed) == 1 and bm.RULE_STATE["rule_fact"] == "present"
    finally:
        bm.memrule.set_split_at_export(False)
        bm.uninstall()


# ---------------------------------------------------------------- a) + d) end to end, and verify failures
def test_exports_and_packs_carry_rule_and_verify_enforces_it(tmp_path):
    env, out, _ = build(tmp_path)
    bot_mem = lines(out / "exports/test-bot/memory.jsonl")
    assert len(rule_lines(bot_mem)) == 1 and rule_lines(bot_mem)[0]["type"] == "behavior"
    assert all(len(o["text"]) < 500 for o in bot_mem)
    if (out / "exports/shared/memory.jsonl").is_file():
        assert len(rule_lines(lines(out / "exports/shared/memory.jsonl"))) == 1
    man = json.loads((out / "exports/.reports/EXPORT-MANIFEST.json").read_text())
    assert man["memory_length_rule"]["enforced"] is True and man["memory_length_rule"]["max_chars"] == 500
    assert man["memory_length_rule"]["temporary"] is True
    assert man["sources"]["test-bot"]["memory_length_rule"]["rule_fact"] == "added"
    assert man["options"]["memory_length_rule"] is True
    packs = pack_all(env, out, tmp_path)                       # pack_all also runs verify, which must pass
    for pk in packs.values():
        beh = lines(pk / "memory/behavior.jsonl")
        assert len(rule_lines(beh)) == 1
        prompt = (pk / "LOAD-PROMPT.md").read_text()
        assert prompt.index("## Step 0:") < prompt.index(memrule.STEP_TITLE)
        assert json.loads((pk / "manifest.json").read_text())["memory_length_rule"]["enforced"] is True
        assert memrule.check_pack(pk) == []
    bot = packs["test-bot"]

    def tampered(name, fn):
        d = tmp_path / f"bad-{name}"
        shutil.copytree(bot, d)
        fn(d)
        return d

    def drop_rule(d):
        p = d / "memory/behavior.jsonl"
        p.write_text("".join(x + "\n" for x in p.read_text().splitlines() if not memrule.is_rule(x)))

    def drop_step(d):
        p = d / "LOAD-PROMPT.md"
        p.write_text(p.read_text().replace(memrule.STEP_TITLE, "## Some other step"))

    def long_fact(d):
        with (d / "memory/workstream.jsonl").open("a") as fh:
            fh.write(json.dumps({"id": "f-long", "type": "workstream", "text": sized(500)}) + "\n")

    expect = {"rule": (drop_rule, "no hard-rule fact"), "step": (drop_step, "no hard-rule step"),
              "long": (long_fact, "is 500 characters")}
    for name, (fn, msg) in expect.items():
        d = tampered(name, fn)
        assert any(msg in e for e in memrule.check_pack(d)), name
        res = subprocess.run(TOOL + ["verify", str(d)], capture_output=True, text=True, cwd=tmp_path, env=env)
        assert res.returncode != 0 and msg in res.stdout + res.stderr, name
        off = subprocess.run(TOOL + ["verify", str(d), "--no-memory-length-rule"], capture_output=True, text=True,
                             cwd=tmp_path, env=env)
        assert "memory-length rule" not in off.stdout + off.stderr, name


def test_existing_rule_fact_is_deduped(tmp_path):
    facts = FACTS + [{"text": memrule.rule_text(), "date": "2026-12-16", "memoryType": "behavior"}]
    env = make_world(tmp_path)
    out = tmp_path / "out"
    assert run(env, A1, str(out), "--all").returncode == 2
    from test_exporter import bot_step
    bot_step(out, facts=facts)
    r = run(env, A1, str(out), "--finalize")
    assert r.returncode == 0, r.stdout + r.stderr
    assert len(rule_lines(lines(out / "exports/test-bot/memory.jsonl"))) == 1
    man = json.loads((out / "exports/.reports/EXPORT-MANIFEST.json").read_text())
    assert man["sources"]["test-bot"]["memory_length_rule"]["rule_fact"] == "present"


def test_pass1_flag_turns_the_rule_off(tmp_path):
    env = make_world(tmp_path)
    out = tmp_path / "out"
    assert run(env, A1, str(out), "--all", "--no-memory-length-rule").returncode == 2
    from test_exporter import bot_step
    bot_step(out, facts=FACTS)
    assert run(env, A1, str(out), "--finalize", "--no-memory-length-rule").returncode == 64   # fixed at pass 1
    r = run(env, A1, str(out), "--finalize")
    assert r.returncode == 0, r.stdout + r.stderr
    assert rule_lines(lines(out / "exports/test-bot/memory.jsonl")) == []
    man = json.loads((out / "exports/.reports/EXPORT-MANIFEST.json").read_text())
    assert man["memory_length_rule"]["enforced"] is False
