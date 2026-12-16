"""Round 12 (Astrid's round-12 findings, 14 Dec 2026), under Alex's clear-label standard.
Fix 1: a colon-less multi-word label ("Wifi password" with the value on the next line) is a label when 1-3
ordinary prefix words come before the credential noun; the value line still has to be 3 words or fewer.
Fix 2: CREDS_RX never matches across a line or chat turn, so "send me the login" / "thanks" is not a login pair."""
import pytest
from test_exporter import ex

sr = ex.secret_reasons
K = "Zq9x" * 6 + "7Lm2"
PW = "sun" + "shine"
BB = "Blue" + "bird7"

HOLD = {
    "nocolon_wifi_sunshine": "Wifi password\n" + PW + "\n",
    "nocolon_wifi_bluebird": "Wifi password\n" + BB + "\n",
    "nocolon_wifi_blank_line": "Wifi password\n\n" + BB + "\n",
    "nocolon_home_router": "Home router password\n" + BB + "\n",
    "nocolon_aws_secret_key": "AWS secret key\n" + K + "\n",
    "nocolon_clearscape_pw": "ClearScape password\n" + PW + "\n",
    "nocolon_three_word_value": "Wifi password\nblue harbor seven\n",
    "nocolon_bold": "**Wifi password**\n" + PW + "\n",
    "nocolon_list1": "Wifi password\n- " + PW + "\n",
    "nocolon_door_pin": "Front door PIN\n4821\n",
    "colon_aws_secret_key": "AWS secret key:\n" + PW + "\n",
    "bare_password_still": "Password\n" + PW + "\n",
    "colon_two_words_still": "Wifi password: Blue Harbor\n",
    "chat_request_then_value": "user: what's the wifi password?\nassistant: " + BB + "\n",
    "chat_send_login_value": "alex: send me the login\nbot: tango42\n",
    "login_pair_same_line": "Alex's ClearScape login: demo_user / Hunter2pass",
    "login_pair_colon": "login: alex:" + BB + "x",
}
SHIP = {
    "prose_forgot_wifi": "I forgot my wifi password yesterday\nWe reset the router and it worked fine after that.\n",
    "prose_forgot_short_next": "I forgot my wifi password yesterday\nso annoying\n",
    "nocolon_value_four_words": "Wifi password\nblue harbor seven tango\n",
    "nocolon_value_sentence": "Wifi password\nAsk the front desk for it.\n",
    "nocolon_forgot_password": "Forgot password\nClick the link\n",
    "nocolon_enter_password": "Enter password\nthen press OK\n",
    "nocolon_question": "Wifi password?\nno idea\n",
    "nocolon_need_the": "I need the wifi password\nby Monday\n",
    "nocolon_heading_body": "Wifi password\n\nPolicy\n",
    "chat_send_login_thanks": "user: send me the login\nassistant: thanks\n",
    "chat_send_login_ok_will_do": "user: send me the login\nassistant: ok will do\n",
    "chat_creds_thanks": "user: can you share the credentials\nassistant: thanks\n",
    "chat_login_newline_name": "user: what's the login\nassistant: give me a sec\n",
    "chat_wifi_ok": "user: what's the wifi password?\nassistant: ok\n",
    "login_across_lines": "Please send the login\nalex: tomorrow morning\n",
    "out_of_scope_bare_random": K + "\n",
}


@pytest.mark.parametrize("name", sorted(HOLD))
def test_round12_held(name):
    assert sr(HOLD[name]), name


@pytest.mark.parametrize("name", sorted(SHIP))
def test_round12_ships(name):
    assert not sr(SHIP[name]), (name, sr(SHIP[name]))


LABELS = [
    ("Wifi password", True), ("Home router password", True), ("AWS secret key", True), ("Password", True),
    ("Wifi password:", True), ("AWS secret key:", True), ("Front door PIN", True),
    ("I forgot my wifi password yesterday", False), ("Forgot password", False), ("Enter password", False),
    ("Wifi password?", False), ("My wifi password", False), ("Change the password", False),
    ("The wifi password", False), ("user: Wifi password", False), ("one two three four password", False),
]


@pytest.mark.parametrize("line,expected", LABELS, ids=[l[0] for l in LABELS])
def test_round12_is_label(line, expected):
    assert ex._is_label(line) is expected


def test_round12_creds_rx_single_line():
    assert not ex.CREDS_RX.search("send me the login\nassistant: thanks")
    assert not ex.CREDS_RX.search("credentials\nalex: hello")
    assert ex.CREDS_RX.search("login: demo_user / Hunter2pass")


CHAT = [
    ("send_login_thanks", ["send me the login", "thanks"], set()),
    ("send_login_ok_will_do", ["send me the login", "ok will do"], set()),
    ("wifi_request_value", ["what's the wifi password?", BB], {1}),
]


@pytest.mark.parametrize("name,msgs,expected", CHAT, ids=[c[0] for c in CHAT])
def test_round12_chat(name, msgs, expected):
    assert ex.chat_hold_indices(msgs) == expected, name
