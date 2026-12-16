"""Command line for inventory, pack, verify, and archive."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from botmove import __version__
from botmove.archive import archive_pack, format_report
from botmove.checksums import write_md5sums
from botmove.config import load_config
from botmove.errors import BotmoveError
from botmove.inventory import build_inventory
from botmove.jsonutil import dumps, read_json, write_json
from botmove.pack import build_pack, fresh_dir
from botmove.scrub import scan_reasons
from botmove.selection import validate_selection
from botmove.verify import render_verification, verify_pack


def _config(args: argparse.Namespace):
    return load_config(Path(args.config) if args.config else None)


def _print_pack(manifest: dict, folder: Path) -> None:
    memory = manifest["memory"]
    quarantined = sum(counts["quarantined"] for counts in memory["by_type"].values())
    split_in = sum(counts["split_in"] for counts in memory["by_type"].values())
    shared = manifest.get("shared_memory") or {}
    print(f"packed {manifest['pack_id']} -> {folder}")
    print(f"  memories packed: {memory['total_packed']}")
    if split_in:
        print(f"  split: {split_in} long facts")
    if quarantined:
        print(f"  held back for review: {quarantined} (values not shown)")
    if shared.get("role") == "account_pool":
        bot = shared.get("designated_bot") or "(unset)"
        print(f"  shared pack: load once with {bot}, before any bot pack")
    elif shared.get("role") == "deduped_against_pack":
        print(f"  dropped shared copies: {shared.get('dropped_dup_shared', 0)} (against {shared.get('shared_pack_id')})")


def cmd_inventory(args: argparse.Namespace) -> int:
    config = _config(args)
    exports = Path(args.exports or config.exports)
    inventory = build_inventory(exports)
    text = dumps(inventory)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"wrote {args.out} ({len(inventory['sources'])} sources)")
    else:
        sys.stdout.write(text)
    return 0


def _pack_one(exports: Path, selection: dict, out: Path, shared_pack: Path | None, designated: str) -> Path:
    folder = fresh_dir(out, selection["bot"])
    manifest = build_pack(
        exports / selection["bot"],
        selection,
        folder,
        shared_pack=shared_pack,
        designated_bot=designated,
    )
    _print_pack(manifest, folder)
    return folder


def cmd_pack(args: argparse.Namespace) -> int:
    config = _config(args)
    exports = Path(args.exports or config.exports)
    out = Path(args.out or config.scratch)
    designated = config.designated_bot
    if args.selection:
        selection = validate_selection(read_json(Path(args.selection)))
        if args.no_shared_dedupe:
            selection["owner_pool"]["drop_bot_copies"] = False
        shared = Path(args.shared_pack) if args.shared_pack else None
        _pack_one(exports, selection, out, shared, designated)
        return 0
    if not args.selections:
        raise BotmoveError("pass --selection or --selections")
    return _pack_batch(exports, Path(args.selections), out, args.batch_size or config.batch_size, designated)


def _pack_batch(exports: Path, selections_dir: Path, out: Path, batch_size: int, designated: str) -> int:
    if not 1 <= batch_size <= 3:
        raise BotmoveError("batch size must be from 1 to 3")
    files = sorted(path for path in selections_dir.glob("*.json") if path.is_file())
    if not files:
        raise BotmoveError(f"no selection files in {selections_dir.name}")
    selections = [validate_selection(read_json(path)) for path in files]
    selections.sort(key=lambda item: (item["source_kind"] != "shared_memory", item["bot"]))
    out.mkdir(parents=True, exist_ok=True)
    status_path = out / "status.json"
    if status_path.exists():
        status = read_json(status_path)
    else:
        status = {
            "schema": "botmove.status/1",
            "batch_size": batch_size,
            "order": [item["bot"] for item in selections],
            "finished": [],
            "packs": {},
            "next": selections[0]["bot"],
        }
    finished = list(status.get("finished") or [])
    pending = [item for item in selections if item["bot"] not in finished]
    if not pending:
        print("nothing left to pack")
        return 0
    shared_path = status.get("packs", {}).get("shared")
    shared_pack = Path(shared_path) if shared_path else None
    ran = 0
    for selection in pending:
        if ran >= batch_size:
            break
        use_shared = shared_pack if selection["source_kind"] == "bot" and selection["owner_pool"]["drop_bot_copies"] else None
        folder = _pack_one(exports, selection, out, use_shared, designated)
        report = verify_pack(folder)
        if not report["ok"]:
            raise BotmoveError("verify failed for " + folder.name + ": " + "; ".join(report["errors"]))
        finished.append(selection["bot"])
        status.setdefault("packs", {})[selection["bot"]] = str(folder)
        if selection["source_kind"] == "shared_memory":
            shared_pack = folder
        ran += 1
    remaining = [item["bot"] for item in selections if item["bot"] not in finished]
    status["finished"] = finished
    status["batch_size"] = batch_size
    status["next"] = remaining[0] if remaining else None
    write_json(status_path, status)
    if remaining:
        print(f"packed {ran}. Next: {remaining[0]}. Run the same command to continue.")
    else:
        print(f"packed {ran}. Batch complete.")
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    pack = Path(args.pack)
    load_report = read_json(Path(args.load_report)) if args.load_report else None
    after = Path(args.after) if args.after else None
    report = verify_pack(pack, load_report, after)
    text = render_verification(report)
    if args.report:
        Path(args.report).write_text(text, encoding="utf-8")
    else:
        Path(str(pack) + "-verification.md").write_text(text, encoding="utf-8")
    sys.stdout.write(text)
    return 0 if report["ok"] else 1


def cmd_archive(args: argparse.Namespace) -> int:
    config = _config(args)
    pack = Path(args.pack)
    dests = list(args.dest or [])
    if not dests and (pack / "selection.json").is_file():
        dests = list(read_json(pack / "selection.json").get("destinations") or [])
    if not dests:
        dests = list(config.destinations)
    encrypt = args.encrypt if args.encrypt is not None else config.encrypt
    report = archive_pack(
        pack,
        dests,
        encrypt=encrypt,
        age_recipient=args.age_recipient or config.age_recipient,
        age_identity=args.age_identity or config.age_identity,
        check_only=args.check_only,
    )
    text = format_report(report)
    sys.stdout.write(text)
    report_path = Path(args.report) if args.report else Path(str(pack) + "-archive-report.json")
    write_json(report_path, report)
    return 0 if report["ok"] else 1


def cmd_approve(args: argparse.Namespace) -> int:
    pack = Path(args.pack)
    manifest_path = pack / "manifest.json"
    if not manifest_path.is_file():
        raise BotmoveError(f"{pack.name} is not a pack")
    manifest = read_json(manifest_path)
    slug = manifest["bot"]["slug"]
    phrase = f"approve load for {slug}"
    if phrase not in args.text:
        raise BotmoveError(f"approval text must include '{phrase}'")
    if scan_reasons(args.text):
        raise BotmoveError("approval text looks like a secret and was not recorded")
    config = _config(args)
    manifest["owner_gate"] = {
        "required": True,
        "approved_by": config.owner_label,
        "approved_at": manifest.get("created"),
        "approval_text": args.text,
    }
    from datetime import datetime, timezone

    manifest["owner_gate"]["approved_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    write_json(manifest_path, manifest)
    write_md5sums(pack)
    print(f"recorded approval for {slug}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="botmove",
        description="Prepare, check, and archive a move of assistant memories and files.",
    )
    parser.add_argument("--version", action="version", version=f"botmove {__version__}")
    parser.add_argument("--config", help="path to botmove.toml (default: ./botmove.toml if it exists)")
    sub = parser.add_subparsers(dest="command", required=True)

    inventory = sub.add_parser("inventory", help="count an export folder into inventory JSON")
    inventory.add_argument("--exports", help="folder of bot exports (default from config)")
    inventory.add_argument("--out", help="where to write the inventory JSON")
    inventory.set_defaults(func=cmd_inventory)

    pack = sub.add_parser("pack", help="scrub, dedupe, split, and write a pack")
    pack.add_argument("--exports", help="folder of bot exports")
    pack.add_argument("--selection", help="one selection JSON file")
    pack.add_argument("--selections", help="folder of selection JSON files, packed a few at a time")
    pack.add_argument("--shared-pack", help="shared memory pack to dedupe a bot against")
    pack.add_argument("--no-shared-dedupe", action="store_true", help="keep per-bot copies of shared facts")
    pack.add_argument("--out", help="folder that will contain the new pack")
    pack.add_argument("--batch-size", type=int, help="how many sources to pack this run (1 to 3)")
    pack.set_defaults(func=cmd_pack)

    verify = sub.add_parser("verify", help="check checksums, counts, and an optional load report")
    verify.add_argument("pack")
    verify.add_argument("--load-report", help="JSON with before, after, and skipped_existing counts")
    verify.add_argument("--after", help="JSONL the target bot wrote after loading")
    verify.add_argument("--report", help="where to write the verification note")
    verify.set_defaults(func=cmd_verify)

    archive = sub.add_parser("archive", help="copy a pack to local folders or rclone remotes and read it back")
    archive.add_argument("pack")
    archive.add_argument("--dest", action="append", help="local path or rclone remote:path (repeatable)")
    archive.add_argument("--encrypt", choices=["off", "age", "rclone-crypt"], help="default is off, or the config value")
    archive.add_argument("--age-recipient", help="public age1 recipient")
    archive.add_argument("--age-identity", help="path to your age identity file")
    archive.add_argument("--check-only", action="store_true", help="read the destination back and check MD5SUMS")
    archive.add_argument("--report", help="where to write the archive report JSON")
    archive.set_defaults(func=cmd_archive)

    approve = sub.add_parser("approve", help="record the owner's typed approval on a pack")
    approve.add_argument("pack")
    approve.add_argument("--text", required=True, help="must include: approve load for <slug>")
    approve.set_defaults(func=cmd_approve)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except BotmoveError as exc:
        print(f"botmove: {exc}", file=sys.stderr)
        return 1
    except json.JSONDecodeError:
        print("botmove: a JSON file could not be read", file=sys.stderr)
        return 1
    except BrokenPipeError:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
