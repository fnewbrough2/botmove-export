"""Site settings: the names and terms that differ per owner, team and company.

Loaded once at import from $BMX_SETTINGS, else <config dir>/export.toml ($BMX_CONFIG or ./config), else neutral
built-in defaults. See config/export.example.toml. Names are literal words (case-insensitive unless noted);
entries under [privacy] are regular-expression fragments. Nothing here is a secret: never put keys in this file.
"""
from __future__ import annotations

import os
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NEVER = r"(?!x)x"   # matches nothing; used when a list is empty


def _path() -> Path:
    if os.environ.get("BMX_SETTINGS"):
        return Path(os.environ["BMX_SETTINGS"])
    return Path(os.environ.get("BMX_CONFIG", str(ROOT / "config"))) / "export.toml"


def _load() -> dict:
    try:
        return tomllib.loads(_path().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


DATA = _load()


def _list(section: str, key: str, default: tuple = ()) -> list[str]:
    raw = DATA.get(section, {}).get(key, list(default))
    return [str(x).strip() for x in raw if str(x).strip()]


def _str(section: str, key: str, default: str = "") -> str:
    return str(DATA.get(section, {}).get(key, default))


def words_alt(words: list[str], lower: bool = True) -> str:
    """Literal words as one non-capturing alternation (longest first); NEVER when empty."""
    ws = sorted({w.lower() if lower else w for w in words}, key=len, reverse=True)
    if not ws:
        return NEVER
    return "(?:" + "|".join(re.escape(w).replace(r"\ ", r"[ \t]+") for w in ws) + ")"


def patterns_alt(patterns: list[str]) -> str:
    return "(?:" + "|".join(patterns) + ")" if patterns else NEVER


# [owner] the person who owns the bots
OWNER_FIRST_NAMES = _list("owner", "first_names")
OWNER_LAST_NAMES = _list("owner", "last_names")
OWNER_WORDS = sorted({w.lower() for w in OWNER_FIRST_NAMES + OWNER_LAST_NAMES})
OWNER_FIRST = words_alt(OWNER_FIRST_NAMES)
OWNER_FIRST_CS = words_alt(OWNER_FIRST_NAMES, lower=False)   # case-sensitive (as written in config)
OWNER_LAST = words_alt(OWNER_LAST_NAMES)
OWNER_ANY = words_alt(OWNER_FIRST_NAMES + OWNER_LAST_NAMES)

# [team] first names of the owner's bots (privacy relationship cues); the other-bot rule itself reads the bot list
TEAM_FIRST = words_alt(_list("team", "first_names"))
PERSONA_EXEMPT = words_alt(_list("team", "persona_exempt_full_names"))
STANDALONE_NAMES = [w.lower() for w in _list("team", "standalone_names")]

# [org] company and product names whose social pages are org accounts, not people
ORG_NAMES = words_alt(_list("org", "names"))

# [privacy] extra regex fragments added to the built-in rules
WORK_EXTRA = patterns_alt(_list("privacy", "extra_work_patterns"))
HEALTH_EXTRA = patterns_alt(_list("privacy", "extra_health_patterns"))
PERSONAL_EXTRA = patterns_alt(_list("privacy", "extra_personal_patterns"))
REL_EXTRA = patterns_alt(_list("privacy", "extra_relationship_patterns"))

# [email] domains of bot inboxes (addresses there are bot contacts, not personal email)
BOT_EMAIL_DOMAINS = words_alt(_list("email", "bot_domains", ("agentmail.to", "mail.grokbot.com")))

# [export]
DESIGNATED = _str("export", "designated_bot", "guide")
VOICE_MAP = _str("export", "voice_map", "")
VOICES_DIR = _str("export", "voices_dir", "")   # 0.4.4: speech setup folder (voice-map.md, speak.sh, intro mp3s)
RECOVERY_SOURCES = _list("export", "recovery_sources")   # extra folders searched for the full text of cut facts
HELD_CUT_DEFAULT = _str("export", "held_cut_default",
                        "not known: check this bot's handover pack or your own backups")
