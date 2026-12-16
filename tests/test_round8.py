"""Round 8 (Astrid's 3 feature defects, 14 Dec 2026): bounded .zst scanning that never crashes final_scan,
other-bot exclusion by full name, first name or slug, and Step 0 at the top of every LOAD-PROMPT."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from test_exporter import A1, A2, ROOT, bot_step, ex, make_world, run

HAVE_ZSTD = shutil.which("zstd") is not None
needs_zstd = pytest.mark.skipif(not HAVE_ZSTD, reason="zstd CLI not installed")
ZD = "Build every Contoso deck from the template. "


def _zst(data: bytes) -> bytes:
    return subprocess.run(["zstd", "-c", "-q"], input=data, capture_output=True, check=True).stdout


def _tar(name: str, data: bytes) -> bytes:
    import io
    import tarfile
    b = io.BytesIO()
    with tarfile.open(fileobj=b, mode="w") as tf:
        info = tarfile.TarInfo(name)
        info.size = len(data)
        tf.addfile(info, io.BytesIO(data))
    return b.getvalue()


# ------------------------------------------------------------------ item 1: .zst safety
@needs_zstd
def test_r8_bomb_peak_memory_bounded(tmp_path):
    bomb = tmp_path / "files-1.tar.zst"
    with bomb.open("wb") as fh:  # 1 GiB of zeros, a few dozen KB compressed
        subprocess.run("head -c 1073741824 /dev/zero | zstd -q -c", shell=True, stdout=fh, check=True)
    assert bomb.stat().st_size < 1024 * 1024
    child = (
        "import sys, resource; sys.path.insert(0, %r); sys.path.insert(0, %r)\n"
        "from bmexport import exporter as ex\n"
        "base = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss\n"
        "from pathlib import Path\n"
        "try:\n    ex.scan_path(Path(%r)); print('NO-RAISE')\n"
        "except ex.Unreadable as e:\n    print('UNREADABLE', e)\n"
        "print('RSS', base, resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)\n"
    ) % (str(ROOT / "src"), str(ROOT / "vendor/botmove-test-bundle/src"), str(bomb))
    res = subprocess.run([sys.executable, "-c", child], capture_output=True, text=True, timeout=600)
    assert "UNREADABLE zstd content too large to scan" in res.stdout, res.stdout + res.stderr
    base, peak = (int(x) for x in res.stdout.split("RSS ")[1].split())
    assert peak - base < 150 * 1024, (base, peak)  # KiB: well under the 1 GiB the bomb expands to


@needs_zstd
def test_r8_output_capped_and_exact_under_cap(tmp_path, monkeypatch):
    import os
    data = os.urandom(3 * 1024 * 1024)  # incompressible, so the ratio rule doesn't apply
    blob = _zst(data)
    monkeypatch.setattr(ex, "MAX_DECOMP", 2 * 1024 * 1024)
    assert ex.zstd_cap(len(blob)) == 2 * 1024 * 1024
    with pytest.raises(ex.Unreadable, match="too large"):
        ex.zstd_decompress_limited(blob)
    p = tmp_path / "x.zst"
    p.write_bytes(blob)
    with pytest.raises(ex.Unreadable, match="too large"):
        ex.zstd_decompress_limited(path=p)
    monkeypatch.setattr(ex, "MAX_DECOMP", 8 * 1024 * 1024)
    assert ex.zstd_decompress_limited(blob) == data and ex.zstd_decompress_limited(path=p) == data


@needs_zstd
def test_r8_no_uncapped_check_output_in_final_scan(tmp_path, monkeypatch):
    exports = tmp_path / "exports"
    good = exports / "bot/files/files-1.tar.zst"
    good.parent.mkdir(parents=True)
    good.write_bytes(_zst(_tar("reference/notes.md", (ZD + "\n").encode())))
    (exports / "bot/notes.md").write_text(ZD + "\n")

    def boom(*a, **k):
        raise AssertionError("uncapped check_output used")
    monkeypatch.setattr(subprocess, "check_output", boom)
    assert ex.final_scan(exports) == []
    import botmove.scrub as vs
    assert vs._open_tar is not ex._safe_open_tar  # vendor function restored after the scan


@needs_zstd
def test_r8_corrupt_tar_zst_unreadable_not_crash(tmp_path):
    exports = tmp_path / "exports"
    bad = exports / "bot/files/files-1.tar.zst"
    bad.parent.mkdir(parents=True)
    bad.write_bytes(b"\x28\xb5\x2f\xfd" + b"\xff" * 200)
    (exports / "bot/notes.md").write_text(ZD + "\n")
    problems = ex.final_scan(exports)
    assert problems == ["bot/files/files-1.tar.zst: unreadable"], problems


def test_r8_folder_scan_error_is_a_problem(tmp_path, monkeypatch):
    exports = tmp_path / "exports"
    (exports / "bot").mkdir(parents=True)
    (exports / "bot/notes.md").write_text(ZD + "\n")

    def broken(*a, **k):
        raise RuntimeError("scan blew up")
    monkeypatch.setattr(ex, "scan_tree", broken)
    assert ex.final_scan(exports) == ["bot: unreadable (folder scan failed)"]


@needs_zstd
def test_r8_corrupt_tar_zst_finalize_writes_scan_problems_and_cleans_build(tmp_path):
    # Archives are never copied at pass 1, so a .tar.zst can only reach the final scan if a staged copy changes
    # afterwards: the staged clean.md is replaced by a corrupt zstd stream (sniffed as zstd by magic bytes).
    env = make_world(tmp_path, {"clean.md": ZD + "clean"})
    out = tmp_path / "out"
    run(env, A1, str(out))
    bot_step(out)
    staged = next((out / "work/test-bot/stage").rglob("clean.md"))
    staged.unlink()
    staged.write_bytes(b"\x28\xb5\x2f\xfd" + b"\xff" * 200)
    r = run(env, A1, str(out), "--finalize")
    assert r.returncode == 1 and "nothing shipped" in r.stdout, r.stdout + r.stderr
    assert "Traceback" not in r.stderr
    assert not (out / ".build").exists() and not (out / "exports").exists()
    sp = (out / "work/SCAN-PROBLEMS.txt").read_text()
    assert "clean.md: unreadable" in sp


# ------------------------------------------------------------------ item 2: other-bot facts and paths
ROSTER = {
    "desmond-quill": {"full": "Desmond Quill", "first": "Desmond", "last": "Quill"},
    "felix-varga": {"full": "Felix Varga", "first": "Felix", "last": "Varga"},
    "marina-vane": {"full": "Marina Vane", "first": "Marina", "last": "Vane"},
}
CIRCLE = {"marina-vane"}
FORMS = ["Felix Varga", "Felix", "felix-varga"]


def decide(text):
    return ex.other_bot_fact(text, "desmond-quill", CIRCLE, ROSTER)


@pytest.mark.parametrize("form", FORMS)
@pytest.mark.parametrize("tpl", [
    "Persona canon for {n}: grew up in Columbus, Ohio, and studied music.",
    "Backstory ({n}): two older sisters and a dog called Muffins.",
    "I am {n}; I report to Alex and keep the demo notes.",
    "{n}'s personal notes: remember to refresh the voice sample on Friday.",
])
def test_r8_other_bot_fact_variants_excluded(tpl, form):
    text = tpl.format(n=form)
    # round 9 (Astrid): a first name alone only flags unless a bot-only word (persona, canon, backstory ...) is there
    want = "flag" if form == "Felix" and not ex.OTHER_BOT_ONLY.search(text) else "exclude"
    assert decide(text)[:2] == (want, "felix-varga"), text


@pytest.mark.parametrize("tpl", [
    "Persona canon for {n}: grew up in Hobart.",
    "Backstory ({n}): studied architecture in Sydney.",
])
def test_r8_teammate_persona_kept_and_flagged(tpl):
    for form in ("Marina Vane", "Marina", "marina-vane"):
        assert decide(tpl.format(n=form))[:2] == ("flag", "marina-vane")


@pytest.mark.parametrize("text", [
    "Alex (9 Oct 2026): before downgrading a Contoso capability claim, check with Felix.",
    "Alex's rule: decks go to felix-varga for the final design check.",
    "Alex's personal notes live in his OneNote, not on the box.",
    "I am Alex's account strategist; I own the account plans.",
    "Persona canon for every bot must stay consistent once set.",
    "Alex's backstory: grew up in West Virginia.",
    "Desmond Quill's personal notes on the trail-running club.",
])
def test_r8_fact_negatives_kept(text):
    assert decide(text)[0] == "keep", text


PATH_TPLS = [
    ("files/migration/desmond/core/files/workspace/team/{k}/persona.md", "team-folder-of-other-bot"),
    ("files/migration/desmond/core/files/workspace/{k}-scratch/probe.py", "scratch-of-other-bot"),
    ("files/migration/desmond/core/files/workspace/exports/{k}-memory-export.jsonl", "memory-export-of-other-bot"),
    ("files/migration/desmond/core/files/workspace/clone-kit-staging/bots/{k}/MEMORY.md", "bot-folder-of-other-bot"),
    ("files/migration/desmond/core/files/workspace/backup/bots/{k}.md", "backup-of-other-bot"),
]


@pytest.mark.parametrize("key", ["felix-varga", "felix", "felix_varga"])
@pytest.mark.parametrize("tpl, why", PATH_TPLS)
def test_r8_other_bot_path_variants(tpl, why, key):
    rel = tpl.format(k=key)
    if why == "team-folder-of-other-bot" and key == "felix":  # round 9/10: never dropped by first name in team/, only flagged
        assert ex.other_bot_path(rel, "desmond-quill", ROSTER) == ("felix-varga", "flag:team-first-name-folder"), rel
        return
    assert ex.other_bot_path(rel, "desmond-quill", ROSTER) == ("felix-varga", why), rel


@pytest.mark.parametrize("rel", [
    "files/migration/desmond/core/files/workspace/team/voices/voice-map.md",
    "files/migration/desmond/core/files/workspace/team/assets/deck.pptx",
    "files/migration/desmond/core/files/workspace/team/desmond/notes.md",
    "files/migration/desmond/core/files/workspace/desmond-scratch/notes.md",
    "files/migration/desmond/core/files/workspace/scratch/felix-ideas.md",
    "files/migration/desmond/core/files/workspace/exports/desmond-quill-memory-export.jsonl",
    "files/migration/desmond/core/files/workspace/clone-kit-staging/bots/desmond-quill/MEMORY.md",
    "files/migration/desmond/core/files/workspace/clone-kit-staging/bots/README.md",
    "files/migration/desmond/core/files/workspace/backup/bots/desmond.md",
    "files/migration/desmond/core/files/workspace/skycloud-review/scores/felix.csv",
    "files/reference/felix-varga-handover-notes-from-alex.md",
])
def test_r8_path_negatives_kept(rel):
    assert ex.other_bot_path(rel, "desmond-quill", ROSTER) is None, rel


def test_r8_include_other_bots_flag_still_works(tmp_path):
    att = {"clean.md": ZD + "clean", "team/bot-two/persona.md": ZD + "two", "bot-two-scratch/x.md": ZD + "x",
           "backup/bots/bot-two.md": ZD + "b"}
    env = make_world(tmp_path, att, second=True)
    names = {}
    for flag in ("", "--include-other-bots"):
        out = tmp_path / ("out" + flag.replace("-", "_"))
        r = run(env, A1, str(out), *([flag] if flag else []))
        assert r.returncode == 2, r.stdout + r.stderr
        names[flag] = {p.relative_to(out / "work/test-bot/stage").as_posix() for p in (out / "work/test-bot/stage").rglob("*") if p.is_file()}
    others = ("team/bot-two/persona.md", "bot-two-scratch/x.md", "backup/bots/bot-two.md")
    assert not any(n.endswith(o) for n in names[""] for o in others)
    # 0.4.2: a backup/ folder is held whole as backup-file under every flag, so only the other two come back
    assert all(any(n.endswith(o) for n in names["--include-other-bots"]) for o in others[:2])
    assert not any(n.endswith(others[2]) for n in names["--include-other-bots"])
    assert any(n.endswith("clean.md") for n in names[""])


# ------------------------------------------------------------------ item 3: Step 0 in every LOAD-PROMPT
def _load_pack_tool():
    import importlib.util
    spec = importlib.util.spec_from_file_location("botmove500_r8", ROOT / "tools/botmove500.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_r8_pack_wrapper_adds_step0():
    mod = _load_pack_tool()
    mod.install()
    try:
        import botmove.pack as pk
        assert pk.render_load_prompt is mod.render_load_prompt_step0
    finally:
        mod.uninstall()
    import botmove.pack as pk
    assert pk.render_load_prompt is mod._vendor_render_load_prompt


def test_r8_every_load_prompt_starts_with_step0(tmp_path):
    env = make_world(tmp_path, {"clean.md": ZD + "clean"})
    out = tmp_path / "out"
    assert run(env, A1, str(out), "--all").returncode == 2
    bot_step(out)
    r = run(env, A1, str(out), "--finalize")
    assert r.returncode == 0, r.stdout + r.stderr
    exports = out / "exports"
    sels = sorted((exports / ".reports/selections").glob("*.json"))
    assert sels
    packs = tmp_path / "packs"
    tool = [sys.executable, str(ROOT / "tools/botmove500.py")]
    shared = [s for s in sels if s.stem == "shared"]
    shared_pack = None
    for sel in shared + [s for s in sels if s.stem != "shared"]:
        extra = ["--shared-pack", str(shared_pack)] if shared_pack and sel.stem != "shared" else []
        res = subprocess.run(tool + ["pack", "--exports", str(exports), "--selection", str(sel), "--out", str(packs)] + extra,
                             capture_output=True, text=True, cwd=tmp_path, env=env)
        assert res.returncode == 0, res.stdout + res.stderr
        if sel.stem == "shared":
            shared_pack = next(packs.glob("shared-*"))
    prompts = sorted(list(exports.rglob("LOAD-PROMPT*.md")) + list(packs.rglob("LOAD-PROMPT*.md")))
    assert len(prompts) >= len(sels)
    for p in prompts:
        lines = p.read_text().splitlines()
        assert lines[0].startswith("# LOAD-PROMPT: ") and lines[0].endswith("(start here)"), p
        assert lines[2] == "## Step 0: Check before you load anything (read this first)", p
        assert "Never merge" in p.read_text()
    shared_prompts = [p for p in prompts if "/shared-" in p.as_posix()]
    if shared_prompts:
        assert shared_prompts[0].read_text().splitlines()[0] == \
            "# LOAD-PROMPT: shared owner facts, for the bot being created as Test Bot (start here)"  # round 9 heading
    bot_prompts = [p for p in prompts if "/test-bot-" in p.as_posix()]
    assert bot_prompts and all(p.read_text().startswith("# LOAD-PROMPT: become ") for p in bot_prompts)
