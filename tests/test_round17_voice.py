"""0.4.4: the speech setup travels in voice/, staging-folder identity holds, Step 0 wording in the next steps.
Synthetic data only."""
from __future__ import annotations

import json
from pathlib import Path

from test_exporter import FAKE_GH, make_world
from test_round16_load import build, pack_all
from bmexport import exporter as ex

MP3 = b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\xff\xfb\x90\x00" * 64
MAP = ("# Voice map\n\n| Persona | Slug | Voice | Tweaks | Notes |\n|---|---|---|---|---|\n"
       "| Alex Blackwood | alex-blackwood | en-US-GuyNeural | | |\n"
       "| Test Bot | test-bot | en-AU-WilliamMultilingualNeural | | Synthetic. Fallback en-GB-RyanNeural |\n")
SPEAK = ('#!/usr/bin/env bash\nslug="$1"; text="$2"; out="$3"; pitch="+0Hz"; rate="+0%"\ncase "$slug" in\n'
         '  alex-blackwood)  v=en-US-GuyNeural;;\n'
         '  test-bot)        v=en-AU-WilliamMultilingualNeural; rate="-5%";;\n'
         '  desmond-quill) kokoro b bm_george 0.95;;\n'
         '  *) exit 1;;\nesac\n')
IN_APP = {"voice_id": "grok-voice-desmond", "speed": 1.05, "language": "en-AU"}


def voice_world(tmp_path: Path, speak: str = SPEAK) -> dict:
    env = make_world(tmp_path)
    vdir = Path(env["BMX_VOICE_MAP"]).parent
    (vdir / "voice-map.md").write_text(MAP)
    (vdir / "speak.sh").write_text(speak)
    (vdir / "test-bot-intro.mp3").write_bytes(MP3)
    (vdir / "alex-blackwood-intro.mp3").write_bytes(MP3 + b"x")
    return env


def test_voice_bundle_ships_and_packs(tmp_path):
    env = voice_world(tmp_path)
    env, out, r2 = build(tmp_path, env, {"voice.json": json.dumps(IN_APP)})
    v = out / "exports/test-bot/voice"
    assert sorted(p.name for p in v.iterdir()) == ["in-app-voice.json", "speak-entry.json", "test-bot-intro.mp3",
                                                    "voice-map-row.md"]
    row = (v / "voice-map-row.md").read_text()
    assert "line 6" in row and "| test-bot |" in row and "alex-blackwood" not in row
    entry = json.loads((v / "speak-entry.json").read_text())
    assert entry == {"slug": "test-bot", "label": "scripted audio (edge-tts) only", "engine": "edge-tts", "voice": "en-AU-WilliamMultilingualNeural",
                     "pitch": "+0Hz", "rate": "-5%", "fallback": "en-GB-RyanNeural", "speak_sh_line": 5,
                     "speak_sh_entry": 'test-bot)        v=en-AU-WilliamMultilingualNeural; rate="-5%";;'}
    assert (v / "test-bot-intro.mp3").read_bytes() == MP3
    assert json.loads((v / "in-app-voice.json").read_text()) == IN_APP
    man = (out / "exports/.reports/test-bot/MANIFEST.tsv").read_text().splitlines()
    for name in ("voice-map-row.md", "speak-entry.json", "test-bot-intro.mp3", "in-app-voice.json"):
        assert any(r.startswith(f"voice/{name}\t") and r.endswith("\tshipped") for r in man), name
        assert f"test-bot/voice/{name}" in (out / "exports/MD5SUMS.txt").read_text(), name
    assert not any("files/voice/" in r for r in man)                       # no second copy of the sample
    bot = pack_all(env, out, tmp_path)["test-bot"]                         # pack_all also verifies each pack
    names = {"voice/" + p.name for p in (bot / "voice").iterdir()}
    assert {"voice/voice.json", "voice/speak-entry.json", "voice/voice-map-row.md", "voice/test-bot-intro.mp3",
            "voice/in-app-voice.json"} <= names
    pm = {f["path"] for f in json.loads((bot / "manifest.json").read_text())["files"]}
    sums = (bot / "MD5SUMS.txt").read_text()
    for n in names:
        assert n in pm and n in sums, n
    assert (bot / "voice/test-bot-intro.mp3").read_bytes() == MP3
    prompt = (bot / "LOAD-PROMPT.md").read_text()
    assert "- Voice: follow the Voice step below." in prompt and "## Voice\n" in prompt
    assert "voice/speak-entry.json" in prompt and "voice/voice-map-row.md" in prompt
    assert "voice/test-bot-intro.mp3" in prompt and "voice/in-app-voice.json" in prompt
    assert "don't overwrite it" in prompt and "voice-settings tool" in prompt
    assert prompt.index("## Picture and voice") < prompt.index("## Voice\n")
    assert "the owner's shared user_profile facts" in r2.stdout and "already has a persona or memories" not in r2.stdout


def test_no_in_app_voice_and_secret_entry_held(tmp_path):
    bad = SPEAK.replace('rate="-5%";;', 'rate="-5%"; TOKEN=' + FAKE_GH + ';;')
    env = voice_world(tmp_path, bad)
    env, out, _ = build(tmp_path, env)
    v = out / "exports/test-bot/voice"
    assert not (v / "speak-entry.json").exists() and not (v / "in-app-voice.json").exists()
    assert (v / "voice-map-row.md").is_file() and (v / "test-bot-intro.mp3").is_file()
    exc = (out / "exports/.reports/test-bot/EXCLUDED.tsv").read_text()
    assert "voice/speak-entry.json\tscan:" in exc
    text = "".join(p.read_text(errors="ignore") for p in (out / "exports").rglob("*") if p.is_file())
    assert FAKE_GH not in text
    prompt = (pack_all(env, out, tmp_path)["test-bot"] / "LOAD-PROMPT.md").read_text()
    assert "In-app call voice: none captured" in prompt and "voice/in-app-voice.json" not in prompt


def test_speak_entry_parsing(tmp_path, monkeypatch):
    (tmp_path / "speak.sh").write_text(SPEAK)
    monkeypatch.setattr(ex, "VOICES_DIR", tmp_path)
    k = ex.speak_entry("desmond-quill")
    assert k["engine"] == "kokoro" and k["voice"] == "bm_george" and k["rate"] == "0.95" and k["speak_sh_line"] == 6
    e = ex.speak_entry("alex-blackwood", "| x | alex-blackwood | v | | Fallback en-GB-LibbyNeural |")
    assert (e["voice"], e["pitch"], e["rate"], e["fallback"]) == ("en-US-GuyNeural", "+0Hz", "+0%", "en-GB-LibbyNeural")
    assert ex.speak_entry("nobody") is None


def test_identity_superseded_in_staging_folders():
    r = ex.nocopy_reason
    assert r("files/migration/x/incoming/IDENTITY-CHECKLIST.md") == "identity:superseded"
    assert r("files/migration/x/staging/old/profile/settings.json") == "identity:superseded"
    assert r("files/migration/x/inbox/PAGES.md") == "identity:superseded"
    assert r("files/migration/x/incoming/NOTE.md") is None
    assert r("files/migration/x/core/notes/SETTINGS.md") is None               # not a staging or identity folder
    assert r("files/attachments/incoming/IDENTITY-CHECKLIST.md") is None        # only the migration folder


def test_incoming_checklist_held_end_to_end(tmp_path):
    env = make_world(tmp_path)
    mig = Path(env["BMX_WORKSPACE"]) / "migration/test"
    (mig / "incoming").mkdir()
    (mig / "incoming/IDENTITY-CHECKLIST.md").write_text("# Checklist\nAlex Blackwood setup copy. CHECK-HOLD-41\n")
    (mig / "incoming/NOTE.md").write_text("# Note\nHandover note. NOTE-KEEP-17\n")
    env, out, _ = build(tmp_path, env)
    text = "".join(p.read_text(errors="ignore") for p in (out / "exports").rglob("*.md"))
    assert "CHECK-HOLD-41" not in text and "NOTE-KEEP-17" in text
    exc = (out / "exports/.reports/test-bot/EXCLUDED.tsv").read_text()
    assert "files/migration/test/incoming/IDENTITY-CHECKLIST.md\tidentity:superseded" in exc


MIG_MAP = ("# Team voice map (edge-tts, Microsoft neural voices). Use: ./speak.sh <slug> \"<text>\" out.mp3\n"
           "| Persona | Slug | Voice | Tweaks | Notes |\n|---|---|---|---|---|\n"
           "| Alex Blackwood (M, Ohio) | alex-blackwood | en-US-GuyNeural | | |\n"
           "| Test Bot (M, Perth) | test-bot | en-AU-WilliamMultilingualNeural | rate -5% | Fallback en-GB-RyanNeural |\n"
           "\n## Update: some personas use Kokoro\n\n## Current voices after Kokoro switch (authoritative)\n"
           "| Slug | Engine/voice | Speed |\n|---|---|---|\n"
           "| alex-blackwood | Kokoro am_adam | 1.0 |\n"
           "| desmond-quill, test-bot, nadia-x | edge-tts as listed above | - |\n")


def test_voice_map_found_in_migration_copy(tmp_path):
    """r2/r3 logged "no voice-map row" though the migration copy had one: no voices folder configured here."""
    env = make_world(tmp_path)
    Path(env["BMX_VOICE_MAP"]).unlink()
    tv = Path(env["BMX_WORKSPACE"]) / "migration/test/identity/voice/team-voices"
    tv.mkdir(parents=True)
    (tv / "voice-map.md").write_text(MIG_MAP)
    (tv / "speak.sh").write_text(SPEAK)
    (tv / "test-bot-intro.mp3").write_bytes(MP3)
    (tv / "bak").mkdir()
    (tv / "bak/voice-map.md").write_text(MIG_MAP.replace("en-AU-William", "en-IE-Connor"))
    env, out, r2 = build(tmp_path, env)
    v = out / "exports/test-bot/voice"
    assert sorted(p.name for p in v.iterdir()) == ["speak-entry.json", "test-bot-intro.mp3", "voice-map-row.md"]
    row = (v / "voice-map-row.md").read_text()
    assert "(line 5)" in row and "Scripted audio (edge-tts) only" in row and "en-IE-Connor" not in row
    voice = json.loads((out / "exports/test-bot/voice.json").read_text())
    assert voice["scripted_audio"]["voice"] == "en-AU-WilliamMultilingualNeural" and voice["scripted_audio"]["speed"] == 0.95
    assert voice["in_app_voice"] is None and "voice_id" not in voice
    log = "".join(p.read_text(errors="ignore") for p in (out / "exports/.reports").rglob("*") if p.is_file())
    log += r2.stdout
    assert "no voice-map row" not in log


def test_voice_map_table_formats(tmp_path):
    p = tmp_path / "voice-map.md"
    p.write_text(MIG_MAP)
    edge, auth = ex.parse_voice_map(p)
    assert set(edge) == {"alex-blackwood", "test-bot"}
    assert set(auth) == {"alex-blackwood"}                    # the comma-listed edge-tts row points back to the edge table
    v, slug = ex.build_voice("alex-blackwood", "alex", p)
    assert v["label"] == "scripted audio (kokoro) only" and v["scripted_audio"]["voice"] == "am_adam"
    v, slug = ex.build_voice("test-bot", "test", p)
    assert v["label"] == "scripted audio (edge-tts) only" and slug == "test-bot"
    assert ex.voice_map_row(("test-bot",), p)[1] == 5
    assert ex.voice_map_row(("desmond-quill",), p) is None    # a name in a comma list isn't a row of its own
    assert ex.build_voice("nobody", "nobody", p) == (None, None)


def test_tts_names_never_become_in_app_voice(tmp_path):
    raw = tmp_path
    for vid in ("en-AU-WilliamMultilingualNeural", "edge-tts:en-GB-RyanNeural", "kokoro:bm_george", "bf_emma"):
        (raw / "voice.json").write_text(json.dumps({"voice_id": vid}))
        assert ex.bot_voice(raw) is None, vid
    (raw / "voice.json").write_text(json.dumps({"voice_id": "eve", "speed": 1.0}))
    assert ex.bot_voice(raw)["voice_id"] == "eve"
    step = ex.voice_load_step({"bot": {"kind": "bot"}, "files": [{"path": "voice/speak-entry.json"},
                                                                 {"path": "voice/in-app-voice.json"}]})
    assert "scripted audio (edge-tts) only" in step and "not an app call voice" in step
    assert "only work in a turn your owner" in step
