"""Round 10 (Astrid, 14 Dec 2026): Alex-subject facts still exclude when a bot's full name or slug sits next to an
identity word; team/ file rules match whole names, first-name folders flag; bare persona/canon only flag with a first
name, work personas and the Canon brand are ignored; the possessive rule allows "backstory :"."""
from __future__ import annotations

import pytest
from test_exporter import A1, ex, make_world, run

ROSTER = {
    "desmond-quill": {"full": "Desmond Quill", "first": "Desmond", "last": "Quill"},
    "odette-thornton": {"full": "Odette Thornton", "first": "Odette", "last": "Thornton"},
    "hugo-bradshaw": {"full": "Hugo Bradshaw", "first": "Hugo", "last": "Bradshaw"},
    "polly-fairfax": {"full": "Polly Fairfax", "first": "Polly", "last": "Fairfax"},
    "felix-varga": {"full": "Felix Varga", "first": "Felix", "last": "Varga"},
    "ivor-montegrano": {"full": "Ivor Montegrano", "first": "Ivor", "last": "Montegrano"},
    "tobias-lark": {"full": "Tobias Lark", "first": "Tobias", "last": "Lark"},
    "marina-vane": {"full": "Marina Vane", "first": "Marina", "last": "Vane"},
    "kiran-abbott": {"full": "Kiran Abbott", "first": "Kiran", "last": "Abbott"},
}
ZD = "Build every Contoso deck from the template. "


def decide(text):
    return ex.other_bot_fact(text, "desmond-quill", set(), ROSTER)


@pytest.mark.parametrize("text", [
    "Alex set Hugo Bradshaw's persona canon: grew up in Leeds, plays cricket.",
    "Alex gave Ivor Montegrano's backstory as a former rugby coach from Wellington.",
    "Alex's rule: Polly Fairfax's persona is 38 and from Brisbane.",
    "Alex decided felix-varga's avatar is the October headshot.",
    "Alex wrote Felix Varga's personal notes: refresh the voice sample on Friday.",
    "Alex: Odette Thornton's birthday is 22 August.",
])
def test_r10_alex_subject_with_strong_name_identity_excluded(text):
    assert decide(text)[0] == "exclude", text


@pytest.mark.parametrize("text", [
    "Alex (17 Nov 2026) loved the ZONOS3-Mini voice clone of Kiran's voice and wants it for Kiran's audio.",
    "Alex (17 Nov 2026) loved the ZONOS3-Mini clone of Kiran Abbott's voice and wants it for Kiran's audio.",
])
def test_r10_alex_voice_clone_preference_still_flagged(text):
    dec, _, why = decide(text)
    assert dec == "flag" and why.endswith(":owner-subject"), (text, dec, why)


@pytest.mark.parametrize("text", [
    "Odette's buyer persona for the bank deck covers procurement leads.",
    "Hugo's persona slide in the client deck needs the new logo.",
    "Polly's birthday photos were shot on a Canon camera.",
    "Polly's persona: 38, from Brisbane, sandy ponytail.",
    "Odette Thornton's buyer persona for the bank deck covers procurement leads.",
])
def test_r10_bare_persona_canon_and_work_personas_not_excluded(text):
    assert decide(text)[0] in ("keep", "flag"), text


@pytest.mark.parametrize("text", [
    "Odette persona canon (fictional): born in Sydney.",
    "Polly's avatar was restored on 12 Dec 2026.",
])
def test_r10_bot_only_words_still_exclude_with_first_name(text):
    assert decide(text)[0] == "exclude", text


@pytest.mark.parametrize("text", [
    "Alex: Odette Thornton's backstory : two brothers, grew up in Newcastle.",
    "Odette Thornton's backstory: two brothers, grew up in Newcastle.",
    "Notes on Hugo Bradshaw's persona: calm, dry humour.",
])
def test_r10_possessive_with_colon_excluded(text):
    assert decide(text)[0] == "exclude", text


W = "files/migration/desmond/core/files/workspace/"


@pytest.mark.parametrize("rel", [
    W + "team/tobias-lark/memory-sizing-teradata.xlsx",
    W + "team/tobias-lark/backup-and-dr-plan.md",
    W + "team/marina-vane/personas-for-workshop.pptx",
    W + "team/tobias-lark/backups-review/notes.md",
    W + "team/marina-vane/persona-notes-for-client.md",
])
def test_r10_team_work_files_ship(rel):
    assert ex.other_bot_path(rel, "desmond-quill", ROSTER) is None, rel


@pytest.mark.parametrize("rel", [
    W + "team/tobias-lark/persona.md",
    W + "team/tobias-lark/MEMORY.md",
    W + "team/tobias-lark/memories.jsonl",
    W + "team/tobias-lark/backups/notes.md",
    W + "team/tobias-lark/backup.tar.zst",
    W + "team/tobias-lark/old/tobias-memory-export-2.jsonl",
])
def test_r10_team_bot_files_dropped(rel):
    got = ex.other_bot_path(rel, "desmond-quill", ROSTER)
    assert got and got[0] == "tobias-lark" and not got[1].startswith("flag:"), rel


@pytest.mark.parametrize("rel", [W + "team/hugo/persona.md", W + "team/tobias/MEMORY.md"])
def test_r10_team_first_name_folder_flags(rel):
    got = ex.other_bot_path(rel, "desmond-quill", ROSTER)
    assert got and got[1] == "flag:team-first-name-folder", rel


def test_r10_flagged_path_ships_and_is_recorded(tmp_path):
    att = {"clean.md": ZD + "clean", "team/bot/persona.md": ZD + "first-name folder",
           "team/bot-two/persona.md": ZD + "slug folder"}
    env = make_world(tmp_path, att, second=True)
    out = tmp_path / "out"
    r = run(env, A1, str(out))
    assert r.returncode == 2, r.stdout + r.stderr
    stage = out / "work/test-bot/stage"
    names = {p.relative_to(stage).as_posix() for p in stage.rglob("*") if p.is_file()}
    assert any(n.endswith("team/bot/persona.md") for n in names)
    assert not any(n.endswith("team/bot-two/persona.md") for n in names)
    rows = (out / "work/test-bot/OTHER-BOTS.tsv").read_text().splitlines()
    assert rows[0] == "id\tdecision\towner\treason\tgist"
    assert any(r.endswith("team/bot/persona.md\tkept-flagged\tbot-two\tteam-first-name-folder\tpath")
               or ("team/bot/persona.md" in r and "kept-flagged" in r and r.endswith("\tpath")) for r in rows[1:]), rows
