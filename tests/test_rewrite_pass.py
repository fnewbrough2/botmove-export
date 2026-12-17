"""The 13 Dec 2026 one-pass rewrite of cut facts: rewrites strictly under 500 characters (at most 499), each idea kept,
nothing ships until approved, and a rewrite group never moves out of its source fact's privacy tier."""
from __future__ import annotations

import json

import pytest

from test_exporter import A1, ROOT, bot_step, ex, make_world, mem, run

CUT = ("Alex keeps the Contoso deck in the shared drive and reviews it with the pod every Monday. "
       "His partner Sam joins the Monday deck review. "
       "The next review covers the federation sources and the semantic layer for the bank account team and " * 5)[:500]
RW = ["Alex Blackwood keeps the Contoso deck in the shared drive and reviews it with the pod every Monday.",
      "Alex Blackwood's partner Sam joins the Monday deck review."]


def world(tmp_path):
    base = make_world(tmp_path)
    (tmp_path / "empty-sources").mkdir()
    return dict(base, BMX_RECOVERY_SOURCES=str(tmp_path / "empty-sources"))


def entry(approved: bool) -> str:
    return json.dumps({"source_id": ex.fact_id(CUT), "kind": "cut-rewrite", "facts": RW, "approved": approved,
                       "meaning_lost": True, "lost_note": "the last sentence stops mid-list", "kept_pct": 91.0}) + "\n"


def sample(n: int) -> str:
    """A clean standalone fact of exactly n characters (ends with a full stop)."""
    base = "Alex Blackwood reviews the Contoso deck plan with the pod every Monday and records the decisions. "
    body = (base * 8)[: n - 1].rstrip()
    body = body + "x" * (n - 1 - len(body))
    return body + "."


def test_rewrite_up_to_499_accepted_and_500_refused(tmp_path):
    (tmp_path / "work/recovery").mkdir(parents=True)
    p = tmp_path / "work/recovery/REWRITES.jsonl"
    assert ex.REWRITE_TARGET == 499
    for n in (451, 495, 499):
        ok = sample(n)
        assert len(ok) == n
        p.write_text(json.dumps({"source_id": "f-1", "facts": [ok], "approved": False}))
        assert ex.load_rewrites(tmp_path)["f-1"]["facts"] == [ok]
    for bad in (sample(500), sample(501), sample(495)[:-1] + " and"):
        p.write_text(json.dumps({"source_id": "f-1", "facts": [bad], "approved": False}))
        with pytest.raises(ex.ExportError):
            ex.load_rewrites(tmp_path)


LONG = ("Alex Blackwood reviews the Contoso deck plan with the pod every Monday and records the decisions. " * 12).strip()


@pytest.mark.parametrize("rule_on", [True, False])
def test_clean_451_495_499_ship_whole_and_500_refused(tmp_path, rule_on):
    """Approved clean rewrites of 451, 495 and 499 characters ship as one fact each (no part tag), rule on or off.
    A rewrite of 500 characters is refused (strictly under 500). Botmove through tools/botmove500.py packs each
    shipped fact whole. Export-time splitting of a 500-character fact is not the default."""
    import importlib.util
    from botmove.ingest import load_export
    from botmove import pipeline
    env = make_world(tmp_path)
    if not rule_on:
        env = dict(env, BMX_MEMORY_LENGTH_RULE="off")
    out = tmp_path / "out"
    run(env, A1, str(out))
    bot_step(out, facts=[{"text": LONG, "date": "2026-12-13", "memoryType": "user_profile"}])
    (out / "work/recovery").mkdir(parents=True, exist_ok=True)
    p = out / "work/recovery/REWRITES.jsonl"
    rws = [sample(451), sample(495).replace("Monday", "Friday", 1), sample(499).replace("Monday", "Sunday", 1)]
    assert [len(x) for x in rws] == [451, 495, 499]
    assert ex.looks_truncated(rws[1]) and ex.looks_truncated(rws[2])        # vendor would hold these
    p.write_text(json.dumps({"source_id": ex.fact_id(LONG), "facts": rws, "approved": True}) + "\n")
    r = run(env, A1, str(out), "--finalize")
    assert r.returncode == 0, r.stdout + r.stderr
    lines = mem(out, "shared") + mem(out, "test-bot")
    for x in rws:
        got = [m for m in lines if m["text"] == x]
        assert len(got) == 1 and "(part " not in got[0]["text"]
        assert not any(t.startswith(("group:", "part")) for t in got[0]["tags"]) and "rewritten" in got[0]["tags"]
        assert "unreviewed" not in got[0]["tags"]
    assert all(len(m["text"]) < 500 for m in lines)
    assert not list((out / "exports/.reports").glob("*/LENGTH-SPLITS.tsv"))
    spec = importlib.util.spec_from_file_location("bm500", ROOT / "tools/botmove500.py")
    bm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bm)
    if not rule_on:
        bm.memrule.disable()
    bm.install()
    try:
        for d in sorted(q for q in (out / "exports").iterdir() if q.is_dir() and not q.name.startswith(".")):
            exp = load_export(d)
            sel = json.loads((out / "exports/.reports/selections" / f"{d.name}.json").read_text())
            res = pipeline.classify(exp.facts, sel)
            packed = [f.text for f in res.packed]
            for x in rws:
                if x in [f.text for f in exp.facts]:
                    assert packed.count(x) == 1
            assert not res.splits
            assert not any("(part " in t for t in packed)
            assert not any(bm.looks_truncated_500(f.text) for f in exp.facts if len(f.text) < 500)
    finally:
        bm.uninstall()
        bm.memrule.enable()
    # a genuinely cut 495-character fact is still treated as cut
    assert bm.looks_truncated_500(sample(495)[:-1] + "x") and bm.looks_truncated_500("y" * 495)
    p.write_text(json.dumps({"source_id": ex.fact_id(LONG), "facts": [sample(500)], "approved": True}) + "\n")
    assert run(env, A1, str(out), "--finalize").returncode != 0


def test_words_within_allows_subject_and_stems_but_not_new_content():
    assert ex.words_within(RW, CUT)
    assert not ex.words_within(["Alex Blackwood loves the Contoso deck."], CUT)


@pytest.mark.parametrize("flags", [[], ["--exclude-private"], ["--aggressive-cleanse"]])
def test_unapproved_cut_rewrite_stays_held(tmp_path, flags):
    env = world(tmp_path)
    out = tmp_path / "out"
    run(env, A1, str(out), *flags)
    bot_step(out, facts=[{"text": CUT, "date": "2026-12-13", "memoryType": "user_profile"}])
    (out / "work/recovery").mkdir(parents=True, exist_ok=True)
    (out / "work/recovery/REWRITES.jsonl").write_text(entry(False))
    assert run(env, A1, str(out), "--finalize").returncode == 0
    texts = [m["text"] for m in mem(out, "shared") + mem(out, "test-bot")]
    assert CUT not in texts and not any(t in texts for t in RW)
    side = (out / "work/recovery/SIDE-BY-SIDE.md").read_text()
    assert "MEANING LOST AT CUT: yes" in side and "## Summary" in side and ex.fact_id(CUT) in side
    assert "draft-awaiting-check" in (out / "exports/.reports/shared/HELD-CUT.tsv").read_text()


def test_approved_rewrite_group_keeps_source_tier(tmp_path):
    env = world(tmp_path)
    out = tmp_path / "out"
    run(env, A1, str(out))
    bot_step(out, facts=[{"text": CUT, "date": "2026-12-13", "memoryType": "user_profile"}])
    (out / "work/recovery").mkdir(parents=True, exist_ok=True)
    (out / "work/recovery/REWRITES.jsonl").write_text(entry(True))
    assert run(env, A1, str(out), "--finalize").returncode == 0
    got = [m for m in mem(out, "shared") if m["text"] in RW]
    assert len(got) == 2 and CUT not in [m["text"] for m in mem(out, "shared")]
    want = "privacy:" + ex.classify(CUT, "user_profile")
    assert all(want in m["tags"] for m in got)


MARINA = ["{n} chose the Bristol backstory for her persona.", "{n}'s persona canon: she trained in Bristol.",
          "{n} reviews the Contoso privacy design.", "{n} and Alex agreed the deck plan.",
          "Ask {n} about the Teradata pitch.", "{n} is the presales architect for the Contoso pod."]


@pytest.mark.parametrize("mode", ["lenient", "aggressive"])
def test_marina_vane_without_dr_matches_dr_marina_vane(mode):
    for tmpl in MARINA:
        for kind in ("user_profile", "behavior", "world"):
            assert ex.classify(tmpl.format(n="Marina Vane"), kind, mode) == \
                ex.classify(tmpl.format(n="Dr. Marina Vane"), kind, mode), (tmpl, kind)
    assert ex.classify("Marina Vane reviews the Contoso privacy design.", "behavior", mode) == "work"


def test_clean_495_memory_fact_ships_whole_unclean_held(tmp_path):
    clean = sample(495).replace("Monday", "Tuesday", 1)[:494].rstrip(".") + "."
    clean = clean[:494] + "."
    unclean = sample(495).replace("Monday", "Friday", 1)[:494] + "x"
    assert len(clean) == 495 and len(unclean) == 495
    assert ex.looks_truncated(clean)                                     # vendor would call it cut
    assert ex.trunc_reasons(clean)[0] == [] and ex.trunc_reasons(unclean)[0]
    env = world(tmp_path)
    out = tmp_path / "out"
    run(env, A1, str(out))
    bot_step(out, facts=[{"text": clean, "date": "2026-12-13", "memoryType": "user_profile"},
                         {"text": unclean, "date": "2026-12-13", "memoryType": "user_profile"}])
    r = run(env, A1, str(out), "--finalize")
    assert r.returncode == 0, r.stdout + r.stderr
    lines = mem(out, "shared") + mem(out, "test-bot")
    got = [m for m in lines if m["text"] == clean]
    assert len(got) == 1 and "truncated" not in got[0]["tags"] and "(part " not in got[0]["text"]
    assert unclean not in [m["text"] for m in lines]                      # the cut one is held, never shipped
    assert ex.fact_id(unclean) in (out / "exports/.reports/shared/HELD-CUT.tsv").read_text()


def test_known_cut_clean_495_stays_held(tmp_path):
    """A clean 495-character fact that REWRITES.jsonl lists as a cut-fact rewrite is still held until approved."""
    known = sample(495).replace("Monday", "Sunday", 1)
    env = world(tmp_path)
    out = tmp_path / "out"
    run(env, A1, str(out))
    bot_step(out, facts=[{"text": known, "date": "2026-12-13", "memoryType": "user_profile"}])
    (out / "work/recovery").mkdir(parents=True, exist_ok=True)
    (out / "work/recovery/REWRITES.jsonl").write_text(json.dumps(
        {"source_id": ex.fact_id(known), "kind": "cut-rewrite", "approved": False,
         "facts": ["Alex Blackwood reviews the Contoso deck plan with the pod every Sunday."]}) + "\n")
    assert run(env, A1, str(out), "--finalize").returncode == 0
    texts = [m["text"] for m in mem(out, "shared") + mem(out, "test-bot")]
    assert known not in texts
    assert ex.fact_id(known) in (out / "exports/.reports/shared/HELD-CUT.tsv").read_text()
