"""Round 8 (Astrid Nygaard): inline markup around secret values, and next-line/heading false holds."""
import pytest
from test_exporter import ex

secret_reasons = ex.secret_reasons

K = "Zq9x" * 6 + "7Lm2"
PW = "sun" + "shine"

HOLD = {
    "b_token_next": "API key\n\n\n<b>" + K + "</b>\n",
    "b_pw_next": "Password:\n\n\n<b>" + PW + "</b>\n",
    "b_pw_inline": "Password: <b>" + PW + "</b>\n",
    "span_inline": 'Password: <span class="x">' + PW + "</span>\n",
    "span_next": "Password:\n\n<span>" + PW + "</span>\n",
    "code_inline": "Password: <code>" + PW + "</code>\n",
    "code_next": "API key\n\n\n<code>" + K + "</code>\n",
    "td_inline": "<tr><td>Password</td><td>" + PW + "</td></tr>\n",
    "td_next": "Password\n\n<td>" + PW + "</td>\n",
    "bold_label_html": "<b>Password:</b> " + PW + "\n",
    "assign_html": "TD_PASSWORD=<b>" + PW + "</b>\n",
    "strike_next": "API key\n\n~~" + K + "~~\n",
    "quote_next": "Password:\n\n> " + PW + "\n",
    "list_next": "Password:\n\n- " + PW + "\n",
    "list_token": "Token\n\n- " + K + "\n",
    "numbered_token": "API key\n\n1. " + K + "\n",
    "passphrase_heading": "Passphrase:\n\n## correct horse battery staple\n",
    "passphrase_list": "Passphrase:\n\n- correct horse battery staple\n",
    "multiword_label_blank_lines": "ClearScape password:\n\n\n   " + PW + "\n",
    "next_line": "Password:\n" + PW + "\n",
    "inline_ordinary_word": "password: " + PW + "\n",
    "inline_dateish_fails_closed": "Password: Q4-2026\n",
    "heading_lower_word": "Password:\n\n\n# " + PW + "\n",
    "bold_lower_word": "Password:\n\n\n**" + PW + "**\n",
}
SHIP = {
    "heading_policy": "Password:\n\n# Password policy\n\nUse 12 characters.\n",
    "heading_overview": "Password:\n\n\n## Overview\n\nSee the runbook.\n",
    "heading_q4": "Password:\n\n# Q4-2026\n\nPlan.\n",
    "list_steps_token": "Token\n\n- rotate every 90 days\n- store in the vault\n",
    "list_steps_password": "Password:\n\n- rotate every 90 days\n- store it in the vault\n",  # round 9: 2+ items
    "inline_overview": "Password: Overview\n",
    "inline_overview_bold": "**Password:** Overview\n",
    "quote_prose": "Password:\n\n> Never share it with anyone.\n",
    "masked": "Password: ****\n",
    "placeholder_tag": "Password: <your-password>\n",
    "html_policy": "<p>Password policy: <b>12 characters</b> minimum.</p>\n",
}


@pytest.mark.parametrize("name", sorted(HOLD))
def test_round8_held(name):
    assert secret_reasons(HOLD[name]), name


@pytest.mark.parametrize("name", sorted(SHIP))
def test_round8_ships(name):
    assert not secret_reasons(SHIP[name]), name
