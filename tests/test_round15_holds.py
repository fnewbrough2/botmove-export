"""0.4.2: backup folders, superseded identity files, and visible pass-1 holds. Synthetic data only."""
from __future__ import annotations

from pathlib import Path

from test_exporter import A1, bot_step, run, shipped  # noqa: F401
from test_round14_persona_allowlist import leaky_world
from bmexport import exporter as ex

SUPERSEDED = ["identity/IDENTITY-CHECKLIST.md", "identity/settings/SETTINGS.md", "identity/profile/profile.json",
              "identity/profile/settings.json", "identity/voice/VOICE-CONFIG.md", "identity/EMAIL-IDENTITY.md",
              "identity/PAGES.md", "identity/voice/team-voices/voice-map.md", "avatar-voice/voice-map.md"]


def world(tmp_path: Path) -> dict:
    env = leaky_world(tmp_path)
    mig = Path(env["BMX_WORKSPACE"]) / "migration/test"
    for rel in SUPERSEDED:
        (mig / rel).parent.mkdir(parents=True, exist_ok=True)
        (mig / rel).write_text('{"note": "Alex Blackwood setup copy"}\n' if rel.endswith(".json") else
                               "# Setup copy\nAlex Blackwood's identity setup notes.\n")
    (mig / "identity/other/cert01").mkdir(parents=True)
    (mig / "identity/other/cert01/exam-plan.md").write_text("# Exam plan\nStudy the Contoso modules. CERT-KEEP-77\n")
    ops = mig / "core/files/workspace/team/ops"
    for rel in ("pre-update-backup/tmp-files/a.md", "Backups/b.md", "old-backup/c.md", "backup_2026/d.md",
                "backup/e.md"):
        (ops / rel).parent.mkdir(parents=True, exist_ok=True)
        (ops / rel).write_text("Desmond Quill backup copy BACKUP-DIR-55\n")
    (ops / "backup-strategy.md").write_text("# Backup strategy\nNightly Contoso snapshots. STRATEGY-KEEP-21\n")
    return env


def test_holds_are_visible_and_superseded_identity_is_held(tmp_path):
    env = world(tmp_path)
    out = tmp_path / "out"
    r1 = run(env, A1, str(out), "--all")
    assert r1.returncode == 2, r1.stdout + r1.stderr
    held = next(ln for ln in r1.stdout.splitlines() if "held by rule:" in ln)
    for rule in ("persona-source-dump=", "private-backup=", "transcript-excerpts=", "backup-file=",
                 f"identity:superseded={len(SUPERSEDED)}"):
        assert rule in held, (rule, held)
    bot_step(out)
    r2 = run(env, A1, str(out), "--finalize")
    assert r2.returncode == 0, r2.stdout + r2.stderr
    names = set(shipped(out))
    text = "\n".join(p.read_text(errors="ignore") for p in shipped(out).values())
    assert "BACKUP-DIR-55" not in text
    assert "STRATEGY-KEEP-21" in text and "CERT-KEEP-77" in text      # legit names and other identity content ship
    for rel in SUPERSEDED:
        assert f"test-bot/files/migration/test/{rel}" not in names, rel
    exc = (out / "exports/.reports/test-bot/EXCLUDED.tsv").read_text()
    for rel in SUPERSEDED:
        assert f"files/migration/test/{rel}\tidentity:superseded" in exc, rel
    for rule in ("persona-source-dump", "private-backup", "transcript-excerpts"):
        assert f"\t{rule}\t" in exc, rule
    w = "files/migration/test/core/files/workspace/team/ops/"
    for d in ("pre-update-backup/", "Backups/", "old-backup/", "backup_2026/", "backup/"):
        assert f"{w}{d}\tbackup-file" in exc, d


def test_backup_dir_pattern():
    for d in ("backup", "Backups", "pre-update-backup", "old-backup", "backup-2026", "backup_old", "BACKUP"):
        assert ex.BACKUP_DIR_RX.match(d), d
    for d in ("backupstrategy", "notes", "backbone", "kebab"):
        assert not ex.BACKUP_DIR_RX.match(d), d
    assert ex.backup_dir_part("files/a/pre-update-backup/tmp-files/x.md")
    assert not ex.backup_dir_part("files/a/notes/backup-strategy.md")      # file names never count
    assert ex.nocopy_reason("files/migration/x/identity/other/cert01/plan.md") is None
    assert ex.nocopy_reason("files/migration/x/identity/profile/settings.json") == "identity:superseded"
