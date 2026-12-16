"""r4 blocker (Astrid, 14 Dec 2026): the final scan must use the same guarded card check as pass 1.

Before r4, final_scan called the library's scan_tree, which looks up the unguarded botmove.scrub.scan_reasons, so any
id the guard released in a plain-text (non-zip) file aborted the whole export ("final scan found N problems; nothing
shipped"). These tests run the full pipeline through --finalize in a temp world (never on the real bot), in all six
modes, with GUID, hex, order-number and URL ids in plain text and XML files. No real card numbers appear here."""
from __future__ import annotations

import pytest

from test_exporter import A1, bot_step, ex, make_world, run  # sets sys.path for src/ and vendor/
from test_round2 import ZD
from test_cardcheck_context import TEST_VISA, creation_id_xml, guid_with_luhn_run, luhn_complete
import botmove.scrub as vendor_scrub  # noqa: E402

ORDER = luhn_complete("1129384756102938")          # 17 digits, Luhn-valid, Amazon-style 3-7-7 grouping
ORDER_ID = ORDER[:3] + "-" + ORDER[3:10] + "-" + ORDER[10:]
URL_ID = luhn_complete("181234567890123456")       # 19 digits, Luhn-valid, like a post id

ID_FILES = {
    "guid-notes.md": ZD + "Shape id " + guid_with_luhn_run() + " on slide 5.\n",
    "slide5.xml": "<?xml version='1.0'?>" + creation_id_xml(guid_with_luhn_run()) + "\n",
    "attrs.xml": '<w:p w:rsidR="' + TEST_VISA + '"/><p:cNvPr id="' + TEST_VISA + '" name="Shape"/>\n',
    "hex-ids.txt": "agent a" + TEST_VISA + "f0 and build_" + TEST_VISA + "_x\n",
    "orders.md": ZD + "Amazon order " + ORDER_ID + " arrived for the demo kit.\n",
    "links.md": ZD + "Launch post: https://x.com/Fabrikam/status/" + URL_ID + " (shared in the deck).\n",
}
MODES = [None, "--exclude-private", "--aggressive-cleanse", "--include-binaries",
         ("--exclude-private", "--include-binaries"), ("--aggressive-cleanse", "--include-binaries")]


def test_precondition_vendor_check_fires_on_these_files(tmp_path):
    for name, text in ID_FILES.items():
        (tmp_path / name).write_text(text)
    assert any("card_number" in p for p in ex._vendor_scan_tree(tmp_path)), "vendor scan should flag at least one id"
    assert ex.scan_tree(tmp_path) == []
    assert vendor_scrub.scan_reasons is ex._vendor_scan_reasons       # the swap is always undone


def test_guarded_scan_tree_still_flags_a_labelled_card(tmp_path):
    (tmp_path / "expenses.txt").write_text("Corporate card: " + TEST_VISA + " exp 09/29\n")
    assert any("card_number" in p for p in ex.scan_tree(tmp_path))
    assert vendor_scrub.scan_reasons is ex._vendor_scan_reasons


@pytest.mark.parametrize("flags", MODES, ids=lambda f: "default" if f is None else "+".join(f) if isinstance(f, tuple) else f)
def test_e2e_plain_text_ids_pass_final_scan(tmp_path, flags):
    extra = [] if flags is None else list(flags) if isinstance(flags, tuple) else [flags]
    files = dict(ID_FILES)
    files["expenses.md"] = ZD + "Corporate card: 4111 1111 1111 1111 exp 09/29\n"
    env = make_world(tmp_path, files)
    out = tmp_path / "out"
    r1 = run(env, A1, str(out), "--all", *extra)
    assert r1.returncode == 2, r1.stdout + r1.stderr
    bot_step(out)
    r2 = run(env, A1, str(out), "--finalize")                         # options were fixed at pass 1
    assert r2.returncode == 0, r2.stdout + r2.stderr
    assert "final scan found" not in r2.stdout + r2.stderr
    shipped = {p.name for p in (out / "exports").rglob("*") if p.is_file()}
    for name in ID_FILES:
        assert name in shipped, (name, sorted(shipped))
    assert "expenses.md" not in shipped                                  # the labelled card is still held
    for p in (out / "exports").rglob("*"):
        if p.is_file() and p.suffix in (".md", ".tsv", ".txt", ".json", ".jsonl"):
            assert "4111 1111 1111 1111" not in p.read_text(errors="replace"), p




# ------------------------------------------------------------------ r4 card first-pass tightening
DOTTED = ".".join(TEST_VISA[i:i + 4] for i in range(0, 16, 4))
MIXED = TEST_VISA[:4] + " " + TEST_VISA[4:8] + "-" + TEST_VISA[8:12] + " " + TEST_VISA[12:]


@pytest.mark.parametrize("text", [
    '{"number": ' + TEST_VISA + ', "exp": "12/29"}',
    '{"number": "' + TEST_VISA + '", "exp_month": 12, "exp_year": 2029}',
    'number=' + TEST_VISA + '&expMonth=12',
    "ref " + MIXED + " for the deck",                 # mixed separators, card grouping
    "ref " + DOTTED + " for the deck",                # dotted grouping
    "Card: " + DOTTED,
])
def test_r4_clearly_identifiable_cards_held(text):
    assert "card_number" in ex.secret_reasons(text), text


@pytest.mark.parametrize("text", [
    "order ref " + TEST_VISA + " shipped",            # plain Luhn-valid number in prose ships by design (Alex decides)
    "version 1.2.3.4 and IP 10.0.0.1",
    "build " + TEST_VISA[:4] + "." + TEST_VISA[4:] + " tagged",  # not a card grouping
    "v" + DOTTED + " release",                        # glued to a letter
])
def test_r4_not_cards(text):
    assert "card_number" not in ex.secret_reasons(text), text

