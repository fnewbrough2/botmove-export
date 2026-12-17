"""0.4.8: hold cut markers, mid-word endings and 500+ facts. Synthetic fixtures only.

Cut markers are held at any length and never ship. A mid-word or unpunctuated ending longer than 120 characters
is held until the owner releases it. Facts of 500 or more are held (split-in-memory-first) unless --split-at-export.
verify fails a pack that still contains a cut marker. The load prompt names the held_length gate.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys

from test_exporter import A1, ROOT, bot_step, make_world, mem, run
from test_round16_load import build, pack_all
from bmexport import exporter as ex
from bmexport import memrule

TOOL = [sys.executable, str(ROOT / "tools/botmove500.py")]


def world(tmp_path):
    base = make_world(tmp_path)
    (tmp_path / "empty-sources").mkdir()
    return dict(base, BMX_RECOVERY_SOURCES=str(tmp_path / "empty-sources"))


def fit(n: int, ending: str) -> str:
    """Exactly n characters. A word-like ending is spaced so the last token is that word."""
    if ending[:1].isalnum():
        ending = " " + ending
    prefix = "The Contoso deck review covers federation sources and governance "
    body = (prefix * (n // len(prefix) + 2))[: n - len(ending)]
    text = body + ending
    assert len(text) == n
    return text


CUT_SHORT = "The Contoso deck review covers federation sources [text cut off in source]"
CUT_TINY = "Deck note [truncated]"
MID120 = fit(120, "plan")
MID121 = fit(121, "federati")
MID300 = fit(300, "federati")
RELEASE_SRC = fit(180, "plan")
RELEASE_OK = RELEASE_SRC + "."
LONG500 = fit(500, ".")
LONG520 = fit(520, ".")


def test_looks_cut_matches_marker_at_any_length_and_midword_above_120():
    assert "cut_marker" in memrule.looks_cut(CUT_TINY)
    assert "cut_marker" in memrule.looks_cut(CUT_SHORT)
    assert len(CUT_SHORT) < 450 and len(CUT_TINY) < 120
    assert memrule.looks_cut(MID120) == []
    assert memrule.looks_cut(MID121) == ["no_terminal_punct"]
    assert memrule.looks_cut(MID300) == ["no_terminal_punct"]
    assert "cut_marker" in ex.trunc_reasons(CUT_TINY)[0]
    assert ex.trunc_reasons(MID120) == ([], [])
    assert ex.trunc_reasons(MID121)[0] == [] and ex.trunc_reasons(MID121)[1] == ["no_terminal_punct"]
    assert ex.trunc_reasons(LONG500) == ([], [])          # clean 500 is too long, not a cut


def test_cut_marker_midword_and_long_facts_are_held(tmp_path):
    env = world(tmp_path)
    out = tmp_path / "out"
    assert run(env, A1, str(out)).returncode == 2
    bot_step(out, facts=[
        {"text": "The Contoso pod meets on Monday.", "date": "2026-12-16", "memoryType": "behavior"},
        {"text": CUT_SHORT, "date": "2026-12-16", "memoryType": "behavior"},
        {"text": CUT_TINY, "date": "2026-12-16", "memoryType": "behavior"},
        {"text": MID120, "date": "2026-12-16", "memoryType": "behavior"},
        {"text": MID121, "date": "2026-12-16", "memoryType": "behavior"},
        {"text": MID300, "date": "2026-12-16", "memoryType": "behavior"},
        {"text": RELEASE_SRC, "date": "2026-12-16", "memoryType": "behavior"},
        {"text": LONG500, "date": "2026-12-16", "memoryType": "behavior"},
        {"text": LONG520, "date": "2026-12-16", "memoryType": "behavior"},
    ])
    (out / "work/recovery").mkdir(parents=True, exist_ok=True)
    (out / "work/recovery/REWRITES.jsonl").write_text(json.dumps(
        {"source_id": ex.fact_id(RELEASE_SRC), "facts": [RELEASE_OK], "approved": True}) + "\n")
    r = run(env, A1, str(out), "--finalize")
    assert r.returncode == 0, r.stdout + r.stderr
    texts = [m["text"] for m in mem(out, "test-bot") + mem(out, "shared")]
    assert "The Contoso pod meets on Monday." in texts
    assert MID120 in texts                                          # 120 is not over the mid-word line
    for held in (CUT_SHORT, CUT_TINY, MID121, MID300, RELEASE_SRC, LONG500, LONG520):
        assert held not in texts
    assert RELEASE_OK in texts
    released = next(m for m in mem(out, "test-bot") if m["text"] == RELEASE_OK)
    assert "released:maybe-truncated" in released["tags"]
    excluded = (out / "exports/.reports/test-bot/EXCLUDED.tsv").read_text()
    assert "held:cut-no-source" in excluded
    assert "held:maybe-truncated" in excluded
    assert "held:split-in-memory-first" in excluded
    truncated = (out / "exports/.reports/test-bot/TRUNCATED.tsv").read_text()
    assert "cut_marker" in truncated
    assert ex.fact_id(CUT_SHORT) in truncated and ex.fact_id(CUT_TINY) in truncated
    split_list = (out / "exports/.reports/test-bot/SPLIT-IN-MEMORY.tsv").read_text()
    assert ex.fact_id(LONG500) in split_list and ex.fact_id(LONG520) in split_list
    assert "Split in memory first" in r.stdout
    assert "facts_500_plus=0" in r.stdout and "facts_cut_marker=0" in r.stdout
    assert all(len(t) < 500 for t in texts)
    assert not any(memrule.looks_cut(t) for t in texts)


def test_split_at_export_is_opt_in_and_tags_parts_unreviewed(tmp_path):
    bit = "The Contoso deck review covers federation sources and governance. "
    split_long = (bit * 9).strip()
    assert len(split_long) >= 520 and split_long.endswith(".")
    assert all(len(p) < 500 and p.endswith(".") for p in memrule.split_fact(split_long))
    env = world(tmp_path)
    out = tmp_path / "out"
    assert run(env, A1, str(out), "--split-at-export").returncode == 2
    bot_step(out, facts=[{"text": split_long, "date": "2026-12-16", "memoryType": "behavior"}])
    r = run(env, A1, str(out), "--finalize")
    assert r.returncode == 0, r.stdout + r.stderr
    lines = mem(out, "test-bot")
    assert split_long not in [m["text"] for m in lines]
    parts = [m for m in lines if memrule.UNREVIEWED_TAG in m["tags"]]
    assert len(parts) >= 2
    assert all(memrule.SPLIT_TAG in m["tags"] and len(m["text"]) < 500 for m in parts)
    assert " ".join(m["text"] for m in parts).split() == split_long.split()
    assert ex.fact_id(split_long) in (out / "exports/.reports/test-bot/LENGTH-SPLITS.tsv").read_text()
    assert "held:split-in-memory-first" not in (out / "exports/.reports/test-bot/EXCLUDED.tsv").read_text()
    assert "facts_500_plus=0" in r.stdout


def test_load_prompt_names_the_held_length_gate():
    step = memrule.load_step()
    assert "held_length" in step
    assert "strictly under 500" in step
    assert "do not save it" in step.lower()
    prompt = ex.render_load_prompt("Test Bot", "## Before\n")
    assert prompt.index("## Step 0:") < prompt.index("held_length") < prompt.index("## Before")


def test_verify_fails_on_cut_marker(tmp_path):
    env, out, _ = build(tmp_path)
    packs = pack_all(env, out, tmp_path)
    bot = packs["test-bot"]
    d = tmp_path / "cut-pack"
    shutil.copytree(bot, d)
    with (d / "memory/behavior.jsonl").open("a") as fh:
        fh.write(json.dumps({"id": "f-cut", "type": "behavior", "text": CUT_SHORT}) + "\n")
    errs = memrule.check_pack(d)
    assert any("cut marker" in e for e in errs)
    res = subprocess.run(TOOL + ["verify", str(d)], capture_output=True, text=True, cwd=tmp_path, env=env)
    assert res.returncode != 0 and "cut marker" in (res.stdout + res.stderr)
    # a clean pack from the same run has no cut-marker failure
    assert not any("cut marker" in e for e in memrule.check_pack(bot))
