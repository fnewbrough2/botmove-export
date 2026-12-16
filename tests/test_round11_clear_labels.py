"""Round 11 (Alex, 14 Dec 2026): hold only clearly identifiable secrets: a labelled value, the value line under a
label, a known key format, or a credential noun / sign-in verb next to the value. Chat: a short reply right after a
credential request or a hand-off cue."""
import pytest
from test_exporter import ex

sr = ex.secret_reasons
K = "Zq9x" * 6 + "7Lm2"
PW = "Sun" + "shine"
BT = "\x60" * 3
DL = "\x24"
P = "Password:\n\n"

HOLD = {
    "cue_wifi_is": "the wifi password is " + PW,
    "cue_password_s": "my password's " + PW,
    "cue_log_in_with": "log in with " + PW,
    "cue_use_to_sign_in": "use " + PW + " to sign in",
    "cue_pw_router": "pw for the router = " + PW,
    "cue_passcode": "passcode is 4821",
    "cue_api_key_you_need": "the API key you need is " + K,
    "cue_heres_token": "here's the token: " + K,
    "cue_creds_pair": "creds: user / " + PW,
    "label_dash_note": P + PW + " \u2014 use for wifi\n",
    "label_overview_bang": P + "Overview!\n",
    "label_overview_note_cue": P + "Overview\n(expires Friday)\n",
    "label_overview_eof": P + "# Overview\n",
    "label_ubersicht_bare": P + "\u00dcbersicht\n",
    "label_note_quote": P + PW + "\n> Use this for the office wifi.\n",
    "label_note_codeblock": P + PW + "\n\n" + BT + "\nuse this\n" + BT + "\n",
    "label_note_table": P + PW + "\n\n| note | x |\n|---|---|\n| a | b |\n",
    "label_camo_words": P + "- correct horse ninety days\n",
    "label_policy_bullet_plus_token": P + "- rotate every 90 days " + K[:14] + "\n",
    "label_nocolon_short": "Password\n\n" + PW + "\n",
    "label_list9_nocolon": "Passphrase\n\n- apple river stone cloud maple tiger lemon piano rocket\n",
    "format_aws": "AKIA" + "ABCDEFGHIJKLMNOP",
    "format_jwt": "eyJabcdefghij.eyJabcdefghij.abcdefghijkl",
    "format_conn": "postgres://u:" + PW + "1@h/db",
    "format_github": "ghp_" + K,
    "chat_text_reply": "User: what's the wifi password?\nAssistant: " + PW + "\nUser: thanks\n",
}
SHIP = {
    "nonvalue_must_be_12": "the password must be 12 characters",
    "nonvalue_reset_via": "reset your password via the portal",
    "nonvalue_required": "password is required",
    "nonvalue_too_short": "Your password is too short.",
    "nonvalue_in_vault": "The password is in the vault.",
    "nonvalue_policy_strict": "The password policy is strict.",
    "nonvalue_sign_in_ms": "Sign in with Microsoft to continue.",
    "nonvalue_sign_in_your": "sign in with your work account",
    "nonvalue_password_stdin": "Use --password-stdin to log in.",
    "unlabelled_random": "zq9xkfp2 mvbt8lw " + K,
    "unlabelled_word": PW,
    "token_doc": "Token\n\n## Lifetime\n\nAccess tokens expire after 60 minutes.\n",
    "heading_troubleshooting": P + "Troubleshooting\n\nThis part of the guide explains it.\n",
    "heading_contacts": P + "Contacts\n\nThis part of the guide explains it.\n",
    "heading_escalation": P + "Escalation\n\nThis part of the guide explains it.\n",
    "heading_resume": P + "R\u00e9sum\u00e9\n\nCette section explique.\n",
    "heading_ubersicht": P + "## \u00dcbersicht\n\nDieser Abschnitt erkl\u00e4rt es.\n",
    "heading_emoji": P + "## \U0001f510 Overview\n\nThis section explains resets.\n",
    "heading_caps": P + "OVERVIEW\n\nThis section explains resets.\n",
    "heading_powerpoint": "Password\n\n### PowerPoint\n\nThe deck explains the policy.\n",
    "reference_vault": "export API_KEY=\"" + DL + "(vault read -field=key secret/app)\"\n",
    "reference_braces": "Password: " + DL + "{DB_PASSWORD}\n",
    "reference_next_line": P + DL + "DB_PASSWORD\n",
    "policy_ninety": P + "- rotate every ninety days\n",
    "policy_sentence": P + "> Never share it with anyone.\n",
    "nocolon_prose": "API key\n\nRequest one through the developer portal; never paste it into chat.\n",
    "faq": "Password\n\nFAQ\n\nQ: How often do I change it? A: Every 90 days.\n",
    "two_line_heading": "Password\nPolicy\n",
    "chat_text_ordinary": "User: what's the plan?\nAssistant: Monday\nUser: ok\n",
}


@pytest.mark.parametrize("name", sorted(HOLD))
def test_round11_held(name):
    assert sr(HOLD[name]), name


@pytest.mark.parametrize("name", sorted(SHIP))
def test_round11_ships(name):
    assert not sr(SHIP[name]), name


CHAT = [
    ("request_then_value", ["what's the wifi password?", PW], {1}),
    ("send_login", ["send me the login", "alex " + PW], {1}),
    ("handoff_next", ["here's the password:", PW], {1}),
    ("handoff_same_turn", ["here's the password: " + PW], {0}),
    ("key_is_below", ["the key is below", K[:10]], {1}),
    ("pin_request", ["what's the PIN?", "4821"], {1}),
    ("bare_here_it_is", ["here it is", PW], set()),
    ("reply_ok", ["what's the wifi password?", "ok"], set()),
    ("reply_thanks", ["what's the password?", "thanks"], set()),
    ("reply_monday", ["what's the password?", "Monday"], set()),
    ("reply_changed_it", ["what's the password?", "changed it"], set()),
    ("reply_done", ["what's the password?", "done"], set()),
    ("reply_yes", ["what's the password?", "yes"], set()),
    ("no_two_turn_lookback", ["what's the password?", "let me check", PW], set()),
    ("no_request", ["how was the meeting?", PW], set()),
    ("long_reply", ["what's the password?", "I'll send it over after lunch today"], set()),
]


@pytest.mark.parametrize("name,msgs,expected", CHAT, ids=[c[0] for c in CHAT])
def test_round11_chat(name, msgs, expected):
    assert ex.chat_hold_indices(msgs) == expected, name


def test_round11_filename_not_held(tmp_path):
    for rel in ("token.md", "password-policy.md", "my-credentials-notes.txt", "vault-runbook.md"):
        (tmp_path / rel).write_text("x")
        assert not ex.floor_reason(tmp_path / rel, tmp_path), rel
    (tmp_path / "Cookies").write_text("x")
    assert ex.floor_reason(tmp_path / "Cookies", tmp_path)  # browser credential store, by exact name


def test_round11_safe_name_not_masked():
    for name in ("files/attachments/ok11/token.md", "files/attachments/notes/aB3dE5fG7hJ9kL1mN3pQ5rS7tU9-token.md"):
        assert ex.safe_name(name) == name
    assert ex.safe_name("ghp_" + K + ".txt").startswith("[name withheld")


def test_round11_path_components_not_labels():
    assert not ex.path_reasons("files/attachments/my-credentials/a.txt")
    assert not ex.path_reasons("files/attachments/password/notes.md")
    assert ex.path_reasons("files/attachments/ghp_" + K + ".txt")

