"""Round 9 (Astrid, 14 Dec 2026): the other-bot rule over-blocked. A first name alone only flags; exclusion needs the
full name or slug, or a bot-only word; team/ folders drop only persona, memory or backup files and never by first
name; "<bot>'s memory" counts as own memory; facts whose subject is Alex are flagged, never excluded."""
from __future__ import annotations

import shutil
import subprocess

import pytest
from test_exporter import ex

ROSTER = {
    "desmond-quill": {"full": "Desmond Quill", "first": "Desmond", "last": "Quill"},
    "odette-thornton": {"full": "Odette Thornton", "first": "Odette", "last": "Thornton"},
    "hugo-bradshaw": {"full": "Hugo Bradshaw", "first": "Hugo", "last": "Bradshaw"},
    "polly-fairfax": {"full": "Polly Fairfax", "first": "Polly", "last": "Fairfax"},
    "felix-varga": {"full": "Felix Varga", "first": "Felix", "last": "Varga"},
    "tobias-lark": {"full": "Tobias Lark", "first": "Tobias", "last": "Lark"},
    "iris-coyle": {"full": "Iris Coyle", "first": "Iris", "last": "Price"},
    "kiran-abbott": {"full": "Kiran Abbott", "first": "Kiran", "last": "Abbott"},
    "greta-navas": {"full": "Greta Navas", "first": "Greta", "last": "Navas"},
}


def decide(text, circle=frozenset()):
    return ex.other_bot_fact(text, "desmond-quill", set(circle), ROSTER)


ASTRID = [
    "Odette's birthday is in March; she runs procurement at the bank.",
    "Hugo's voice is great on customer calls, so he takes the opening pitch.",
    "Polly grew up in Perth and now runs the client's data team.",
]


@pytest.mark.parametrize("circle", [frozenset(), frozenset({"odette-thornton", "hugo-bradshaw", "polly-fairfax"})])
@pytest.mark.parametrize("text", ASTRID)
def test_r9_first_name_only_never_excluded(text, circle):
    assert decide(text, circle)[0] in ("keep", "flag"), text


@pytest.mark.parametrize("text, owner", [
    ("Greta's profile picture was set on 12 Dec 2026 from the restore pack.", "greta-navas"),
    ("Odette persona canon (fictional): born in Sydney.", "odette-thornton"),
    ("Hugo's voice clone uses the en-GB sample from November.", "hugo-bradshaw"),
    ("Backstory (Felix): two older sisters.", "felix-varga"),
])
def test_r9_first_name_with_bot_only_word_still_excluded(text, owner):
    assert decide(text)[:2] == ("exclude", owner), text


@pytest.mark.parametrize("text", [
    "Polly Fairfax grew up in Perth and runs a book club.",
    "I am felix-varga; I keep the demo notes.",
    "Hugo Bradshaw's birthday is 3 March.",
])
def test_r9_full_name_or_slug_still_excludes(text):
    assert decide(text)[0] == "exclude", text


@pytest.mark.parametrize("text, want", [
    ("Reminder from Felix's memory: refresh the deck before Friday.", "flag"),
    ("Reminder from Felix Varga's memory: refresh the deck before Friday.", "exclude"),
    ("Reminder from felix-varga's memories: refresh the deck before Friday.", "exclude"),
    ("Alex's memory of the Brisbane trip is a good one.", "keep"),
])
def test_r9_possessive_memory_is_own_memory(text, want):
    assert decide(text)[0] == want, text


def test_r9_alex_voice_clone_preference_flagged():
    text = ("Alex (17 Nov 2026) loved the ZONOS3-Mini clone of Kiran Abbott's voice and wants it used for Kiran's audio, "
            "with the edge-tts voice as the fallback.")
    dec, owner, why = decide(text)
    assert dec == "flag" and owner == "kiran-abbott" and why.endswith(":owner-subject"), (dec, owner, why)


@pytest.mark.parametrize("rel", [
    "files/migration/desmond/core/files/workspace/team/tobias-lark/tco-workbook-v7.xlsx",
    "files/migration/desmond/core/files/workspace/team/hugo/handover.md",
    "files/migration/desmond/core/files/workspace/team/iris/client-cfo-notes.md",
    "files/migration/desmond/core/files/workspace/team/tobias_lark/persona-v2.md",
    "files/migration/desmond/core/files/workspace/team/tobias-lark/backup-2026-12-01.md",
    "files/migration/desmond/core/files/workspace/team/tobias-lark/notes/meeting-memo.md",
])
def test_r9_team_work_files_ship(rel):
    assert ex.other_bot_path(rel, "desmond-quill", ROSTER) is None, rel


@pytest.mark.parametrize("rel", [
    "files/migration/desmond/core/files/workspace/team/tobias-lark/persona.md",
    "files/migration/desmond/core/files/workspace/team/tobias-lark/MEMORY.md",
    "files/migration/desmond/core/files/workspace/team/tobias_lark/persona.md",
    "files/migration/desmond/core/files/workspace/team/tobias-lark/export/tobias-memory-export.jsonl",
    "files/migration/desmond/core/files/workspace/team/tobias-lark/backup/notes.md",
    "files/migration/desmond/core/files/workspace/team/tobias-lark/backups.zip",
])
def test_r9_team_persona_memory_backup_dropped(rel):
    got = ex.other_bot_path(rel, "desmond-quill", ROSTER)
    assert got and got[0] == "tobias-lark" and got[1] in ("team-folder-of-other-bot", "memory-export-of-other-bot"), rel


@pytest.mark.skipif(shutil.which("zstd") is None, reason="zstd CLI not installed")
def test_r9_zstd_returns_bytearray_and_still_scans(tmp_path):
    import io
    import tarfile
    b = io.BytesIO()
    with tarfile.open(fileobj=b, mode="w") as tf:
        data = b"Build every Contoso deck from the template.\n"
        info = tarfile.TarInfo("notes.md"); info.size = len(data); tf.addfile(info, io.BytesIO(data))
    blob = subprocess.run(["zstd", "-c", "-q"], input=b.getvalue(), capture_output=True, check=True).stdout
    out = ex.zstd_decompress_limited(blob)
    assert isinstance(out, bytearray) and bytes(out) == b.getvalue()
    p = tmp_path / "files-1.tar.zst"; p.write_bytes(blob)
    assert ex.scan_path(p) == []
