import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Words that must never appear in the repo (your own personal and company names), comma-separated.
BANNED = tuple(w.strip().lower() for w in os.environ.get("BOTMOVE_BANNED_WORDS", "").split(",") if w.strip())


def test_repo_has_no_personal_or_company_names():
    for path in ROOT.rglob("*"):
        if not path.is_file() or ".git" in path.parts or path.suffix in {".png", ".pyc"}:
            continue
        if path.name == "test_hygiene.py":
            continue
        text = path.read_text(encoding="utf-8", errors="ignore").lower()
        for word in BANNED:
            assert word not in text, f"{path.relative_to(ROOT)} contains {word}"
