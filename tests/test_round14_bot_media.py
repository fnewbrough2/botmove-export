"""0.4.1: the bot supplies its own picture and voice; box fallback; vanilla bots are skipped silently. Synthetic only."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from test_exporter import A1, ROOT, bot_step, make_world, run, shipped  # noqa: F401
from bmexport import exporter as ex

JPEG = b"\xff\xd8\xff\xe0" + b"\x00\x10JFIF" + b"\x00" * 64
PNG = b"\x89PNG\r\n\x1a\n" + b"\x01" * 64
BOT_VOICE = {"voice_id": "grok-voice-desmond-quill", "speed": 1.1, "language": "en-GB"}


def finalize(env, out, raw_files=None):
    assert run(env, A1, str(out), "--all").returncode == 2
    bot_step(out)
    raw = out / "work/test-bot/raw"
    for name, data in (raw_files or {}).items():
        (raw / name).write_bytes(data if isinstance(data, bytes) else data.encode())
    r = run(env, A1, str(out), "--finalize")
    assert r.returncode == 0, r.stdout + r.stderr
    return out / "exports"


def bot_load_prompt(env, exports: Path, tmp: Path) -> str:
    tool = [sys.executable, str(ROOT / "tools/botmove500.py")]
    packs = tmp / "packs"
    sels = sorted((exports / ".reports/selections").glob("*.json"))
    shared_pack = None
    for sel in [s for s in sels if s.stem == "shared"] + [s for s in sels if s.stem != "shared"]:
        extra = ["--shared-pack", str(shared_pack)] if shared_pack and sel.stem != "shared" else []
        res = subprocess.run(tool + ["pack", "--exports", str(exports), "--selection", str(sel), "--out", str(packs)]
                             + extra, capture_output=True, text=True, cwd=tmp, env=env)
        assert res.returncode == 0, res.stdout + res.stderr
        if sel.stem == "shared":
            shared_pack = next(packs.glob("shared-*"))
    return next(packs.glob("test-bot-*")).joinpath("LOAD-PROMPT.md").read_text()


def test_bot_provided_avatar_and_voice_win(tmp_path):
    env = make_world(tmp_path)
    exports = finalize(env, tmp_path / "out", {"avatar.jpg": JPEG, "voice.json": json.dumps(BOT_VOICE)})
    names = set(shipped(tmp_path / "out"))
    assert "test-bot/avatar/avatar.jpg" in names and "test-bot/avatar/avatar.png" not in names
    assert (exports / "test-bot/avatar/avatar.jpg").read_bytes() == JPEG
    voice = json.loads((exports / "test-bot/voice.json").read_text())
    iav = voice["in_app_voice"]                                       # 0.4.4: in-app call voice is its own field
    assert iav["voice_id"] == BOT_VOICE["voice_id"] and iav["speed"] == 1.1 and iav["language"] == "en-GB"
    assert voice["scripted_audio"]["voice"] == "en-AU-WilliamMultilingualNeural" and "voice_id" not in voice
    man = (exports / ".reports/test-bot/MANIFEST.tsv").read_text()
    assert any(r.startswith("avatar/avatar.jpg\t") and r.endswith("\tshipped") for r in man.splitlines())
    prompt = bot_load_prompt(env, exports, tmp_path)
    assert prompt.startswith("# LOAD-PROMPT: become ")           # Step 0 still first
    assert "## Picture and voice" in prompt and "avatar/avatar.jpg" in prompt and "voice/voice.json" in prompt
    assert prompt.index("## Step 0") < prompt.index("## Picture and voice")


def test_fallback_to_box_avatar_and_voice_map(tmp_path):
    env = make_world(tmp_path)
    exports = finalize(env, tmp_path / "out")
    assert (exports / "test-bot/avatar/avatar.png").is_file()
    voice = json.loads((exports / "test-bot/voice.json").read_text())
    assert voice["scripted_audio"]["engine"] == "edge-tts" and voice["label"] == "scripted audio (edge-tts) only"
    assert voice["scripted_audio"]["voice"] == "en-AU-WilliamMultilingualNeural"
    assert voice["in_app_voice"] is None and "voice_id" not in voice  # 0.4.4: edge-tts is never an app call voice


def test_default_voice_and_bad_avatar_fall_back(tmp_path):
    env = make_world(tmp_path)
    exports = finalize(env, tmp_path / "out", {"voice.json": json.dumps({"voice_id": "default", "speed": 1.0}),
                                               "avatar.png": "not really a picture"})
    assert (exports / "test-bot/avatar/avatar.png").read_bytes().startswith(b"\x89PNG")
    v = json.loads((exports / "test-bot/voice.json").read_text())
    assert v["scripted_audio"]["engine"] == "edge-tts" and v["in_app_voice"] is None
    exc = (exports / ".reports/test-bot/EXCLUDED.tsv").read_text()
    assert "raw/avatar.png\tavatar:not-an-image" in exc


def test_vanilla_bot_is_skipped_silently(tmp_path):
    env = make_world(tmp_path)
    (Path(env["BMX_AGENTS"]) / A1 / "avatar.png").unlink()
    Path(env["BMX_VOICE_MAP"]).write_text("| Persona | Slug | Voice | Tweaks | Notes |\n|---|---|---|---|---|\n")
    out = tmp_path / "out"
    exports = finalize(env, out, {"voice.json": json.dumps({"voice_id": "grok-default", "is_default": True})})
    names = set(shipped(out))
    assert not any(n.startswith("test-bot/avatar/") for n in names) and "test-bot/voice.json" not in names
    exc = (exports / ".reports/test-bot/EXCLUDED.tsv").read_text()
    assert "avatar" not in exc and "voice" not in exc                # no held item, no warning
    prompt = bot_load_prompt(env, exports, tmp_path)
    assert "Picture and voice" not in prompt                         # no load step: defaults stay


def test_media_load_step_unit():
    files = [{"path": "avatar/avatar.png"}, {"path": "avatar/avatar.md5"}, {"path": "voice/voice.json"}]
    step = ex.media_load_step({"bot": {"kind": "bot"}, "files": files})
    assert "profile-picture tool" in step and "Voice: follow the Voice step below." in step   # 0.4.4: details in Voice
    vstep = ex.voice_load_step({"bot": {"kind": "bot"}, "files": files + [{"path": "voice/in-app-voice.json"}]})
    assert "voice-settings tool" in vstep and "voice/in-app-voice.json" in vstep
    assert ex.media_load_step({"bot": {"kind": "bot"}, "files": [{"path": "memory/x.jsonl"}]}) == ""
    assert ex.media_load_step({"bot": {"kind": "shared_memory"}, "files": files}) == ""
    assert ex.media_load_step({"bot": {"kind": "bot"}, "files": [{"path": "voice/voice.json"}]}).count("picture") == 0
