import json
import os
import subprocess
import sys
import tarfile
from pathlib import Path

from botmove.ids import fact_id
from botmove.models import MEMORY_TYPES
from botmove.pipeline import equation_errors
from botmove.split import rejoin

ROOT = Path(__file__).resolve().parents[1]
EXPORTS = ROOT / "examples" / "synthetic"
ENV = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
MARKERS = (
    "sk-FAKEKEYONLY0000000000NOTREAL",
    "hunter2-example",
    "MARKER_DO_NOT_PACK",
    "4242424242424242",
    "ghp_FAKEGITHUBTOKEN000000",
)


def run(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "botmove", *args],
        cwd=cwd or ROOT,
        env=ENV,
        capture_output=True,
        text=True,
        check=False,
    )


def pack_tree(tmp: Path) -> tuple[Path, Path]:
    out = tmp / "scratch"
    shared = run("pack", "--exports", str(EXPORTS), "--selection", str(ROOT / "examples" / "selection-shared.json"), "--out", str(out))
    assert shared.returncode == 0, shared.stderr
    shared_pack = next(out.glob("shared-*"))
    guide = run(
        "pack",
        "--exports",
        str(EXPORTS),
        "--selection",
        str(ROOT / "examples" / "selection-guide.json"),
        "--shared-pack",
        str(shared_pack),
        "--out",
        str(out),
    )
    assert guide.returncode == 0, guide.stderr
    return shared_pack, next(out.glob("guide-*"))


def text_blobs(pack: Path) -> str:
    chunks = []
    for path in pack.rglob("*"):
        if not path.is_file():
            continue
        if path.name.endswith(".tar.zst"):
            raw = subprocess.check_output(["zstd", "-d", "-c", str(path)])
            with tarfile.open(fileobj=__import__("io").BytesIO(raw), mode="r:") as archive:
                for member in archive.getmembers():
                    chunks.append(member.name)
                    extracted = archive.extractfile(member)
                    if extracted:
                        chunks.append(extracted.read().decode("utf-8", errors="replace"))
            continue
        chunks.append(path.read_text(encoding="utf-8", errors="replace"))
    return "\n".join(chunks)


def test_inventory_lists_shared_memory_first(tmp_path: Path):
    out = tmp_path / "inventory.json"
    result = run("inventory", "--exports", str(EXPORTS), "--out", str(out))
    assert result.returncode == 0, result.stderr
    inventory = json.loads(out.read_text(encoding="utf-8"))
    assert inventory["sources"][0]["kind"] == "shared_memory"
    assert inventory["sources"][0]["counts"]["user_profile"] == 7
    assert inventory["sources"][1]["denied_files"] == 13


def test_shared_and_guide_packs(tmp_path: Path):
    shared, guide = pack_tree(tmp_path)
    blob = text_blobs(shared) + text_blobs(guide)
    for marker in MARKERS:
        assert marker not in blob
    assert "Monday morning" in (shared / "memory" / "user_profile.jsonl").read_text(encoding="utf-8")
    assert "Monday morning" not in text_blobs(guide)
    prompt = (shared / "LOAD-PROMPT.md").read_text(encoding="utf-8")
    checklist = (shared / "CHECKLIST.md").read_text(encoding="utf-8")
    assert "once" in prompt.lower()
    assert "before" in prompt.lower()
    assert "guide" in prompt
    assert "before" in checklist.lower()
    guide_prompt = (guide / "LOAD-PROMPT.md").read_text(encoding="utf-8")
    assert "after the shared memory pack" in guide_prompt
    manifest = json.loads((shared / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["schema"] == "botmove.manifest/1"
    assert manifest["bot"]["kind"] == "shared_memory"
    assert manifest["shared_memory"]["load_once"] is True
    assert manifest["shared_memory"]["load_before_bot_packs"] is True
    assert manifest["shared_memory"]["designated_bot"] == "guide"
    for counts in manifest["memory"]["by_type"].values():
        assert equation_errors(counts) == []
    assert manifest["memory"]["by_type"]["user_profile"]["split_in"] == 1
    assert manifest["scrub"]["quarantined_items"] == 1
    assert manifest["scrub"]["findings"] == 1
    parts = []
    for line in (shared / "memory" / "user_profile.jsonl").read_text(encoding="utf-8").splitlines():
        obj = json.loads(line)
        assert len(obj["text"]) <= 450
        if obj.get("part"):
            parts.append(obj)
    parts.sort(key=lambda item: item["part"])
    assert rejoin([item["text"] for item in parts])
    assert len(rejoin([item["text"] for item in parts])) > 450
    guide_manifest = json.loads((guide / "manifest.json").read_text(encoding="utf-8"))
    assert guide_manifest["shared_memory"]["dropped_dup_shared"] == 5
    for counts in guide_manifest["memory"]["by_type"].values():
        assert equation_errors(counts) == []
    assert "r-old-inbox" in (guide / "routines" / "routines.json").read_text(encoding="utf-8")
    assert "previous inbox" not in (guide / "routines" / "routines.json").read_text(encoding="utf-8")
    names = subprocess.check_output(["zstd", "-d", "-c", str(guide / "files" / "files-1.tar.zst")], text=False)
    with tarfile.open(fileobj=__import__("io").BytesIO(names), mode="r:") as archive:
        member_names = archive.getnames()
    assert "notes.txt" in member_names
    assert "draft.txt" in member_names
    for denied in ("token.json", "box-secrets.json", "Cookies", ".env", "id_rsa"):
        assert denied not in " ".join(member_names)
    checked = run("verify", str(shared))
    assert checked.returncode == 0, checked.stdout + checked.stderr
    md5 = subprocess.run(["md5sum", "-c", "MD5SUMS.txt"], cwd=shared, capture_output=True, text=True)
    assert md5.returncode == 0, md5.stdout


def test_approve_records_the_phrase_and_keeps_checksums(tmp_path: Path):
    shared, _guide = pack_tree(tmp_path)
    rejected = run("approve", str(shared), "--text", "yes")
    assert rejected.returncode == 1
    approved = run("approve", str(shared), "--text", "approve load for shared")
    assert approved.returncode == 0, approved.stderr
    checked = run("verify", str(shared))
    assert checked.returncode == 0, checked.stdout + checked.stderr
    gate = json.loads((shared / "manifest.json").read_text(encoding="utf-8"))["owner_gate"]
    assert gate["approval_text"] == "approve load for shared"


def test_guide_without_shared_pack_stops(tmp_path: Path):
    result = run(
        "pack",
        "--exports",
        str(EXPORTS),
        "--selection",
        str(ROOT / "examples" / "selection-guide.json"),
        "--out",
        str(tmp_path),
    )
    assert result.returncode == 1
    assert "shared pack" in result.stderr
    assert "sk-" not in result.stderr


def test_load_report_counts(tmp_path: Path):
    shared, _guide = pack_tree(tmp_path)
    manifest = json.loads((shared / "manifest.json").read_text(encoding="utf-8"))
    report = {
        "before": {memory_type: 0 for memory_type in MEMORY_TYPES},
        "after": {memory_type: manifest["memory"]["by_type"][memory_type]["packed"] for memory_type in MEMORY_TYPES},
        "skipped_existing": {memory_type: 0 for memory_type in MEMORY_TYPES},
    }
    path = tmp_path / "load-report.json"
    path.write_text(json.dumps(report), encoding="utf-8")
    ok = run("verify", str(shared), "--load-report", str(path))
    assert ok.returncode == 0, ok.stdout
    report["after"]["world"] = 99
    path.write_text(json.dumps(report), encoding="utf-8")
    bad = run("verify", str(shared), "--load-report", str(path))
    assert bad.returncode == 1
    assert "world" in bad.stdout


def test_batch_packs_one_at_a_time(tmp_path: Path):
    selections = tmp_path / "selections"
    selections.mkdir()
    for name in ("selection-keeper.json", "selection-guide.json", "selection-shared.json"):
        (selections / name).write_text((ROOT / "examples" / name).read_text(encoding="utf-8"), encoding="utf-8")
    out = tmp_path / "out"
    first = run("pack", "--exports", str(EXPORTS), "--selections", str(selections), "--out", str(out), "--batch-size", "1")
    assert first.returncode == 0, first.stderr
    assert "Next: guide" in first.stdout or "Next: keeper" in first.stdout
    status = json.loads((out / "status.json").read_text(encoding="utf-8"))
    assert status["finished"] == ["shared"]
    second = run("pack", "--exports", str(EXPORTS), "--selections", str(selections), "--out", str(out), "--batch-size", "1")
    assert second.returncode == 0, second.stderr
    status = json.loads((out / "status.json").read_text(encoding="utf-8"))
    assert status["finished"][0] == "shared"
    assert len(status["finished"]) == 2


def test_release_keeps_the_fact_out_of_the_report(tmp_path: Path):
    text = "A draft line says password=hunter2-example and must be held back."
    export = tmp_path / "exports" / "guide"
    export.mkdir(parents=True)
    (export / "bot.json").write_text(
        json.dumps({"kind": "bot", "name": "Guide", "slug": "guide", "title": "Sample"}),
        encoding="utf-8",
    )
    (export / "memory.jsonl").write_text(
        json.dumps({"type": "user_profile", "date": "2026-01-01", "text": text}) + "\n",
        encoding="utf-8",
    )
    selection = json.loads((ROOT / "examples" / "selection-guide.json").read_text(encoding="utf-8"))
    selection["owner_pool"]["drop_bot_copies"] = False
    selection["release_ids"] = [fact_id(text)]
    selection["files"] = {"mode": "skip", "roots": []}
    selection["profile"] = "skip"
    selection["persona"] = "skip"
    selection["skills"] = {"mode": "skip"}
    selection["routines"] = {"mode": "skip", "skip_tied_to_old_inbox": True}
    selection["avatar"] = "skip"
    selection["voice"] = "skip"
    selection_path = tmp_path / "selection.json"
    selection_path.write_text(json.dumps(selection), encoding="utf-8")
    result = run("pack", "--exports", str(tmp_path / "exports"), "--selection", str(selection_path), "--out", str(tmp_path / "out"), "--no-shared-dedupe")
    assert result.returncode == 0, result.stderr
    pack = next((tmp_path / "out").glob("guide-*"))
    assert "hunter2-example" in (pack / "memory" / "user_profile.jsonl").read_text(encoding="utf-8")
    report = (pack / "logs" / "scrub-report.json").read_text(encoding="utf-8")
    assert "hunter2-example" not in report
    assert "hunter2-example" not in (pack / "logs" / "pipeline.log").read_text(encoding="utf-8")
