"""Round 7b/7c (Alex, 14 Dec 2026, 7:28-7:31 PM): single-bot exports leave out other bots' memories by default
(job-relevant ones are kept and flagged), --include-other-bots keeps them, and every LOAD-PROMPT opens with the
fresh-bot check."""
import json
from collections import Counter
from pathlib import Path

import pytest
from test_exporter import ex

ROSTER = {
    "desmond-quill": {"full": "Desmond Quill", "first": "Desmond", "last": "Quill"},
    "ronan-kessel": {"full": "Ronan Kessel", "first": "Ronan", "last": "Kessel"},
    "felix-varga": {"full": "Felix Varga", "first": "Felix", "last": "Varga"},
    "eva-sandoval": {"full": "Eva Sandoval", "first": "Eva", "last": "Sandoval"},
    "ivor-montegrano": {"full": "Ivor Montegrano", "first": "Ivor", "last": "Montegrano"},
    "rhoda-lark": {"full": "Rhoda Lark", "first": "Rhoda", "last": "Lark"},
    "marina-vane": {"full": "Marina Vane", "first": "Marina", "last": "Vane"},
}
CIRCLE = {"ronan-kessel", "marina-vane"}


def decide(text):
    return ex.other_bot_fact(text, "desmond-quill", CIRCLE, ROSTER)


@pytest.mark.parametrize("text", [
    "Felix Varga persona (restored 12 Dec 2026 from 16 Nov backup): grew up in Columbus, Ohio.",
    "Eva Sandoval fictional persona canon: she/her, 33, raised in San Diego.",
    "My (Ivor Montegrano's) profile picture was set on 12 Dec 2026 at Alex's request.",
    "My email address (Ivor Montegrano) is the Grok Bot alias ivor-example@mail.example.",
    "This bot (formerly Rhoda Lark) has an AgentMail account with inbox rhoda-example.",
])
def test_r7b_other_bot_memory_excluded(text):
    assert decide(text)[0] == "exclude", text


@pytest.mark.parametrize("text, why", [
    ("Ronan Kessel's persona backstory: wife Nora, children Maisie and Rhys.", "identity-of-teammate"),
    ("Ronan Kessel's email is the Grok Bot alias ronan-example@mail.example.", "identity-of-teammate"),
    ("Felix Varga's email is the Grok Bot alias felix-example@mail.example.", "contact-of-teammate"),
    ("On my previous account I used a voice called Kai because the real Felix loved it.", "first-person-unclear-owner"),
])
def test_r7b_job_relevant_or_unclear_kept_and_flagged(text, why):
    assert decide(text)[:3:2] == ("flag", why), text


@pytest.mark.parametrize("text", [
    "Alex (9 Oct 2026): before downgrading a Contoso capability claim, consult Marina.",
    "Alex's rule: AI team member names (Ronan, Marina and the rest) never appear in published deliverables.",
    "My persona (approved by Alex via Rhoda Lark): Desmond Quill, Director of Account Strategy & Planning.",
    "Backstory family: my mum is Ruth Quill, a retired teacher; Felix suggested the detail.",
    "Alex's daughter plays the violin.",
])
def test_r7b_owner_rules_and_own_facts_kept(text):
    assert decide(text)[0] == "keep", text


@pytest.mark.parametrize("rel, owner", [
    ("files/migration/desmond/core/files/workspace/backup/bots/felix-varga.md", "felix-varga"),
    ("files/migration/desmond/core/files/workspace/backup/bots/dr-marina-vane.md", "marina-vane"),
    ("files/migration/07-felix-varga/core/notes.md", "felix-varga"),
    ("files/migration/desmond/core/skills/workflows/marina-vane-getting-started/SKILL.md", "marina-vane"),
])
def test_r7b_other_bot_paths(rel, owner):
    assert ex.other_bot_path(rel, "desmond-quill", ROSTER)[0] == owner


@pytest.mark.parametrize("rel", [
    "files/migration/desmond/core/files/workspace/backup/bots/desmond-quill.md",
    "files/migration/desmond/core/files/workspace/skycloud-review/scores/ivor.csv",
    "files/migration/desmond/core/files/workspace/clone-kit-staging/agent-table.md",
    "files/reference/voice-map.md",
])
def test_r7b_own_and_shared_work_paths_kept(rel):
    assert ex.other_bot_path(rel, "desmond-quill", ROSTER) is None


def _state(tmp_path, include):
    out = tmp_path / "out"
    (out / "work" / "desmond-quill" / "stage").mkdir(parents=True)
    (out / "work" / "desmond-quill" / "stage" / "profile-src.json").write_text(
        json.dumps({"description": "I lead the pod with Ronan Kessel."}))
    state = {"team": False, "opts": {"single_bot": True, "include_other_bots": include},
             "bots": [{"slug": "desmond-quill"}]}
    facts = [{"type": "user_profile", "text": t, "tags": [], "date": None} for t in (
        "Felix Varga persona (restored 12 Dec 2026): grew up in Columbus, Ohio.",
        "Ronan Kessel's persona backstory: wife Nora.",
        "Alex's daughter plays the violin.")]
    inputs = {"desmond-quill": {"facts": [{"text": "Pod notes with Ronan Kessel.", "file": "/bot/rules"}]}}
    return out, state, inputs, {"desmond-quill": facts}, {"desmond-quill": {"excluded": Counter()}}


def test_r7b_apply_rule_default_and_flag(tmp_path, monkeypatch):
    monkeypatch.setattr(ex, "bot_roster", lambda: ROSTER)
    out, state, inputs, fb, reps = _state(tmp_path, False)
    ex.apply_other_bot_rule(state, out, inputs, fb, reps)
    texts = [f["text"] for f in fb["desmond-quill"]]
    assert not any(t.startswith("Felix") for t in texts) and len(texts) == 2
    ronan = next(f for f in fb["desmond-quill"] if f["text"].startswith("Ronan"))
    assert "other-bot-review" in ronan["tags"]
    assert any(r.startswith("other-bot:") for _, r in reps["desmond-quill"]["excluded"])
    review = (out / "work" / "desmond-quill" / "OTHER-BOTS.tsv").read_text()
    assert "excluded" in review and "kept-flagged" in review
    out2, state2, inputs2, fb2, reps2 = _state(tmp_path / "b", True)
    ex.apply_other_bot_rule(state2, out2, inputs2, fb2, reps2)
    assert len(fb2["desmond-quill"]) == 3 and not reps2["desmond-quill"]["excluded"]


def test_r7b_team_export_untouched(tmp_path, monkeypatch):
    monkeypatch.setattr(ex, "bot_roster", lambda: ROSTER)
    out, state, inputs, fb, reps = _state(tmp_path, False)
    state["team"] = True
    ex.apply_other_bot_rule(state, out, inputs, fb, reps)
    assert len(fb["desmond-quill"]) == 3


def test_r7b_cli_flag_exists():
    import contextlib, io
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), pytest.raises(SystemExit):
        ex.run(["--help"])
    assert "--include-other-bots" in buf.getvalue()


# ---- r7c: LOAD-PROMPT opens with the fresh-bot check
def test_r7c_load_prompt_first_check():
    lp = ex.render_load_prompt("Kiran Abbott · Virtual CEO", "## 1. Check the package\nRun md5sum.\n")
    first = lp.split("## 1.")[0]
    assert lp.index("Step 0") < lp.index("## 1. Check the package")
    assert "new, empty bot" in first
    assert "stop here and don't load anything" in first
    assert "create a new bot and load this package there" in first
    assert "in their own words in this chat" in first and "Don't go on by yourself" in first
    assert "Never merge" in first and "Never blend the two personas" in first


def test_r7c_next_steps_mention_fresh_bot():
    txt = ex.next_steps(Path("/v"), Path("/o"), Path("/o/exports"), False, ["desmond-quill"], "x")
    assert "new, empty bot" in txt and "never merge" in txt


# ---- r7d: .tar.zst (Botmove pack files) is decompressed with the system zstd and scanned, not held as unreadable
def _zst(data):
    import subprocess
    return subprocess.run(["zstd", "-c", "-q"], input=data, capture_output=True, check=True).stdout


def _tar(name, data):
    import io, tarfile
    b = io.BytesIO()
    with tarfile.open(fileobj=b, mode="w") as tf:
        info = tarfile.TarInfo(name); info.size = len(data); tf.addfile(info, io.BytesIO(data))
    return b.getvalue()


@pytest.mark.skipif(__import__("shutil").which("zstd") is None, reason="zstd CLI not installed")
def test_r7d_zstd_tar_scanned(tmp_path):
    clean = tmp_path / "files-1.tar.zst"
    clean.write_bytes(_zst(_tar("reference/notes.md", b"Build every deck from the Contoso template.\n")))
    assert ex.scan_path(clean) == []
    bad = tmp_path / "files-2.tar.zst"
    bad.write_bytes(_zst(_tar("notes.txt", b"token ghp_" + b"Zq9x" * 6 + b"7Lm2\n")))
    hits = ex.scan_path(bad)
    assert hits and hits[0].startswith("zstd:tar:")


def test_r7d_zstd_without_cli_still_held(tmp_path, monkeypatch):
    import shutil
    monkeypatch.setattr(shutil, "which", lambda name: None)
    p = tmp_path / "x.zst"
    p.write_bytes(b"\x28\xb5\x2f\xfd" + b"\x00" * 32)
    with pytest.raises(ex.Unreadable):
        ex.scan_path(p)


@pytest.mark.skipif(__import__("shutil").which("zstd") is None, reason="zstd CLI not installed")
def test_r7d_corrupt_zstd_held(tmp_path):
    p = tmp_path / "bad.zst"
    p.write_bytes(b"\x28\xb5\x2f\xfd" + b"\xff" * 64)
    with pytest.raises(ex.Unreadable):
        ex.scan_path(p)
