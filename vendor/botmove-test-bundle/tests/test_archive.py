import json
import os
import stat
import subprocess
import sys
from pathlib import Path

from botmove.archive import archive_pack, compare_trees
from botmove.config import load_config
from botmove.errors import BotmoveError
from botmove.jsonutil import read_json
from botmove.pack import build_pack
from botmove.selection import validate_selection
from botmove.storage import Destination, open_backend, parse_destination, register_backend

ROOT = Path(__file__).resolve().parents[1]
EXPORTS = ROOT / "examples" / "synthetic"
ENV = {**os.environ, "PYTHONPATH": str(ROOT / "src")}


def make_pack(tmp: Path) -> Path:
    selection = validate_selection(read_json(ROOT / "examples" / "selection-shared.json"))
    out = tmp / "shared-pack"
    build_pack(EXPORTS / "shared", selection, out, designated_bot="guide")
    return out


def test_destination_parser():
    assert parse_destination("/tmp/archive").kind == "local"
    assert parse_destination("./archive").kind == "local"
    assert parse_destination("local:/tmp/archive").kind == "local"
    assert parse_destination("C:/drive/botmove").kind == "local"
    assert parse_destination("s3:bucket/botmove").kind == "rclone"
    assert parse_destination("b2:bucket/botmove").kind == "rclone"
    assert parse_destination("rclone:gdrive:Botmove").dest == "gdrive:Botmove"
    assert parse_destination(":local:/tmp/botmove").kind == "rclone"


def test_example_config_has_encryption_off_and_no_secrets():
    config = load_config(ROOT / "botmove.example.toml")
    assert config.encrypt == "off"
    assert config.destinations == ["./archive"]
    text = (ROOT / "botmove.example.toml").read_text(encoding="utf-8")
    assert "AGE-SECRET-KEY" not in text
    assert "PRIVATE KEY" not in text


def test_config_rejects_credentials(tmp_path: Path):
    path = tmp_path / "botmove.toml"
    path.write_text('password = "hunter2-example"\n', encoding="utf-8")
    try:
        load_config(path)
    except BotmoveError as exc:
        assert "password" in str(exc)
    else:
        raise AssertionError("config with a password key was accepted")


def test_local_archive_readback_and_tamper(tmp_path: Path):
    pack = make_pack(tmp_path)
    dest = tmp_path / "disk"
    report = archive_pack(pack, [str(dest)])
    assert report["ok"] is True
    assert report["encrypt"] == "off"
    assert all(row["ok"] for row in report["destinations"][0]["files"])
    assert not (dest / pack.name / f"{pack.name}.tar.age").exists()
    target = dest / pack.name / "memory" / "world.jsonl"
    target.write_text(target.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    again = archive_pack(pack, [str(dest / pack.name)], check_only=True)
    assert again["ok"] is False
    failed = [row for row in again["destinations"][0]["files"] if not row["ok"]]
    assert any(row["path"] == "memory/world.jsonl" for row in failed)
    rendered = json.dumps(again)
    assert "Monday morning" not in rendered


def test_two_destinations_and_refuse_overwrite(tmp_path: Path):
    pack = make_pack(tmp_path)
    local = tmp_path / "local"
    other = tmp_path / "other"
    report = archive_pack(pack, [str(local), f":local:{other}"])
    assert report["ok"] is True
    assert {item["kind"] for item in report["destinations"]} == {"local", "rclone"}
    busy = local / pack.name
    (busy / "keep.txt").write_text("already\n", encoding="utf-8")
    fresh = tmp_path / "fresh"
    try:
        archive_pack(pack, [str(local), str(fresh)])
    except BotmoveError as exc:
        assert "already" in str(exc).lower() or "files" in str(exc).lower()
    else:
        raise AssertionError("overwrite was allowed")
    assert not fresh.exists() or not any(fresh.rglob("*"))


def test_real_rclone_local_remote(tmp_path: Path):
    pack = make_pack(tmp_path)
    remote = tmp_path / "remote"
    report = archive_pack(pack, [f":local:{remote}"])
    assert report["ok"] is True, report
    assert (remote / pack.name / "MD5SUMS.txt").is_file()


def test_rclone_failure_does_not_print_the_token(tmp_path: Path):
    pack = make_pack(tmp_path)
    stub_dir = tmp_path / "bin"
    stub_dir.mkdir()
    stub = stub_dir / "rclone"
    stub.write_text(
        "#!/usr/bin/env python3\n"
        "import sys\n"
        "print('upload failed token=SUPERSECRET99', file=sys.stderr)\n"
        "sys.exit(1)\n",
        encoding="utf-8",
    )
    stub.chmod(stub.stat().st_mode | stat.S_IEXEC)
    env = {**os.environ, "PATH": str(stub_dir) + os.pathsep + os.environ["PATH"]}
    proc = subprocess.run(
        [sys.executable, "-m", "botmove", "archive", str(pack), "--dest", "stub:bucket/pack"],
        cwd=ROOT,
        env={**env, "PYTHONPATH": str(ROOT / "src")},
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 1
    combined = proc.stdout + proc.stderr
    assert "SUPERSECRET99" not in combined
    assert "FAIL" in combined or "failed" in combined.lower()


def test_age_round_trip_hides_plaintext(tmp_path: Path):
    pack = make_pack(tmp_path)
    identity = tmp_path / "identity.txt"
    subprocess.run(["age-keygen", "-o", str(identity)], check=True, capture_output=True, text=True)
    recipient = ""
    for line in identity.read_text(encoding="utf-8").splitlines():
        if "public key:" in line:
            recipient = line.split("public key:", 1)[1].strip()
    assert recipient.startswith("age1")
    dest = tmp_path / "encrypted"
    report = archive_pack(
        pack,
        [str(dest)],
        encrypt="age",
        age_recipient=recipient,
        age_identity=str(identity),
    )
    assert report["ok"] is True, report
    cipher = dest / pack.name / f"{pack.name}.tar.age"
    assert cipher.is_file()
    blob = cipher.read_bytes()
    assert b"Monday morning" not in blob
    assert b"AGE-SECRET-KEY" not in blob
    secret = identity.read_text(encoding="utf-8")
    assert "AGE-SECRET-KEY" not in json.dumps(report)
    assert secret.splitlines()[-1] not in json.dumps(report)
    again = archive_pack(
        pack,
        [str(dest / pack.name)],
        encrypt="age",
        age_recipient=recipient,
        age_identity=str(identity),
        check_only=True,
    )
    assert again["ok"] is True, again
    cipher.write_bytes(cipher.read_bytes() + b"x")
    tampered = archive_pack(
        pack,
        [str(dest / pack.name)],
        encrypt="age",
        age_recipient=recipient,
        age_identity=str(identity),
        check_only=True,
    )
    assert tampered["ok"] is False


def test_rclone_crypt_rejects_a_plain_folder(tmp_path: Path):
    pack = make_pack(tmp_path)
    try:
        archive_pack(pack, [str(tmp_path / "plain")], encrypt="rclone-crypt")
    except BotmoveError as exc:
        assert "crypt" in str(exc).lower()
    else:
        raise AssertionError("a local folder was accepted for rclone-crypt")


def test_memory_backend_interface(tmp_path: Path):
    class MemoryBackend:
        kind = "memory"

        def __init__(self) -> None:
            self.boxes: dict[str, dict[str, bytes]] = {}

        def nonempty(self, dest: str) -> bool:
            return bool(self.boxes.get(dest))

        def put_tree(self, source: Path, dest: str) -> None:
            files = {}
            for path in source.rglob("*"):
                if path.is_file():
                    files[path.relative_to(source).as_posix()] = path.read_bytes()
            self.boxes[dest] = files

        def get_tree(self, dest: str, target: Path) -> None:
            for rel, data in self.boxes[dest].items():
                path = target / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)

    register_backend("memory", MemoryBackend)
    backend = open_backend("memory")
    pack = make_pack(tmp_path)
    backend.put_tree(pack, "box")
    backend.boxes["box"]["memory/world.jsonl"] = b"tampered\n"
    restored = tmp_path / "restored"
    backend.get_tree("box", restored)
    rows = compare_trees(pack, restored)
    assert any(row["path"] == "memory/world.jsonl" and row["ok"] is False for row in rows)
    assert isinstance(Destination("memory", "box", "memory:box"), Destination)
