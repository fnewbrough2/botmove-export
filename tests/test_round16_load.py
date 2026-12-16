"""0.4.3: workstream/world meta, profile step, Step 0 wording, same-account shared pack, headless packaging,
backup rows in MANIFEST, checksum digits in the final scan. Synthetic data only."""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

from test_exporter import A1, ROOT, bot_step, make_world, run  # noqa: F401
from bmexport import exporter as ex

WS_DERIVED = "Pod review notes for the Contoso pilot live in the workstream file."
WS_BOT = "The Contoso pilot deck uses the blue template for every customer slide."
WS_NONE = "Alex Blackwood keeps a running list of open Contoso questions."
WORLD = "Desmond Quill runs the Contoso data platform team in Brisbane."
UP = "Alex Blackwood prefers decks to default to .pptx files."
FACTS = [
    {"text": WS_DERIVED, "date": "2026-12-12", "memoryType": "workstream", "file": "/bot/workstream/pod-work-review"},
    {"text": WS_BOT, "date": "2026-12-12", "memoryType": "workstream", "file": "/bot/workstream/contoso-pilot",
     "meta": {"name": "Contoso pilot (blue)"}},
    {"text": WS_NONE, "date": "2026-12-12", "memoryType": "workstream"},
    {"text": WORLD, "date": "2026-12-12", "memoryType": "world", "file": "/bot/person/desmond-quill"},
    {"text": UP, "date": "2026-12-10", "memoryType": "user_profile"},
]


def build(tmp_path: Path, env=None, raw_files=None):
    env = env or make_world(tmp_path)
    out = tmp_path / "out"
    r1 = run(env, A1, str(out), "--all", "--include-shared")
    assert r1.returncode == 2, r1.stdout + r1.stderr
    bot_step(out, facts=FACTS)
    for name, data in (raw_files or {}).items():
        (out / "work/test-bot/raw" / name).write_text(data)
    r2 = run(env, A1, str(out), "--finalize")
    assert r2.returncode == 0, r2.stdout + r2.stderr
    return env, out, r2


def pack_all(env, out: Path, tmp: Path) -> dict:
    """Headless route: the --all selections in exports/.reports/selections fed straight to the wrapper."""
    tool = [sys.executable, str(ROOT / "tools/botmove500.py")]
    exports, packs = out / "exports", tmp / "packs"
    sels = sorted((exports / ".reports/selections").glob("*.json"))
    shared_pack, got = None, {}
    for sel in [s for s in sels if s.stem == "shared"] + [s for s in sels if s.stem != "shared"]:
        extra = ["--shared-pack", str(shared_pack)] if shared_pack and sel.stem != "shared" else []
        res = subprocess.run(tool + ["pack", "--exports", str(exports), "--selection", str(sel), "--out", str(packs)]
                             + extra, capture_output=True, text=True, cwd=tmp, env=env)
        assert res.returncode == 0, res.stdout + res.stderr
        pk = next(p for p in packs.glob(f"{sel.stem}-*") if p.is_dir())
        ver = subprocess.run(tool + ["verify", str(pk)], capture_output=True, text=True, cwd=tmp, env=env)
        assert ver.returncode == 0, ver.stdout + ver.stderr
        got[sel.stem] = pk
        if sel.stem == "shared":
            shared_pack = pk
    return got


def lines(p: Path):
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.is_file() else []


def test_meta_profile_and_step0_in_bot_pack(tmp_path):
    env, out, r2 = build(tmp_path)
    assert "Headless" in r2.stdout and "approve" in r2.stdout            # printed next steps
    mem = {o["text"]: o for o in lines(out / "exports/test-bot/memory.jsonl")}
    assert "meta.name:Pod work review" in mem[WS_DERIVED]["tags"]
    packs = pack_all(env, out, tmp_path)
    bot = packs["test-bot"]
    ws = {o["text"]: o for o in lines(bot / "memory/workstream.jsonl")}
    assert ws[WS_DERIVED]["meta"] == {"name": "Pod work review"}        # derived from the library path
    assert ws[WS_BOT]["meta"] == {"name": "Contoso pilot (blue)"}        # the bot's own meta wins
    assert ws[WS_NONE]["meta"] is None                                   # unknown: the loader derives and logs
    world = {o["text"]: o for o in lines(bot / "memory/world.jsonl")}
    assert world[WORLD]["meta"] == {"kind": "person", "name": "Desmond Quill"}
    assert all("meta" not in o for o in lines(bot / "memory/behavior.jsonl"))
    prompt = (bot / "LOAD-PROMPT.md").read_text()
    head = prompt.splitlines()
    assert head[0].startswith("# LOAD-PROMPT: become ") and head[2].startswith("## Step 0")
    assert "Don't count user_profile facts" in prompt and "placeholder name" in prompt and "Never merge" in prompt
    assert "## Workstream and world names" in prompt and "derived_names" in prompt
    assert "## Profile" in prompt and "profile/profile.json" in prompt and "your profile tool" in prompt
    assert (bot / "profile/profile.json").is_file()
    assert "Anything not listed here stays at its default" not in prompt
    assert "## Picture and voice" in prompt and "Picture: set your profile picture" in prompt
    assert prompt.index("## Step 0") < prompt.index("## Profile") < prompt.index("## Picture and voice")
    shared = (packs["shared"] / "LOAD-PROMPT.md").read_text()
    assert shared.splitlines()[2].startswith("## Step 0")
    assert "## Same account? Skip this pack" in shared and "different account" in shared
    assert "## Profile" not in shared and "## Picture and voice" not in shared


def test_voice_none_found_line(tmp_path):
    env = make_world(tmp_path)
    Path(env["BMX_VOICE_MAP"]).write_text("| Persona | Slug | Voice | Tweaks | Notes |\n|---|---|---|---|---|\n")
    env, out, _ = build(tmp_path, env)
    prompt = (pack_all(env, out, tmp_path)["test-bot"] / "LOAD-PROMPT.md").read_text()
    assert "- Voice: none found, stays default." in prompt and "Picture: set your profile picture" in prompt


def test_backup_rows_in_manifest(tmp_path):
    env = make_world(tmp_path, {"ops/pre-update-backup/a.md": "copy\n", "notes/plan.md.bak": "old\n"})
    env, out, _ = build(tmp_path, env)
    man = (out / "exports/.reports/test-bot/MANIFEST.tsv").read_text().splitlines()
    assert any(r.startswith("files/attachments/ops/pre-update-backup/\t") and r.endswith("not-copied:backup-file")
               for r in man)
    assert any(r.startswith("files/attachments/notes/plan.md.bak\t") and r.endswith("not-copied:backup-file")
               for r in man)


def test_fact_meta_unit():
    m = ex.fact_meta
    assert m({"memoryType": "behavior", "file": "/bot/workstream/x"}) == {}
    assert m({"memoryType": "workstream", "file": "/bot/workstream/q4-rfp-plan"}) == {"name": "Q4 rfp plan"}
    assert m({"memoryType": "world", "file": "/bot/company/contoso-labs"}) == {"kind": "company", "name": "Contoso labs"}
    assert m({"memoryType": "world", "meta": {"kind": "person", "name": "Alex Blackwood"}}) == \
        {"kind": "person", "name": "Alex Blackwood"}
    assert m({"memoryType": "workstream", "meta": "bad"}) == {}


def _wrapper():
    spec = importlib.util.spec_from_file_location("botmove500_r16", ROOT / "tools/botmove500.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_checksum_digits_do_not_fail_the_final_scan(tmp_path):
    mod = _wrapper()
    digest = "4111111111111111" + "abcdef0123456789"            # a md5-shaped digest whose digits look like a card
    (tmp_path / "MD5SUMS.txt").write_text(f"{digest}  memory/behavior.jsonl\n")
    (tmp_path / "manifest.json").write_text(json.dumps({"files": [{"path": "a", "md5": digest}]}))
    assert any("card_number" in p for p in mod._vendor_scan_tree(tmp_path))      # vendor alone flags it
    assert mod.scan_tree_digests(tmp_path) == []
    (tmp_path / "manifest.json").write_text(json.dumps({"note": "card 4111 1111 1111 1111", "md5": digest}))
    assert mod.scan_tree_digests(tmp_path) == ["manifest.json matches card_number"]   # a real one still fails
