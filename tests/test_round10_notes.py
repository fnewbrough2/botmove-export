"""Round 10 (Astrid Nygaard): unit-disguised single-bullet passphrases, values followed by a note, section-word
headings, and "minimum 4 words"."""
import pytest
from test_exporter import ex

secret_reasons = ex.secret_reasons
PW = "sun" + "shine"
CPW = PW.capitalize()

HOLD = {}
for lab in ("Password:", "Passphrase:", "Token"):
    for i, item in enumerate(("correct horse 90 days", "blue 7 days monkey", "12 hours tango apple",
                              "orange 3 weeks violin cactus", "every 90 days zebra", "rotate 90 days kiwi")):
        HOLD[f"unit_camo_{lab.strip(':').lower()}_{i}"] = f"{lab}\n\n- {item}\n"
HOLD.update({
    "note_wifi": "Password:\n\n" + CPW + "\nUse this for the office wifi.\n",
    "note_first_login": "Password:\n\n" + CPW + "\n\nChange it after first login.\n",
    "note_paren": "Password:\n\n" + CPW + "\n(expires Friday)\n",
    "note_heading": "Password:\n\n# " + CPW + "\n\nUse this for the office wifi.\n",
    "note_bold": "Wifi password:\n\n**" + CPW + "**\n\nChange it after first login.\n",
    "note_nocolon": "Password\n\n" + CPW + "\nUse this for the office wifi.\n",
    "note_valid_until": "Password:\n\n" + CPW + "\nValid until March.\n",
    "note_shared_with": "Password:\n\n**" + CPW + "**\nShared with the front desk.\n",
    "note_for_the": "Password:\n\n# " + CPW + "\nFor the guest network.\n",
})
SHIP = {
    "powerpoint_heading_fails_safe": "Password\n\n### PowerPoint\n\nThe deck explains the policy.\n",  # r11 flip: heading followed by body text ships
    "non_section_word_with_body": "Password:\n\n" + CPW + "\n\nThe offsite is in March.\n",  # r11 flip: a capitalised word with body text under it is a heading
    "bullet_rotate_every": "Password:\n\n- rotate every 90 days\n",
    "bullet_expires_after": "Token\n\n- expires after 30 days\n",
    "bullet_min_words": "Passphrase:\n\n- minimum 4 words\n",
    "bullet_at_least": "Password:\n\n- at least 12 characters\n",
    "requirements_plain_body": "Password\n\nRequirements\n\nAt least 12 characters and one symbol.\n",
    "reset_plain_body": "Password:\n\nReset\n\nUse the self-service portal to reset it.\n",
    "overview_heading_body": "Password:\n\n# Overview\n\nThis section explains resets.\n",
    "strengths_bold_body": "Password:\n\n**Strengths**\n\nLong phrases are better than short words.\n",
    "followup_bold_body": "Password\n\n__Follow-up__\n\nSend the policy to the team.\n",
    "q4_heading_body": "Password:\n\n# Q4-2026\n\nPlan.\n",
    "min_words_inline": "Passphrase: minimum 4 words\n",
}


@pytest.mark.parametrize("name", sorted(HOLD))
def test_round10_held(name):
    assert secret_reasons(HOLD[name]), name


@pytest.mark.parametrize("name", sorted(SHIP))
def test_round10_ships(name):
    assert not secret_reasons(SHIP[name]), name
