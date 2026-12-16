"""Round 9 (Astrid Nygaard): single list items under any label, lone capitalised words and dated headings
under a password label, and number + unit policy values."""
import pytest
from test_exporter import ex

secret_reasons = ex.secret_reasons
K = "Zq9x" * 6 + "7Lm2"
PW = "sun" + "shine"
CPW = PW.capitalize()

HOLD = {
    "pw_heading_overview_eof": "Password:\n\n# Overview\n",  # r11 flip: first value line after 'Password:' with nothing under it is held
    "token_single_list_passphrase": "Token\n\n- correct horse battery staple\n",
    "api_key_single_list_passphrase": "API key\n\n* correct horse battery staple\n",
    "pw_single_star_list": "Password:\n\n* correct horse battery staple\n",
    "pp_numbered_single": "Passphrase:\n\n1. correct horse battery staple\n",
    "pw_two_words_single_item": "Password:\n- " + PW + " orchard\n",
    "pw_heading_capital_eof": "Password:\n\n# " + CPW + "\n",
    "pw_bold_capital_eof": "Password:\n\n**" + CPW + "**\n",
    "pw_plain_capital_eof": "Password:\n" + CPW + "\n",
    "pw_heading_capital_then_label": "Password:\n\n# " + CPW + "\n\nUsername:\nalex\n",
    "pw_heading_capital_then_heading": "Password:\n\n# " + CPW + "\n\n## Next steps\n\nReview.\n",
    "pin_bold_capital_eof": "PIN\n\n**" + CPW + "**\n",
    "pw_heading_q4_eof": "Password:\n\n# Q4-2026\n",
    "pw_heading_lower_with_body": "Password:\n\n# " + PW + "\n\nSee the runbook.\n",
    "pw_single_word_bare_powerpoint": "Password\n### PowerPoint\n",
    "pw_number_alone": "Password: 1234\n",
    "pw_single_item_passphrase_no_unit": "Password:\n\n- correct horse battery staple\n",
    "token_single_item_token_with_unit": "Token\n\n- " + K + " valid 90 days\n",
}
SHIP = {
    "pw_plain_capital_body": "Password:\n" + CPW + "\nThe offsite is in March.\n",  # r11 flip: a capitalised word with body text under it is a heading
    "list_two_items_token_word": "Token\n\n- " + K + "\n- other\n",  # r11 flip: 2+ item list is content; a random word is not a known key format
    "pw_single_word_bare_followup": "Password\n\n__Follow-up__\n",  # round 10: section word, ships
    "pw_single_word_bare_strengths": "**Password**\n\n**Strengths**\n",  # round 10: section word, ships
    "token_two_item_list": "Token\n\n- Rotation\n- Storage\n",
    "pw_two_item_rules": "Password:\n\n- Must be 12 characters\n- Rotate every 90 days\n",
    "pw_heading_overview_body": "Password:\n\n# Overview\n\nHow resets work.\n",
    "pw_heading_q4_body": "Password:\n\n# Q4-2026\n\nPlan.\n",
    "pw_heading_capital_body": "Password:\n\n# " + CPW + " Coast offsite\n\nAgenda and travel.\n",
    "td_12_chars_min": "<table><tr><td>Password</td><td>12 characters minimum</td></tr></table>\n",
    "inline_12_chars_min": "Password: 12 characters minimum\n",
    "inline_90_days": "Password rotation: 90 days\n",
    "inline_8_chars_max": "Password: 8 chars max\n",
    "inline_minimum_12": "Password: minimum 12 characters\n",
    "md_table_units": "| Password | 12 characters minimum |\n",
    "next_line_units": "Password:\n\n12 characters minimum\n",
    "pw_single_item_unit_rule": "Password:\n\n- rotate every 90 days\n",  # round 9 follow-up (Astrid)
    "token_single_item_unit_rule": "Token\n\n- expires after 30 days\n",
}


@pytest.mark.parametrize("name", sorted(HOLD))
def test_round9_held(name):
    assert secret_reasons(HOLD[name]), name


@pytest.mark.parametrize("name", sorted(SHIP))
def test_round9_ships(name):
    assert not secret_reasons(SHIP[name]), name
