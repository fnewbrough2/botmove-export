"""0.4.1: persona.md uses an allowlist of sources, and backup/transcript dumps never ship. Synthetic data only."""
from __future__ import annotations

import json
from pathlib import Path

from test_exporter import A1, bot_step, make_world, run, shipped  # noqa: F401  (shared synthetic fixtures)
from bmexport import exporter as ex

T_MARK = "HARBOUR-LANTERN-7731"        # text that lives only in a transcript excerpt
B_MARK = "QUILL-JOURNAL-4410"          # text that lives only in a private backup / journal shard
F_MARK = "THIN-FACT-OSPREY-58"         # text that lives only in thin-facts.md
S_MARK = "STAGED-OLD-PASS1-9902"       # a 0.4.0 pass 1 staged this persona section
BAK_MARK = "BAKFILE-CORMORANT-12"      # text that lives only in .bak files
OK_MARK = "BAKERY-PLAN-OK-31"          # a normal file whose name contains "bak" still ships


def leaky_world(tmp_path: Path) -> dict:
    env = make_world(tmp_path, {
        "voice/.pronunciation.json.bak-2053": '{"note": "' + BAK_MARK + '"}\n',
        "notes/plan.md.bak": "Old plan " + BAK_MARK + "\n",
        "notes/deck.bak.1": "Older plan " + BAK_MARK + "\n",
        "notes/bakery-plan.md": "Contoso bakery pitch plan " + OK_MARK + "\n",
    })
    mig = Path(env["BMX_WORKSPACE"]) / "migration/test"
    (mig / "identity/persona/IDENTITY-NOTES.md").write_text(
        "# Test Bot: identity notes\n\n## Transcript excerpts (SearchTranscripts on agent 0000)\n\n"
        "### Query: \"persona role\" (searched 12 messages)\n- Desmond Quill asked about " + T_MARK + ".\n")
    (mig / "identity/persona/desmond-quill.md").write_text(
        "# Private backup: Desmond Quill\n\n## Memories (own shard, original wording)\n\n### Journal\n"
        "- Alex Blackwood wrote " + B_MARK + " in the journal.\n")
    (mig / "thin-facts.md").write_text("# Thin facts\n- Alex Blackwood likes " + F_MARK + ".\n")
    (mig / "core/notes").mkdir(parents=True)
    (mig / "core/notes/deal-notes.md").write_text(
        "# Deal notes\n\n## Transcript excerpts\n- Alex Blackwood said " + T_MARK + " twice.\n")
    (mig / "core/notes/old-shard.md").write_text(
        "# Notes\n\n## Memories (own shard)\n- Desmond Quill noted " + B_MARK + ".\n")
    return env


def all_text(out: Path) -> str:
    return "\n".join(p.read_text(errors="ignore") for p in shipped(out).values())


def test_persona_and_files_never_carry_transcripts_or_backups(tmp_path):
    env = leaky_world(tmp_path)
    out = tmp_path / "out"
    r1 = run(env, A1, str(out), "--all")
    assert r1.returncode == 2, r1.stdout + r1.stderr
    staged = json.loads((out / "work/test-bot/stage/persona-sections.json").read_text())
    assert staged == []                              # pass 1 no longer reads migration files into the persona
    bot_step(out)
    r2 = run(env, A1, str(out), "--finalize")
    assert r2.returncode == 0, r2.stdout + r2.stderr
    persona = (out / "exports/test-bot/persona.md").read_text()
    assert persona.startswith("# Test Bot")          # still well formed: name, title, description, confirm
    assert "A synthetic bot for tests." in persona and "I sign off as Test Bot." in persona
    for mark in (T_MARK, B_MARK, F_MARK, "Private backup", "Transcript excerpts", "calm and plain-spoken"):
        assert mark not in persona, mark
    text = all_text(out)
    for mark in (T_MARK, B_MARK, F_MARK, BAK_MARK):
        assert mark not in text, mark
    assert OK_MARK in text                           # "bakery" is not a backup
    names = set(shipped(out))
    assert not any(".bak" in n for n in names), [n for n in names if ".bak" in n]
    assert not any("/identity/persona/" in n for n in names)
    exc = (out / "exports/.reports/test-bot/EXCLUDED.tsv").read_text()
    for rel in ("voice/.pronunciation.json.bak-2053", "notes/plan.md.bak", "notes/deck.bak.1"):
        assert f"files/attachments/{rel}\tbackup-file" in exc, rel
    man = (out / "exports/.reports/test-bot/MANIFEST.tsv").read_text()
    assert "identity/persona/IDENTITY-NOTES.md" in man and "not-copied:persona-source-dump" in man
    assert "core/notes/deal-notes.md" in man and "not-copied:transcript-excerpts" in man
    assert "core/notes/old-shard.md" in man and "not-copied:private-backup" in man
    assert not any(r.startswith("persona.md#migration/") for r in man.splitlines())


def test_old_pass1_staged_sections_are_not_shipped(tmp_path):
    env = make_world(tmp_path)
    out = tmp_path / "out"
    assert run(env, A1, str(out), "--all").returncode == 2
    (out / "work/test-bot/stage/persona-sections.json").write_text(json.dumps([
        {"title": "Journal", "text": "### Journal\n" + S_MARK, "source": "migration/test/identity/persona/x.md",
         "kind": "persona"}]))
    bot_step(out)
    assert run(env, A1, str(out), "--finalize").returncode == 0
    assert S_MARK not in (out / "exports/test-bot/persona.md").read_text()
    exc = (out / "exports/.reports/test-bot/EXCLUDED.tsv").read_text()
    assert "persona:migration/test/identity/persona/x.md\tpersona:not-allowlisted" in exc


def test_persona_confirm_is_capped_and_screened(tmp_path):
    env = make_world(tmp_path)
    out = tmp_path / "out"
    assert run(env, A1, str(out), "--all").returncode == 2
    bot_step(out)
    lines = ["# Who I am", "I am Test Bot, a synthetic tester."] + [f"- Rule {i} for Alex Blackwood." for i in range(40)]
    lines += ["# Transcript excerpts", "- Desmond Quill said " + T_MARK + "."]
    (out / "work/test-bot/raw/persona-confirm.md").write_text("\n".join(lines) + "\n")
    assert run(env, A1, str(out), "--finalize").returncode == 0
    persona = (out / "exports/test-bot/persona.md").read_text()
    assert "I am Test Bot, a synthetic tester." in persona and "Rule 27 " in persona
    assert "Rule 28 " not in persona and T_MARK not in persona     # 30 non-blank lines, then held
    exc = (out / "exports/.reports/test-bot/EXCLUDED.tsv").read_text()
    assert "persona:over-line-limit" in exc


def test_dump_and_backup_patterns_do_not_overmatch():
    assert ex.BACKUP_FILE_RX.search(".pronunciation.json.bak-2053")
    assert ex.BACKUP_FILE_RX.search("plan.md.bak") and ex.BACKUP_FILE_RX.search("deck.bak.1")
    assert not ex.BACKUP_FILE_RX.search("bakery-plan.md") and not ex.BACKUP_FILE_RX.search("kebab.md")
    assert ex.dump_content_reason("# Private backup: Desmond Quill\n") == "private-backup"
    assert ex.dump_content_reason("## Transcript excerpts\n") == "transcript-excerpts"
    assert ex.dump_content_reason("# Contoso transcription service pitch\nPlain notes.\n") is None
    assert ex.dump_content_reason("# Backup plan\nRestore the Contoso warehouse nightly.\n") is None
