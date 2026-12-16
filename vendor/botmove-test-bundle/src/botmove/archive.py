"""Copy a pack to one or more destinations and read it back.

Destinations are local folders or rclone remotes. Encryption is off unless
the user asks for age or an rclone crypt remote.
"""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

from botmove.checksums import list_files, md5_file, parse_md5sums
from botmove.errors import BotmoveError
from botmove.scrub import redact_text
from botmove.storage import Destination, open_backend, parse_destination, place


def _display(dest: str) -> str:
    return dest.split("?", 1)[0]


def compare_trees(expected: Path, actual: Path) -> list[dict]:
    """Hash ``actual`` and compare it with the checksums stored in ``expected``."""
    sums_path = expected / "MD5SUMS.txt"
    if not sums_path.is_file():
        raise BotmoveError("pack has no MD5SUMS.txt")
    expected_sums = parse_md5sums(sums_path.read_text(encoding="utf-8"))
    results: list[dict] = []
    seen = set()
    for rel, digest in expected_sums:
        seen.add(rel)
        path = actual / rel
        if not path.is_file():
            results.append({"path": rel, "ok": False, "detail": "missing"})
            continue
        got = md5_file(path)
        results.append(
            {"path": rel, "ok": got == digest, "detail": "match" if got == digest else "md5 mismatch"}
        )
    sums = actual / "MD5SUMS.txt"
    expected_digest = md5_file(sums_path)
    if not sums.is_file():
        results.append({"path": "MD5SUMS.txt", "ok": False, "detail": "missing"})
    else:
        got = md5_file(sums)
        results.append(
            {
                "path": "MD5SUMS.txt",
                "ok": got == expected_digest,
                "detail": "match" if got == expected_digest else "md5 mismatch",
            }
        )
    if actual.is_dir():
        for path in list_files(actual):
            rel = path.relative_to(actual).as_posix()
            if rel not in seen and rel != "MD5SUMS.txt":
                results.append({"path": rel, "ok": False, "detail": "unexpected file"})
    return results


def _age_encrypt(pack: Path, work: Path, recipient: str) -> Path:
    if "PRIVATE" in recipient or "SECRET" in recipient or not recipient.startswith("age1"):
        raise BotmoveError("age_recipient must be a public age1 key, not an identity")
    if shutil.which("age") is None:
        raise BotmoveError("age is not installed. Encryption was requested and is not optional for this run.")
    tar_path = work / f"{pack.name}.tar"
    with tarfile.open(tar_path, "w") as archive:
        for path in list_files(pack):
            archive.add(path, arcname=path.relative_to(pack).as_posix())
    cipher = work / f"{pack.name}.tar.age"
    proc = subprocess.run(
        ["age", "-r", recipient, "-o", str(cipher), str(tar_path)],
        check=False,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        message, _reasons = redact_text(proc.stderr or "age failed")
        raise BotmoveError(f"age encryption failed: {message}")
    digest = hashlib.md5(cipher.read_bytes()).hexdigest()
    (work / f"{pack.name}.tar.age.md5").write_text(f"{digest}  {cipher.name}\n", encoding="utf-8")
    payload = work / "payload"
    payload.mkdir()
    shutil.copy2(cipher, payload / cipher.name)
    shutil.copy2(work / f"{pack.name}.tar.age.md5", payload / f"{pack.name}.tar.age.md5")
    return payload


def _age_restore(downloaded: Path, pack_name: str, identity: Path, restore_to: Path) -> list[dict]:
    cipher = downloaded / f"{pack_name}.tar.age"
    digest_file = downloaded / f"{pack_name}.tar.age.md5"
    results = []
    if not cipher.is_file() or not digest_file.is_file():
        return [{"path": f"{pack_name}.tar.age", "ok": False, "detail": "missing"}]
    expected = digest_file.read_text(encoding="utf-8").split()[0]
    got = md5_file(cipher)
    cipher_ok = got == expected
    results.append(
        {
            "path": cipher.name,
            "ok": cipher_ok,
            "detail": "match" if cipher_ok else "md5 mismatch",
        }
    )
    if not cipher_ok:
        return results
    if not identity.is_file():
        raise BotmoveError("age identity file was not found. Botmove does not store the identity itself.")
    tar_path = restore_to.parent / f"{pack_name}.restored.tar"
    proc = subprocess.run(
        ["age", "-d", "-i", str(identity), "-o", str(tar_path), str(cipher)],
        check=False,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        message, _reasons = redact_text(proc.stderr or "age decrypt failed")
        raise BotmoveError(f"could not decrypt the archive that was read back: {message}")
    restore_to.mkdir(parents=True, exist_ok=True)
    with tarfile.open(tar_path, "r:") as archive:
        archive.extractall(restore_to, filter="data")
    return results


def archive_pack(
    pack: Path,
    destinations: list[str],
    *,
    encrypt: str = "off",
    age_recipient: str = "",
    age_identity: str = "",
    check_only: bool = False,
) -> dict:
    if encrypt not in {"off", "age", "rclone-crypt"}:
        raise BotmoveError("encrypt must be off, age, or rclone-crypt")
    if not destinations:
        raise BotmoveError("no archive destination. Set archive.destinations or pass --dest.")
    if not (pack / "MD5SUMS.txt").is_file():
        raise BotmoveError(f"{pack.name} has no MD5SUMS.txt")
    pack_name = pack.name
    parsed = [place(parse_destination(item), pack_name) for item in destinations]
    if encrypt == "rclone-crypt" and any(item.kind != "rclone" for item in parsed):
        raise BotmoveError(
            "rclone-crypt mode only copies to an rclone destination. "
            "That destination must be a crypt remote you configured in rclone."
        )
    if encrypt == "age" and (not age_recipient or not age_identity):
        raise BotmoveError(
            "age encryption needs a public age_recipient and a path to your age identity. "
            "Do not put the identity's contents in the config."
        )
    identity = Path(age_identity).expanduser() if age_identity else None
    if encrypt == "age" and (identity is None or not identity.is_file()):
        raise BotmoveError("age identity file was not found. Botmove does not store the identity itself.")

    if not check_only:
        busy = [item.dest for item in parsed if open_backend(item.kind).nonempty(item.dest)]
        if busy:
            raise BotmoveError(
                "destination already has files, so nothing was copied: " + ", ".join(_display(item) for item in busy)
            )

    work = Path(tempfile.mkdtemp(prefix="botmove-archive-"))
    try:
        payload = pack
        if encrypt == "age" and not check_only:
            payload = _age_encrypt(pack, work, age_recipient)
        elif encrypt == "age" and check_only:
            payload = pack
        reports = []
        for index, item in enumerate(parsed):
            reports.append(
                _one_destination(
                    pack,
                    payload,
                    item,
                    encrypt=encrypt,
                    identity=identity,
                    check_only=check_only,
                    work=work,
                    index=index,
                )
            )
    finally:
        shutil.rmtree(work, ignore_errors=True)
    ok = all(item["ok"] for item in reports)
    return {
        "schema": "botmove.archive-report/1",
        "pack_id": pack_name,
        "encrypt": encrypt,
        "ok": ok,
        "note": _encrypt_note(encrypt),
        "destinations": reports,
    }


def _encrypt_note(encrypt: str) -> str:
    if encrypt == "rclone-crypt":
        return (
            "rclone-crypt does not encrypt by itself. "
            "The destination must be a crypt remote from your rclone config."
        )
    if encrypt == "age":
        return "The uploaded archive is an age-encrypted tar. Read-back decrypts it, then checks MD5SUMS."
    return "Encryption is off."


def _one_destination(
    pack: Path,
    payload: Path,
    item: Destination,
    *,
    encrypt: str,
    identity: Path | None,
    check_only: bool,
    work: Path,
    index: int,
) -> dict:
    backend = open_backend(item.kind)
    label = _display(item.dest)
    try:
        if not check_only:
            backend.put_tree(payload, item.dest)
        downloaded = work / f"read-{index}"
        if downloaded.exists():
            shutil.rmtree(downloaded)
        backend.get_tree(item.dest, downloaded)
        if encrypt == "age":
            restored = work / f"plain-{index}"
            cipher_results = _age_restore(downloaded, pack.name, identity or Path(), restored)
            file_results = compare_trees(pack, restored)
            files = cipher_results + file_results
        else:
            files = compare_trees(pack, downloaded)
    except BotmoveError as exc:
        return {"dest": label, "kind": item.kind, "ok": False, "detail": str(exc), "files": []}
    failed = [row for row in files if not row["ok"]]
    return {
        "dest": label,
        "kind": item.kind,
        "ok": not failed,
        "files": files,
        "passed": len(files) - len(failed),
        "failed": len(failed),
    }


def format_report(report: dict) -> str:
    lines = []
    if report.get("note"):
        lines.append(report["note"])
    for dest in report["destinations"]:
        state = "ok" if dest["ok"] else "FAILED"
        lines.append(f"{state}  {dest['kind']}  {dest['dest']}")
        if dest.get("detail") and not dest["files"]:
            lines.append(f"  FAIL  {dest['detail']}")
        for row in dest.get("files", []):
            mark = "PASS" if row["ok"] else "FAIL"
            lines.append(f"  {mark}  {row['path']}  {row['detail']}")
        if dest.get("files"):
            lines.append(f"  {dest.get('passed', 0)} passed, {dest.get('failed', 0)} failed")
    if not report["ok"]:
        lines.append("archive failed: a checksum did not match")
    return "\n".join(lines) + "\n"

