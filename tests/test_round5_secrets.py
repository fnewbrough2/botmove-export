"""Round-5 secrets tests (Astrid, 14 Dec 2026), rebuilt from her description (her 62-file set is not on the box).
1) a bare label line ("**Password**") then 2+ blank lines, then the value: held in all six modes.
2) settings with secret-sounding keys but plain values (token_ttl_minutes: 30, durations, booleans) are not held;
   a token-shaped value under such a key still is."""
from __future__ import annotations

import json

import pytest

from test_exporter import A1, bot_step, ex, facts_default, make_world, run
from test_round2 import MODES, ZD
from test_round3 import expanded_output

BL = "qzvkxwr5"        # bare label + 2 blank lines (file)
BL4 = "wkxqzvr5"       # bare label + 4 blank lines (file)
BLF = "fqzvkxr5"       # bare label + 2 blank lines (memory fact)
B6 = "kzqxvwr6"        # label + exactly 6 blank lines (Astrid round 6)
B10 = "vxqkzwr6"       # label + 10 blank lines
H1 = "Xk9mR7vLq7Rt"     # round 7: "# <token>" after blank lines
H2 = "qzvkxwr7h"        # "## <token>", no blank lines
S1 = "Wq7kR7zXp2Lm"     # "**<token>**" after blank lines
S2 = "kXqZvWpRst"       # "**<token>**", no blank lines
S3 = "zq7kxv_r7Tm"      # "__<token>__" after blank lines
TOK = "ghp_" + ("R5t" * 12)[:36]
SECRETS = [BL, BL4, BLF, TOK, B6, B10, H1, H2, S1, S2, S3]

SETTINGS = json.dumps({"token_ttl_minutes": 30, "refresh_token_expiry": "PT30M", "session_token_seconds": 900,
                       "api_key_rotation_policy": "monthly", "password_min_length": 12, "token_enabled": True,
                       "auth_token_timeout": "15m", "max_tokens": 4096}, indent=2)
POLICY = ("auth:\n  token_ttl_minutes: 30\n  session_token_expiry: 1h\n  password_max_length: 64\n"
          "  password_policy: strict\n  secret_rotation_count: 3\n  idle_timeout: 15m\n  mfa_required: true\n")


def probe_files() -> dict:
    return {
        "notes-bare-label.md": ZD + "\n## Access\n\n**Password**\n\n\n" + BL + "\n\nThe deck review is on Tuesday.\n",
        "notes-bare-label-4.md": ZD + "\nPassword\n\n\n\n\n" + BL4 + "\n",
        "notes-labelled-ttl.yaml": "auth:\n  token_ttl_minutes: " + TOK + "\n",
        "settings.json": SETTINGS,
        "policy.yaml": POLICY,
        "notes-label-6-blank.md": ZD + "\n**Password**" + "\n" * 7 + B6 + "\n",
        "notes-label-10-blank.md": ZD + "\nPassword" + "\n" * 11 + B10 + "\n",
        "notes-heading-after-6-blank.md": ZD + "\n**Password**" + "\n" * 7 + "## Agenda\n\nreview the Contoso deck\n",
        "notes-label-heading-val.md": ZD + "\n**Password**\n\n\n# " + H1 + "\n",
        "notes-label-heading-val-tight.md": ZD + "\nPassword\n## " + H2 + "\n",
        "notes-label-bold-val.md": ZD + "\n**Password**\n\n\n**" + S1 + "**\n",
        "notes-label-bold-val-tight.md": ZD + "\nPassword\n**" + S2 + "**\n",
        "notes-label-underscore-val.md": ZD + "\nPassword\n\n__" + S3 + "__\n",
        "notes-label-real-bold.md": ZD + "\n**Password**\n\n**Meeting notes**\nthe Contoso deck review\n",
        "notes-label-real-heading-tight.md": ZD + "\nPassword\n# Next Steps\nreview the Contoso deck\n",
        "notes-heading-after-label.md": ZD + "\n**Password**\n\n\n## Agenda\n\nreview the Contoso deck\n",
    }


HELD = {"notes-bare-label.md", "notes-bare-label-4.md", "notes-labelled-ttl.yaml", "notes-label-6-blank.md",
        "notes-label-10-blank.md", "notes-label-heading-val.md", "notes-label-heading-val-tight.md",
        "notes-label-bold-val.md", "notes-label-bold-val-tight.md", "notes-label-underscore-val.md"}
SHIPPED = {"settings.json", "policy.yaml", "notes-heading-after-label.md", "notes-heading-after-6-blank.md",
           "notes-label-real-bold.md", "notes-label-real-heading-tight.md"}


def probe_facts():
    return facts_default() + [{"text": "Alex's lab login note:\n**Password**\n\n\n" + BLF, "date": "2026-12-14", "memoryType": "user_profile"}]


@pytest.mark.parametrize("flags", MODES, ids=lambda f: " ".join(f) or "default")
def test_round5_probes_zero_leaks_no_false_holds(tmp_path, flags):
    files = probe_files()
    env = make_world(tmp_path, files)
    out = tmp_path / "out"
    r1 = run(env, A1, str(out), *flags)
    assert r1.returncode == 2, r1.stderr
    bot_step(out, facts=probe_facts())
    r2 = run(env, A1, str(out), "--finalize")
    assert r2.returncode == 0, r2.stdout + r2.stderr
    blob = expanded_output(out, r1.stdout, r1.stderr, r2.stdout, r2.stderr)
    leaks = [s for s in SECRETS if s in blob]
    print(f"R5LEAKS[{' '.join(flags) or 'default'}]={len(leaks)}")
    assert leaks == [], [SECRETS.index(s) for s in leaks]
    rows = [ln.split("\t") for ln in (out / "exports/.reports/test-bot/EXCLUDED.tsv").read_text().splitlines()[1:]]
    for name in HELD:
        hit = [r for r in rows if r[0].endswith("/" + name)]
        assert hit and all(r[1].startswith("scan:") for r in hit), (name, [r[1] for r in hit])
    for name in SHIPPED:   # no secret hold; aggressive privacy holds are out of scope (Alex deferred item 3)
        hit = [r for r in rows if r[0].endswith("/" + name) and r[1].startswith("scan:")]
        assert not hit, (name, [r[1] for r in hit])
    fid = ex.fact_id(probe_facts()[-1]["text"])
    got = [r for r in rows if r[0] == fid]
    assert got and got[0][1].startswith("scan:"), "bare-label memory fact not held by the scanner"


@pytest.mark.parametrize("text", [
    "**Password**\n\n\nqzvkxw\n",
    "Password\n\n\n\n\nqzvkxw\n",
    "__Passcode__\n\n\nkqzvxw\n",
    "token_ttl_minutes: ghp_" + "a1B2" * 9,
    "api_key_max: Ab3dE5gH7jK9mN1pQ3rS",
    "DB_PASSWORD=30",
    "pin: 4821",
    "**Password**\n\n\n# Xk9mR7vLq7Rt\n",        # round 7: heading token after blank lines
    "Password\n## qzvkxwr7h\n",                    # heading token, no blank lines
    "**Password**\n\n\n**Wq7kR7zXp2Lm**\n",      # bold token after blank lines
    "Password\n**kXqZvWpRst**\n",                  # bold token, no blank lines
    "Password\n\n__zq7kxv_r7Tm__\n",              # underscore-bold token
    "Password\n" + "\n" * 8 + "### sk-live-abc123def456\n",
    "**Password**" + "\n" * 7 + "qzvkxw",          # exactly 6 blank lines (Astrid round 6)
    "Password" + "\n" * 11 + "qzvkxw",             # 10 blank lines
    "**Password**" + "\n" * 41 + "qzvkxw",         # no fixed cap
    "password: 123456",
])
def test_round5_still_held(text):
    assert ex.secret_reasons(text), text[:12]


@pytest.mark.parametrize("text", [
    "token_ttl_minutes: 30",
    '{"token_ttl_minutes": 30, "max_tokens": 4096}',
    "refresh_token_ttl: PT30M\nsession_token_expiry: 1h\ntoken_enabled: true",
    "password_min_length: 12\npassword_policy: strict\napi_key_rotation_policy: monthly",
    "secret_rotation_count: 3\nsession_token_seconds: 900\nauth_token_timeout: 15m",
    "**Password**\n\n\n## Agenda\nreview the deck",
    "**Password**\n\n\n**Username**\nalex",
    "Password\n# Next Steps\nreview the deck",               # round 7: real heading, no blank lines
    "**Password**\n\n\n## Overview\n",                     # one ordinary word
    "Password\n**Meeting notes**\nthe deck review",          # real bold label
    "**Password**\n\n**Strengths**\nclear owners\n",        # ordinary word, body under it (round 9: bare form is held)
    "Password\n\n__Follow-up__\nsend the deck\n",  # round 9: needs body text to read as a heading
    # round 10: "Password" then "### PowerPoint" is now held (not a section word); see test_round10
    "**Password**" + "\n" * 7 + "## Agenda\n\nreview the deck",  # heading after 6 blank lines (round 6)
    "Password" + "\n" * 11 + "# Notes\nqzvkxw",                  # heading after 10 blank lines
])
def test_round5_not_held(text):
    assert not ex.secret_reasons(text), text[:12]
