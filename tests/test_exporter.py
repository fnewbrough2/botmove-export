"""Exporter tests on synthetic data (v0.4). One or more tests per review finding (REVIEW-2026-12-12.md)."""
from __future__ import annotations

import base64
import codecs
import io
import json
import os
import subprocess
import sys
import urllib.parse
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "export-bot.sh"
sys.path.insert(0, str(ROOT / "vendor/botmove-test-bundle/src"))
sys.path.insert(0, str(ROOT / "src"))
sys.dont_write_bytecode = True
from bmexport import exporter as ex  # noqa: E402
from botmove.ids import fact_id  # noqa: E402

A1 = "00000000-test-4000-8000-000000000001"
A2 = "00000000-test-4000-8000-000000000002"
FAKE_GH = "ghp_" + "Zq9" * 12
FAKE_SK = "sk-" + "x1" * 12
FAKE_ANT = "sk-ant-" + "a1B2" * 6
FULL = ("Alex believes the ability to perceive time depends on memory, because without a remembered "
        "past there is no felt flow of time at all.")
CUT = FULL[:80] + " (trimmed)"
LONG = " ".join(f"Sentence {i} explains one more step of the export plan for the deck work." for i in range(12))
LONG_FAMILY = LONG + " His wife Rebecca reviewed the last deck."
LOST = ("This fact about the Contoso deck was cut off in the middle of the sentence and nothing else on the box has "
        "the rest of it, so the exporter must flag it and the")
FAMILY = "Alex spent his third birthday with his grandparents Ray and Ollie."
UP_LACH = "Alex prefers decks to default to .pptx files for the Contoso pitch."
UP_BOTH = "Alex wants Contoso customer decks to lead with time to value."
UP_ONLY2 = "Alex told Bot Two that the RFP pricing appendix lives in the Teradata workbook."


def pptx_with_notes(text: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("ppt/slides/slide1.xml", "<p:sld><a:t>Contoso deck</a:t></p:sld>")
        zf.writestr("ppt/notesSlides/notesSlide1.xml", f"<p:notes><a:t>{text}</a:t></p:notes>")
    return buf.getvalue()


def make_agent(agents: Path, aid: str, name: str, attachments: dict | None = None) -> Path:
    a = agents / aid
    (a / "attachments").mkdir(parents=True)
    (a / "assets").mkdir()
    (a / "profile.json").write_text(json.dumps({"name": name, "description": "A synthetic bot for tests.", "title": ""}))
    (a / "settings.json").write_text("{}")
    (a / "avatar.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 64)
    (a / "store.db").write_bytes(b"SQLite format 3\x00")
    for rel, data in (attachments or {}).items():
        p = a / "attachments" / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data if isinstance(data, bytes) else data.encode())
    return a


def make_world(tmp: Path, attachments: dict | None = None, second: bool = False) -> dict:
    agents = tmp / "agents"
    make_agent(agents, A1, "Test Bot · Director of Testing", attachments)
    if second:
        make_agent(agents, A2, "Bot Two · Second Tester")
    ws = tmp / "ws"
    mig = ws / "migration/test"
    (mig / "core/memory").mkdir(parents=True)
    (mig / "core/memory/facts.md").write_text("- " + FULL + "\n")
    (mig / "core/transcripts").mkdir(parents=True)
    (mig / "core/transcripts/chat.md").write_text("Transcript about the Contoso deck.\n")
    (mig / "core/profile").mkdir(parents=True)
    (mig / "core/profile/conversation-blobs.json").write_text("{}")
    (mig / "core/profile/store-db-kv.json").write_text("{}")
    (mig / "identity/persona").mkdir(parents=True)
    (mig / "identity/persona/persona.md").write_text(
        "# Voice\nTest Bot is calm and plain-spoken.\n\n# Home\nTest Bot's mum and his wife live in Brisbane.\n")
    (ws / "team/voices").mkdir(parents=True)
    (ws / "team/voices/voice-map.md").write_text(
        "| Persona | Slug | Voice | Tweaks | Notes |\n|---|---|---|---|---|\n"
        "| Test Bot | test-bot | en-AU-WilliamMultilingualNeural | | |\n")
    (tmp / "workflows/test-skill").mkdir(parents=True)
    (tmp / "workflows/test-skill/SKILL.md").write_text("# Test skill\n\nDo the test thing.\n")
    (tmp / "cfg").mkdir()
    (tmp / "cfg/privacy-overrides.txt").write_text("")
    return dict(os.environ, BMX_AGENTS=str(agents), BMX_WORKSPACE=str(ws), BMX_SKILL_DIRS=str(tmp / "workflows"),
                BMX_VOICE_MAP=str(ws / "team/voices/voice-map.md"), BMX_DESIGNATED="test-bot",
                BMX_BOX_SECRET_DIR=str(tmp / "nobox"), BMX_CONFIG=str(tmp / "cfg"), PYTHONDONTWRITEBYTECODE="1")


def run(env, *args):
    return subprocess.run(["bash", str(SCRIPT), *args], env=env, capture_output=True, text=True)


def facts_default():
    return [
        {"text": CUT, "date": "2026-12-12", "memoryType": "behavior"},
        {"text": FULL, "date": "2026-12-11", "memoryType": "behavior"},
        {"text": LONG, "date": "2026-12-12", "memoryType": "behavior"},
        {"text": LONG_FAMILY, "date": "2026-12-12", "memoryType": "workstream"},
        {"text": LOST, "date": "2026-12-12", "memoryType": "behavior"},
        {"text": "Use this key " + FAKE_GH + " for the repo deck work.", "date": "2026-12-12", "memoryType": "behavior"},
        {"text": UP_LACH, "date": "2026-12-10", "memoryType": "user_profile"},
        {"text": UP_BOTH, "date": "2026-12-10", "memoryType": "user_profile"},
        {"text": FAMILY, "date": "2026-12-13", "memoryType": "user_profile"},
        {"text": "Pod review notes live in the workstream file.", "date": "2026-12-12", "memoryType": "workstream",
         "file": "/bot/workstream/pod-work-review"},
    ]


def bot_step(out: Path, slug="test-bot", facts=None, routines=None, marks=None, totals=None, raw_bytes=None):
    raw = out / "work" / slug / "raw"
    facts = facts_default() if facts is None else facts
    if raw_bytes is not None:
        (raw / "memory-raw.jsonl").write_bytes(raw_bytes)
    else:
        (raw / "memory-raw.jsonl").write_text("\n".join(json.dumps(f) for f in facts) + "\n")
    if totals is None:
        totals = {}
        for t in ("user_profile", "behavior", "workstream", "world"):
            n = len({f["text"] for f in facts if f["memoryType"] == t})
            totals[t] = {"total": n, "collected": n, "missing": 0}
    (raw / "totals.json").write_text(json.dumps(totals))
    (raw / "routines-raw.json").write_text(json.dumps(routines if routines is not None else [
        {"id": "r1", "name": "Weekly deck check", "prompt": "Check the Contoso deck folder.", "schedule": "0 9 * * 1",
         "timezone": "America/New_York", "trigger": "schedule", "enabled": True},
        {"id": "r2", "name": "Leaky", "prompt": "Call the API with Bearer " + "t0k3n" * 6, "trigger": "schedule"},
    ]))
    (raw / "skills.txt").write_text("test-skill\n.hidden-skill\nmissing-skill\n")
    (raw / "persona-confirm.md").write_text("# Sign-off\nI sign off as Test Bot.\n")
    (raw / "connectors.txt").write_text("Outlook\n")
    if marks is not None:
        (raw / "privacy-marks.txt").write_text(marks)


def mem(out: Path, slug: str):
    p = out / "exports" / slug / "memory.jsonl"
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.is_file() else []


def shipped(out: Path):
    return {p.relative_to(out / "exports").as_posix(): p for p in (out / "exports").rglob("*") if p.is_file()}


@pytest.fixture
def full_run(tmp_path):
    big = b"A" * (6 * 1024 * 1024) + ("\nTD_PASSWORD=" + "s3cr3tvalue").encode()
    att = {
        "clean.txt": "A clean note about the Contoso deck plan.\n",
        "deck.pptx": pptx_with_notes("speaker notes: " + FAKE_GH),
        "clean.pptx": pptx_with_notes("Contoso positioning notes"),
        "utf16.txt": codecs.BOM_UTF16_LE + ("token note " + FAKE_ANT).encode("utf-16-le"),
        "bom.txt": codecs.BOM_UTF8 + ("api " + FAKE_SK).encode(),
        "big.log": big,
        "broken.docx": b"PK\x03\x04not really a zip",
        "my-credentials/notes.txt": "plain words",
        "transcripts/t1.md": "a transcript",
        ".env": "API_KEY=" + FAKE_SK + "\n",
        "id_ed25519": "x", ".pgpass": "x", "rclone.conf": "x", "kubeconfig": "x", "service-account-1.json": "{}",
    }
    env = make_world(tmp_path, att)
    out = tmp_path / "out"
    r1 = run(env, A1, str(out), "--all", "--include-shared")
    assert r1.returncode == 2, r1.stderr
    bot_step(out)
    r2 = run(env, A1, str(out), "--finalize")
    assert r2.returncode == 0, r2.stdout + r2.stderr
    return env, out, r1, r2, tmp_path


# ------------------------------------------------------------------ security
def test_S1_unscanned_never_copied(full_run):
    env, out, r1, r2, _ = full_run
    files = shipped(out)
    names = {Path(k).name for k in files}
    for bad in ("deck.pptx", "utf16.txt", "bom.txt", "big.log", "broken.docx"):
        assert bad not in names, bad
    assert "clean.pptx" in names and "clean.txt" in names
    exc = (out / "exports/.reports/test-bot/EXCLUDED.tsv").read_text()
    assert "deck.pptx\tscan:zip:" in exc and "broken.docx\tunreadable" in exc and "big.log\tscan:" in exc


def test_S1_final_scan_fails_on_unreadable(tmp_path):
    (tmp_path / "bot").mkdir()
    (tmp_path / "bot/bad.xlsx").write_bytes(b"PK\x03\x04junk")
    assert any("unreadable" in p for p in ex.final_scan(tmp_path))


@pytest.mark.parametrize("text", [
    "access_token: abc", "TD_PASSWORD=a", "AGENTMAIL_API_KEY=" + "q" * 5, '{"password": "p"}',
    "teradatasql://user:pw@host/db", FAKE_ANT, "xai-" + "a" * 20, "sk_live_" + "b" * 16, "AIza" + "c" * 30,
    "gho_" + "d" * 20, "-----BEGIN PGP PRIVATE KEY BLOCK-----",
    "blob " + base64.b64encode(("token=" + FAKE_GH).encode()).decode(),
    "u=" + urllib.parse.quote("password=hunter2&x=" + FAKE_GH, safe=""),
])
def test_S2_patterns(text):
    assert ex.secret_reasons(text), text


def test_S2_prose_not_flagged():
    assert not ex.secret_reasons("Key: the deck is ready for review.")
    assert not ex.secret_reasons("Alex never prints the key and never changes credentials.")


def test_S3_blocklist(tmp_path):
    root = tmp_path
    # r11 (Alex): name substrings are not held, so my-credentials/ is gone from this list (see test_round11)
    (root / "my-credentials-notes.txt").write_text("x")
    assert not ex.floor_reason(root / "my-credentials-notes.txt", root)
    for rel in ("id_ed25519", ".pgpass", "rclone.conf", "kubeconfig",
                "service-account-1.json"):
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x")
        assert ex.floor_reason(p, root), rel
    (root / ".env").write_text("x")
    (root / "innocent.txt").symlink_to(root / ".env")
    assert ex.floor_reason(root / "innocent.txt", root)


def test_S3_dot_skill_rejected(full_run):
    env, out, *_ = full_run
    assert ".hidden-skill\tinvalid_skill_name" in (out / "exports/.reports/test-bot/EXCLUDED.tsv").read_text()
    assert not (out / "exports/test-bot/skills/.hidden-skill").exists()


# ------------------------------------------------------------------ privacy
def test_P1_lenient_keeps_relationship():
    assert ex.classify("Desmond's backstory: his mum is a teacher.", "behavior") == "relationship"
    assert ex.classify("Alex feels he and his AI companions share moments and history.", "user_profile") == "relationship"
    assert ex.classify("Alex's A1C fell to 6.1% at his last check.", "user_profile") == "health"
    assert ex.classify("His wife Rebecca reviewed the deck plan.", "user_profile") == "family"
    assert ex.classify("Alex's mortgage payment is due on the first.", "user_profile") == "finance"
    assert not ex.is_private("relationship", "lenient") and ex.is_private("personal", "aggressive")


def test_P1_strong_first_and_persona_scope():
    # Alex, 14 Dec 3:22 PM: fictional persona backstories are exempt from the aggressive holds
    assert ex.classify("Desmond's backstory: his mum is a teacher.", "user_profile", "aggressive") == "work"
    assert ex.classify("My persona: my wife is a nurse.", "behavior", "aggressive") == "work"
    assert ex.classify("Polly's persona: 38, from Brisbane.", "behavior", "aggressive") == "work"
    assert ex.classify("Polly's persona: 38, from Brisbane.", "user_profile", "aggressive") == "work"  # round 13


def test_P2_generic_words_and_file_prefix():
    assert ex.classify("Alex likes data and AI work with the team and partners.", "user_profile", "aggressive") == "work"
    assert ex.file_label_text("files/attachments/contoso-deck.md") == "contoso deck md"
    assert ex.classify("Notes on the Contoso deck. His wife loved it.", "file", "aggressive") == "family"


def test_P3_defaults_and_markers():
    for kind in ("world", "file", "routine", "user_profile"):  # round 13: no "private when unsure"
        assert ex.classify("Plain uncertain sentence.", kind, "aggressive") == "work"
    assert ex.classify("Plain uncertain sentence.", "behavior", "aggressive") == "work"
    assert ex.classify("Reach him at alex.n@example-mail.com", "behavior", "aggressive") == "work"  # not a consumer domain
    assert ex.classify("Reach him at alex.n@gmail.com", "behavior", "aggressive") == "personal-account"
    assert ex.classify("Call 804-555-0134 after six.", "behavior", "aggressive") == "work"  # r2: phone needs a personal cue
    assert ex.classify("Call his cell 804-555-0134 after six.", "behavior", "aggressive") == "personal-account"
    assert ex.classify("He lives at 1200 Oak Hill Road now.", "behavior", "aggressive") == "personal-account"
    assert ex.classify("He manages his anxiety well.", "behavior", "aggressive") == "health"
    assert ex.classify("His labs came back fine.", "behavior", "aggressive") == "health"
    assert ex.classify("His girlfriend visited.", "behavior", "aggressive") == "work"  # Alex 3:22 PM: harmless family ships
    assert ex.classify("His girlfriend is in hospital after surgery.", "behavior", "aggressive") != "work"


def test_P4_transcripts_and_blobs_not_copied(full_run):
    env, out, *_ = full_run
    names = set(shipped(out))
    assert not any("transcript" in n or "conversation-blob" in n or "store-db-kv" in n for n in names)
    man = (out / "exports/.reports/test-bot/MANIFEST.tsv").read_text()
    assert "not-copied:transcript" in man and "not-copied:conversation-blob" in man and "not-copied:store-db-kv" in man


def test_P5_marks_overrides_and_parts(tmp_path):
    env = make_world(tmp_path, {"contoso-plan.md": "Contoso deck plan."})
    out = tmp_path / "out"
    run(env, A1, str(out), "--all", "--exclude-private")
    bot_step(out, marks="fact: Alex prefers decks to default\nfile: *contoso-plan*\n")
    r = run(env, A1, str(out), "--finalize")
    assert r.returncode == 0, r.stdout + r.stderr
    exc = (out / "exports/.reports/test-bot/EXCLUDED.tsv").read_text()
    exc_shared = (out / "exports/.reports/shared/EXCLUDED.tsv").read_text()
    assert "privacy:owner-marked" in exc_shared            # mark applied to the shared pool
    assert "contoso-plan.md\tprivacy:owner-marked" in exc  # file mark re-applied at finalize
    assert not any("His wife Rebecca" in m["text"] for m in mem(out, "test-bot"))  # part 2 makes group private
    ex.OVERRIDES["f-000000000001"] = "work"
    try:
        assert ex.final_class("Alex prefers decks.", "user_profile", ["alex prefers"], ["f-000000000001"]) == "owner-marked"
    finally:
        ex.OVERRIDES.pop("f-000000000001")


AMBIG = "Alex sketches route maps on Sunday mornings and says it clears his head."


@pytest.mark.parametrize("flag,ships", [(None, True), ("--exclude-private", True), ("--aggressive-cleanse", True)])
def test_T1_privacy_tiers_ambiguous_fact(tmp_path, flag, ships):
    env = make_world(tmp_path)
    out = tmp_path / "out"
    assert run(env, A1, str(out), *([flag] if flag else [])).returncode == 2
    facts = facts_default() + [{"text": AMBIG, "date": "2026-12-12", "memoryType": "user_profile"},
                               {"text": "Alex finds Desmond's dry humour a good match for his own.", "date": "2026-12-12",
                                "memoryType": "user_profile"}]
    bot_step(out, facts=facts)
    r = run(env, A1, str(out), "--finalize")
    assert r.returncode == 0, r.stdout + r.stderr
    texts = [m["text"] for m in mem(out, "shared")] + [m["text"] for m in mem(out, "test-bot")]
    assert (AMBIG in texts) is ships
    assert any("dry humour" in t for t in texts) is ships
    if flag != "--exclude-private":
        assert FAMILY in texts                      # default ships every fact; aggressive ships harmless family memories (Alex, 14 Dec 3:22 PM)
    else:
        assert FAMILY not in texts                  # explicit family detail still drops under --exclude-private


def test_T1_help_documents_tiers():
    env = dict(os.environ)
    out = " ".join(run(env, "--help").stdout.split())
    assert "--aggressive-cleanse" in out and "Never on by default" in out


P6_CONFIRM = "# Voice\nTest Bot is calm and plain-spoken.\n\n# Home\nTest Bot's mum and his wife live in Brisbane.\n"


def test_P6_persona_sections_and_profile(tmp_path):
    env = make_world(tmp_path)
    (Path(env["BMX_AGENTS"]) / A1 / "profile.json").write_text(json.dumps(
        {"name": "Test Bot · Director of Testing", "description": "Test Bot tracks Alex's A1C and blood sugar."}))
    lenient = tmp_path / "lenient"
    run(env, A1, str(lenient), "--all", "--exclude-private")
    bot_step(lenient)
    (lenient / "work/test-bot/raw/persona-confirm.md").write_text(P6_CONFIRM)   # 0.4.1: persona-confirm.md only
    assert run(env, A1, str(lenient), "--finalize").returncode == 0
    assert "his wife" in (lenient / "exports/test-bot/persona.md").read_text()   # persona stays in (lenient)
    out = tmp_path / "out"
    run(env, A1, str(out), "--all", "--aggressive-cleanse")
    bot_step(out)
    (out / "work/test-bot/raw/persona-confirm.md").write_text(P6_CONFIRM)
    assert run(env, A1, str(out), "--finalize").returncode == 0
    persona = (out / "exports/test-bot/persona.md").read_text()
    assert "calm and plain-spoken" in persona and "his wife" in persona  # fictional persona exempt (Alex, 14 Dec 3:22 PM)
    assert json.loads((out / "exports/test-bot/profile.json").read_text())["description"] == ""


def test_P7_raw_not_shipped(full_run):
    env, out, *_ = full_run
    sums = (out / "exports/MD5SUMS.txt").read_text()
    assert "raw" not in sums and "memory-raw" not in sums and "work/" not in sums
    assert not any("/raw/" in "/" + k for k in shipped(out))
    assert FAKE_GH not in "".join(p.read_text(errors="ignore") for p in shipped(out).values())


# ------------------------------------------------------------------ data
def test_D1_per_bot_user_profile_and_pool(tmp_path):
    env = make_world(tmp_path, second=True)
    out = tmp_path / "out"
    assert run(env, "--team", str(out)).returncode == 2
    bot_step(out, "test-bot")
    bot_step(out, "bot-two", facts=[{"text": UP_BOTH, "date": "2026-12-11", "memoryType": "user_profile"},
                                    {"text": UP_ONLY2, "date": "2026-12-11", "memoryType": "user_profile"}], routines=[])
    r = run(env, "--team", str(out), "--finalize")
    assert r.returncode == 0, r.stdout + r.stderr
    shared = [m["text"] for m in mem(out, "shared")]
    two = mem(out, "bot-two")
    assert UP_BOTH in shared and UP_LACH in shared and UP_ONLY2 not in shared
    assert [m for m in two if m["text"] == UP_ONLY2][0]["tags"].count("src:own-user-profile") == 1
    assert not any(m["text"] == UP_BOTH for m in two)


def test_D2_cut_facts_held_unless_recovered(full_run):
    env, out, *_ = full_run
    sel = json.loads((out / "work/selections/test-bot.json").read_text())
    assert not any("truncated" in b["exclude_tags"] for b in sel["memory"].values())
    beh = mem(out, "test-bot")
    assert not any(m["text"] == LOST for m in beh)                     # cut, no full source: held, not shipped cut
    assert not any(m["text"] == FULL for m in beh)        # recovered, but held until Alex approves its rewrite
    assert "held:recovered-awaiting-approval" in (out / "exports/.reports/test-bot/EXCLUDED.tsv").read_text()
    assert fact_id(LOST) in (out / "exports/.reports/test-bot/HELD-CUT.tsv").read_text()
    assert not any(m["text"] == CUT for m in beh)
    assert not any("truncated" in m["tags"] or "(part " in m["text"] for m in beh)
    rows = (out / "exports/.reports/test-bot/TRUNCATED.tsv").read_text()
    assert fact_id(LOST) in rows and fact_id(CUT) in rows
    assert "held:cut-no-source" in (out / "exports/.reports/test-bot/EXCLUDED.tsv").read_text()
    side = (out / "work/recovery/SIDE-BY-SIDE.md").read_text()
    assert fact_id(LOST) in side and not (out / "exports/work").exists()


def test_D2_cut_facts_never_ship_under_any_tier(tmp_path):
    env = make_world(tmp_path)
    for flags in (["--aggressive-cleanse"], ["--exclude-private"]):
        out = tmp_path / ("o" + flags[0])
        run(env, A1, str(out), *flags)
        bot_step(out)
        assert run(env, A1, str(out), "--finalize").returncode == 0
        assert not any(m["text"] == LOST for m in mem(out, "test-bot"))


def test_D3_recover_rules():
    own = [ex.clean_candidate(x) for x in (FULL, CUT)]
    got, how = ex.recover(CUT, own)
    assert got == ex.normalise(FULL) and how == "unique"
    alt = FULL.replace("felt flow", "sense")
    assert ex.recover(CUT, own + [ex.clean_candidate(alt)])[1] == "ambiguous"
    assert ex.recover(CUT, [ex.clean_candidate(CUT)])[0] is None   # other sources are never searched
    mid = "Something before. " + FULL
    assert ex.recover(CUT, [ex.clean_candidate(mid)])[0] is None  # must start with the whole cut text


def test_D4_provenance_manifest_dedupe(full_run):
    env, out, *_ = full_run
    prov = (out / "exports/.reports/test-bot/PROVENANCE.tsv").read_text()
    assert prov.startswith("fact_id\tgroup\tagent_ids") and A1 in prov
    man = json.loads((out / "exports/.reports/EXPORT-MANIFEST.json").read_text())
    assert man["exporter_version"] == ex.EXPORTER_VERSION and man["format"] == ex.FORMAT_VERSION
    rep = {"excluded": ex.Counter(), "truncated": [], "dedupe": [], "prov": [], "manifest": [], "split": 0}
    facts = [{"text": "Same fact about the deck.", "date": "2026-12-01", "memoryType": "behavior"},
             {"text": "Same fact about the deck.", "date": "2026-12-09", "memoryType": "behavior"}]
    kept = ex.build_bot_facts({"agent_id": A1}, {"facts": facts}, rep)
    assert len(kept) == 1 and kept[0]["date"] == "2026-12-09" and rep["dedupe"][0][2] == "duplicate-in-own-dump"


def test_D5_totals_missing_fails(tmp_path):
    env = make_world(tmp_path)
    out = tmp_path / "out"
    run(env, A1, str(out))
    t = {k: {"total": 3, "collected": 2, "missing": 1} for k in ("user_profile", "behavior", "workstream", "world")}
    bot_step(out, totals=t)
    r = run(env, A1, str(out), "--finalize")
    assert r.returncode == 1 and "incomplete" in r.stderr and not (out / "exports").exists()


def test_D6_long_facts_held_without_approved_rewrite(full_run):
    env, out, *_ = full_run
    shipped = mem(out, "test-bot")
    assert all(len(m["text"]) <= 500 for m in shipped)
    assert not any(m["text"].startswith("Sentence") or "(part " in m["text"] for m in shipped)   # no numbered parts
    assert "held:needs-approved-rewrite" in (out / "exports/.reports/test-bot/EXCLUDED.tsv").read_text()


@pytest.mark.parametrize("kind", ["bad_utf8", "bad_json", "bad_routine"])
def test_D7_strict_inputs(tmp_path, kind):
    env = make_world(tmp_path)
    out = tmp_path / "out"
    run(env, A1, str(out))
    if kind == "bad_utf8":
        bot_step(out, raw_bytes=b'{"text": "caf\xe9", "memoryType": "behavior"}\n',
                 totals={k: {"total": 0, "collected": 0, "missing": 0} for k in ("user_profile", "behavior", "workstream", "world")})
    elif kind == "bad_json":
        bot_step(out, raw_bytes=b'{"text": "ok", "memoryType": "behavior"\n',
                 totals={k: {"total": 0, "collected": 0, "missing": 0} for k in ("user_profile", "behavior", "workstream", "world")})
    else:
        bot_step(out, routines=[{"id": 5, "prompt": "x"}])
    r = run(env, A1, str(out), "--finalize")
    assert r.returncode == 1, r.stdout + r.stderr
    assert not (out / "exports").exists() and not (out / ".build").exists()


# ------------------------------------------------------------------ robustness
def test_R1_out_inside_source_refused_and_caps(tmp_path):
    env = make_world(tmp_path)
    inside = Path(env["BMX_AGENTS"]) / A1 / "attachments" / "out"
    r = run(env, A1, str(inside))
    assert r.returncode == 64 and not inside.exists()
    env2 = dict(env, BMX_MAX_FILES="1")
    out = tmp_path / "out"
    (Path(env["BMX_AGENTS"]) / A1 / "attachments/a.txt").write_text("Contoso deck a")
    (Path(env["BMX_AGENTS"]) / A1 / "attachments/b.txt").write_text("Contoso deck b")
    r = run(env2, A1, str(out))
    assert r.returncode == 1 and "BMX_MAX_FILES" in r.stderr and not out.exists()


def test_R1_symlink_into_out_skipped(tmp_path):
    env = make_world(tmp_path)
    out = tmp_path / "out"
    (Path(env["BMX_AGENTS"]) / A1 / "attachments/loop").symlink_to(tmp_path / "out.tmp")
    assert run(env, A1, str(out)).returncode == 2
    assert not (out / "work/test-bot/stage/files/attachments/loop").exists()


def test_R2_atomic_resume_exit_codes(tmp_path):
    env = make_world(tmp_path)
    out = tmp_path / "out"
    (tmp_path / "out.tmp").mkdir()
    r = run(env, A1, str(out))
    assert r.returncode == 64 and "--resume" in r.stderr
    r = run(env, A1, str(out), "--resume")
    assert r.returncode == 2 and "expected" in r.stdout and not (tmp_path / "out.tmp").exists()
    bot_step(out)
    assert run(env, A1, str(out), "--finalize").returncode == 0
    first = (out / "exports/.reports/test-bot/EXCLUDED.tsv").read_text()
    assert run(env, A1, str(out), "--finalize").returncode == 0
    assert (out / "exports/.reports/test-bot/EXCLUDED.tsv").read_text() == first
    assert run(env, A1).returncode == 64


def test_R3_targets_list_help_collisions(tmp_path):
    env = make_world(tmp_path, second=True)
    assert run(env, "--help").returncode == 0
    lst = run(env, "--list").stdout
    assert "test-bot" in lst and "bot-two" in lst
    bad = tmp_path / "never"
    assert run(env, "no-such-bot", str(bad)).returncode == 64 and not bad.exists()
    assert run(env, "Test Bot", str(tmp_path / "o1")).returncode == 2
    assert run(env, "bot-two", str(tmp_path / "o2")).returncode == 2
    make_agent(Path(env["BMX_AGENTS"]), "00000000-test-4000-8000-000000000003", "Test Bot · Clone")
    slugs = [ln.split("\t")[1] for ln in run(env, "--list").stdout.splitlines()]
    assert "test-bot-0000" in slugs or len(set(slugs)) == len(slugs)
    base = tmp_path / "m"
    (base / "test").mkdir(parents=True)
    (base / "test-two").mkdir()
    assert ex.match_dir(base, "test-bot", "test")[0] is None
    assert (ROOT / "config/rooms.example.txt").is_file()


def test_R4_bot_step_text():
    text = (ROOT / "BOT-STEP.md").read_text()
    for needle in ("allSettled", "limit: 50", "totals.json", "world"):
        assert needle in text


def test_R5_next_steps_and_docs(full_run):
    env, out, r1, r2, _ = full_run
    assert "Next Botmove steps" in r2.stdout
    assert (ROOT / "README.md").is_file() and (ROOT / "GUIDE-LINUX.md").is_file()
    design = (ROOT / "DESIGN.md").read_text()
    assert "Nothing has been built" not in design and "botmove-self-export" not in design


def test_R6_held_counts_and_review(full_run):
    env, out, r1, r2, _ = full_run
    assert "held by rule:" in r1.stdout and "held by rule:" in r2.stdout
    review = (out / "exports/.reports/REVIEW-HELD.md").read_text()
    assert "Likely false positives" in review
    recon = (out / "exports/.reports/RECONNECT.md").read_text()
    assert "never edited" in recon and "rewords the item" not in recon


def test_R7_python_hint(tmp_path):
    r = subprocess.run(["bash", str(SCRIPT), "--list"], env=dict(os.environ, BMX_PYTHON="/nonexistent/python3"),
                       capture_output=True, text=True)
    assert r.returncode == 69 and "Install Python" in r.stderr


def test_V1_vendor_untouched():
    vend = ROOT / "vendor"
    with zipfile.ZipFile(vend / "botmove-test-bundle.zip") as zf:
        names = {n for n in zf.namelist() if not n.endswith("/")}
        for n in names:
            p = vend / n
            info = zf.getinfo(n)
            if (info.external_attr >> 16) & 0o170000 == 0o120000:   # stored symlink
                assert p.is_symlink() and os.readlink(p) == zf.read(n).decode(), n
            else:
                assert p.read_bytes() == zf.read(n), n
    extra = [p for p in (vend / "botmove-test-bundle").rglob("*")
             if p.is_file() and "__pycache__" not in p.parts and ".pytest_cache" not in p.parts]
    assert len(extra) == len(names)
