"""0.4.7: the memory-length probe (is the platform still cutting memory facts at 500?). Synthetic only.
FIXED / STILL CUTTING / NOT TESTED (and CHANGED), the result in EXPORT-MANIFEST.json and the summary, FIXED never
turns the rule off, and the test fact (canary) never ships, splits or trips the 500+ checks."""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys

import pytest

from test_exporter import A1, ROOT, bot_step, make_world, run  # noqa: F401
from test_round16_load import FACTS, lines, pack_all
from bmexport import memrule

CANARY = memrule.canary_text()


def everything_shipped(out):
    return "\n".join(p.read_text(errors="replace") for p in (out / "exports").rglob("*") if p.is_file())


def export(tmp_path, dump_extra=(), probe_lines=None, flags=()):
    env = make_world(tmp_path)
    out = tmp_path / "out"
    r1 = run(env, A1, str(out), "--all", *flags)
    assert r1.returncode == 2, r1.stdout + r1.stderr
    probe_md = out / "work/MEMORY-LENGTH-PROBE.md"
    assert probe_md.is_file() and CANARY in probe_md.read_text()
    assert "MEMORY-LENGTH-PROBE.md" in (out / "work/PENDING.txt").read_text()
    facts = FACTS + [{"text": t, "date": "2026-12-16", "memoryType": "behavior"} for t in dump_extra]
    bot_step(out, facts=facts)
    if probe_lines is not None:
        (out / "work/test-bot/raw" / memrule.PROBE_FILE).write_text(
            "".join(json.dumps({"text": t, "memoryType": "behavior"}) + "\n" for t in probe_lines))
    r2 = run(env, A1, str(out), "--finalize")
    assert r2.returncode == 0, r2.stdout + r2.stderr
    man = json.loads((out / "exports/.reports/EXPORT-MANIFEST.json").read_text())
    return env, out, r2, man


# ---------------------------------------------------------------- the canary and the judge
def test_canary_is_deterministic_labelled_long_and_escape_safe():
    assert CANARY == memrule.canary_text()
    assert 700 <= len(CANARY) <= 900 and CANARY.startswith(memrule.CANARY_MARKER)
    assert "not a real memory" in CANARY and CANARY.endswith(memrule.CANARY_END)
    assert f"len={len(CANARY)} " in CANARY and " sha=" in CANARY
    assert not set(CANARY) & set("&<>") and CANARY.isascii() and "\n" not in CANARY
    assert not memrule.is_rule(CANARY)


def test_probe_outcomes():
    assert memrule.probe([CANARY])["status"] == memrule.FIXED
    cut = memrule.probe([CANARY[:500]])
    assert cut["status"] == memrule.CUTTING and cut["cut_at"] == 500 and cut["expected_length"] == len(CANARY)
    assert memrule.probe([CANARY[:300]])["cut_at"] == 300
    assert memrule.probe(["an ordinary fact"]) == {"status": memrule.NOT_TESTED, "copies": 0}
    assert memrule.probe([])["status"] == memrule.NOT_TESTED
    assert memrule.probe([CANARY.replace("honest", "true", 1)])["status"] == memrule.CHANGED
    assert memrule.probe([CANARY, CANARY[:500]])["status"] == memrule.CUTTING        # worst copy wins
    assert memrule.probe([CANARY.replace(":: ", ":: ", 1).replace("(", "&#40;", 1)])["status"] == memrule.FIXED
    fixed = memrule.probe_summary(memrule.probe([CANARY]))
    assert "FIXED" in fixed and "stays ON" in fixed and "ENFORCE_MEMORY_LENGTH_RULE" in fixed
    assert "--no-memory-length-rule" in fixed
    assert "cut at 500" in memrule.probe_summary(cut)
    assert "NOT TESTED" in memrule.probe_summary(memrule.probe([]))


def test_probe_cli_prints_instructions_and_judges_a_file(tmp_path):
    r = subprocess.run(["bash", str(ROOT / "export-bot.sh"), "--probe-memory-length"], capture_output=True, text=True)
    assert r.returncode == 0 and CANARY in r.stdout and "Forget the test fact" in r.stdout
    f = tmp_path / "probe.jsonl"
    f.write_text(json.dumps({"text": CANARY[:500]}) + "\n")
    r = subprocess.run([sys.executable, str(ROOT / "tools/botmove500.py"), "probe-memory-length", str(f)],
                       capture_output=True, text=True)
    assert r.returncode == 0 and "STILL CUTTING" in r.stdout and "cut at 500" in r.stdout


# ---------------------------------------------------------------- end to end: three outcomes, never ships
@pytest.mark.parametrize("case", ["fixed", "cutting", "cutting-in-dump", "not-tested"])
def test_finalize_reports_probe_and_canary_never_ships(tmp_path, case):
    kw = {"fixed": {"probe_lines": [CANARY]},
          "cutting": {"probe_lines": [CANARY[:500]], "dump_extra": [CANARY[:500]]},
          "cutting-in-dump": {"dump_extra": [CANARY[:500]]},
          "not-tested": {}}[case]
    env, out, r2, man = export(tmp_path, **kw)
    probe = man["memory_length_probe"]
    want = {"fixed": "FIXED", "cutting": "STILL CUTTING", "cutting-in-dump": "STILL CUTTING",
            "not-tested": "NOT TESTED"}[case]
    assert probe["status"] == want and probe["by_bot"]["test-bot"]["status"] == want
    assert f"memory-length probe: {want}" in r2.stdout and probe["note"].startswith(f"memory-length probe: {want}")
    if want == "STILL CUTTING":
        assert probe["cut_at"] == 500
    if case == "cutting-in-dump":
        assert probe["by_bot"]["test-bot"]["source"] == "memory-raw.jsonl" and "forget it" in r2.stdout
    # FIXED (or anything else) never turns the rule off
    assert man["memory_length_rule"]["enforced"] is True and probe["rule_still_on"] is True
    assert len([o for o in lines(out / "exports/test-bot/memory.jsonl") if memrule.is_rule(o["text"])]) == 1
    # the canary never ships: not in any exported file, not split, not held as a long fact
    assert memrule.CANARY_MARKER not in everything_shipped(out)
    assert not list((out / "exports/.reports").glob("*/LENGTH-SPLITS.tsv"))
    if case == "cutting":
        packs = pack_all(env, out, tmp_path)               # pack + verify pass, and no pack carries it
        for pk in packs.values():
            assert memrule.CANARY_MARKER not in "".join(p.read_text() for p in (pk / "memory").glob("*.jsonl"))


def test_pack_stage_drops_a_canary_and_verify_rejects_one(tmp_path):
    from botmove.models import Fact
    spec = importlib.util.spec_from_file_location("bm500_r20", ROOT / "tools/botmove500.py")
    bm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bm)
    bm.install()
    try:
        sel = {"memory": {t: {"mode": "all"} for t in ("user_profile", "behavior", "workstream", "world")}}
        res = bm.classify_rule([Fact(type="behavior", text=CANARY, source="src-own-memory"),
                                Fact(type="behavior", text="A short fact.", source="src-own-memory")], sel)
        assert not any(memrule.is_canary(f.text) for f in res.packed + res.originals) and not res.splits
    finally:
        bm.uninstall()
    pk = tmp_path / "pk"
    (pk / "memory").mkdir(parents=True)
    (pk / "memory/behavior.jsonl").write_text(json.dumps({"id": "f-x", "text": CANARY}) + "\n")
    assert any("test fact (canary)" in e for e in memrule.check_pack(pk))
    memrule.disable()
    try:
        assert any("test fact (canary)" in e for e in memrule.check_pack(pk))   # checked even with the rule off
    finally:
        memrule.enable()
