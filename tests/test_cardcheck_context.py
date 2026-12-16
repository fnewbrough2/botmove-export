"""Card-number context guard (Alex, 14 Dec 2026: "if it is a false flag make an adjustment to the export").

Botmove's card check flags any 13-19 digit run that passes Luhn. The Contoso branding template was held because
a digit run inside a slide's a16:creationId GUID passed Luhn. Alex's standard: hold only secrets that are clearly
identifiable. These tests pin both sides: real, labelled or typically grouped cards are still held, and digit
runs inside GUIDs, id-type XML attributes and binary data are not. All card numbers here are public test numbers
or are generated so they pass Luhn; none is a real card."""
from __future__ import annotations

import io
import os
import zipfile
from pathlib import Path

import pytest

from test_exporter import A1, bot_step, ex, make_world, run  # sets sys.path for src/ and vendor/
from test_round2 import ZD
from botmove.scrub import scan_reasons as vendor_scan_reasons  # noqa: E402

# Skipped until scratch-round4/cardcheck/cardcheck.patch is merged into src/bmexport/exporter.py.
pytestmark = pytest.mark.skipif(not hasattr(ex, "has_plausible_card"),
                                reason="card-number context guard not merged yet (scratch-round4/cardcheck)")

TEST_VISA = "4111111111111111"          # public test number (Luhn valid)
TEST_AMEX = "378282246310005"           # public test number (Luhn valid)


def luhn_complete(prefix: str) -> str:
    """prefix + the check digit that makes the whole run Luhn-valid."""
    for d in "0123456789":
        n = prefix + d
        total = 0
        for i, ch in enumerate(reversed(n)):
            v = int(ch)
            if i % 2:
                v = v * 2 - 9 if v > 4 else v * 2
            total += v
        if total % 10 == 0:
            return n
    raise AssertionError("unreachable")


def guid_with_luhn_run() -> str:
    """A GUID shaped like the template's a16:creationId: hex letter, then a 13-digit run split by hyphens."""
    run13 = luhn_complete("731940258316")       # 13 digits, Luhn-valid
    return "{C" + run13[:7] + "-" + run13[7:11] + "-" + run13[11:] + "BC-AEE4-12F34567DE89}"


def creation_id_xml(guid: str) -> str:
    return ('<p:sp><p:nvSpPr><p:cNvPr id="4" name="Title 3"><a:extLst><a:ext uri="{FF2B5EF4-FFF2-40B4-BE49-'
            'F238E27FC236}"><a16:creationId xmlns:a16="http://schemas.microsoft.com/office/drawing/2014/main" '
            f'id="{guid}"/></a:ext></a:extLst></p:cNvPr></p:nvSpPr></p:sp>')


def template_pptx(guid: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("ppt/slides/slide5.xml", "<p:sld>" + creation_id_xml(guid) + "<a:t>Contoso</a:t></p:sld>")
    return buf.getvalue()


# ------------------------------------------------------------------ still held
@pytest.mark.parametrize("text", [
    "Corporate card: 4111 1111 1111 1111 exp 09/29",
    "card number " + TEST_VISA,
    "Visa " + TEST_VISA + " for the hotel",
    "Amex 3782 822463 10005",
    "ref 4111-1111-1111-1111 for the deck",           # typical grouping, no label
    "3782 822463 10005",                               # Amex grouping, no label
    "CVV 123, card 4111 1111 1111 1111",
])
def test_real_or_card_shaped_numbers_still_held(text):
    assert "card_number" in ex.secret_reasons(text), text


# ------------------------------------------------------------------ released (false positives)
def test_template_case_guid_in_creation_id_not_held():
    xml = creation_id_xml(guid_with_luhn_run())
    assert "card_number" in vendor_scan_reasons(xml)    # precondition: the vendor check does fire here
    assert ex.secret_reasons(xml) == []


@pytest.mark.parametrize("xml", [
    '<p:cNvPr id="' + TEST_VISA + '" name="Shape"/>',
    '<w:p w:rsidR="' + TEST_VISA + '"/>',
    '<a:graphicFrame modelId="' + TEST_VISA + '"/>',
    '<x:row spid="1" uniqueId="' + TEST_VISA + '"/>',
])
def test_id_type_xml_attributes_not_held(xml):
    assert "card_number" in vendor_scan_reasons(xml)
    assert "card_number" not in ex.secret_reasons(xml), xml


@pytest.mark.parametrize("text", [
    "hash a" + TEST_VISA + "f0",                        # glued to hex letters
    "build_" + TEST_VISA + "_x",                        # glued to underscores
    "segment AB12-" + TEST_VISA + "-CD34",               # one segment of a hyphenated id
    "order ref " + TEST_VISA + " shipped",              # bare digit run, no label, no grouping
])
def test_unlabelled_or_glued_digit_runs_not_held(text):
    assert "card_number" not in ex.secret_reasons(text), text


def test_binary_stream_not_held():
    noise = bytes(range(0, 32)) * 3 + b"\x7f\x80\x81\x90\x9f"
    data = b"\xff\xd8\xff\xe0" + noise + b" " + TEST_VISA.encode() + b" " + noise
    assert "card_number" in vendor_scan_reasons(data.decode("latin-1"))
    assert ex.scan_bytes(data, "photo.jpg") == []


def test_label_beats_binary_noise_only_when_text():
    # A labelled card in normal text is held even inside a longer document.
    doc = ("Contoso deck notes. " * 20) + "Travel card: " + TEST_VISA + ". " + ("More notes. " * 20)
    assert "card_number" in ex.secret_reasons(doc)


# ------------------------------------------------------------------ whole pptx and end to end
def test_template_pptx_scans_clean_but_labelled_card_in_pptx_held():
    assert ex.scan_bytes(template_pptx(guid_with_luhn_run()), "contoso-branding-template.pptx") == []
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("ppt/notesSlides/notesSlide1.xml", "<p:notes><a:t>Corporate card: " + TEST_VISA + "</a:t></p:notes>")
    hits = ex.scan_bytes(buf.getvalue(), "expenses.pptx")
    assert hits and "card_number" in hits[0]


REAL_TEMPLATE = Path(os.environ.get("BMX_REAL_TEMPLATE", "/nonexistent/branding-template.pptx"))  # optional: your own template


@pytest.mark.skipif(not REAL_TEMPLATE.is_file(), reason="set BMX_REAL_TEMPLATE to scan a real template")
def test_real_contoso_template_scans_clean():
    assert ex.scan_path(REAL_TEMPLATE) == []


def test_e2e_template_ships_and_labelled_card_file_held(tmp_path):
    env = make_world(tmp_path, {
        "contoso-branding-template.pptx": template_pptx(guid_with_luhn_run()),
        "expenses.md": ZD + "Corporate card: 4111 1111 1111 1111 exp 09/29\n",
    })
    out = tmp_path / "out"
    r1 = run(env, A1, str(out), "--all")
    assert r1.returncode == 2, r1.stdout + r1.stderr
    bot_step(out)
    r2 = run(env, A1, str(out), "--finalize")
    assert r2.returncode == 0, r2.stdout + r2.stderr
    shipped = [p.name for p in (out / "exports").rglob("*.pptx")]
    assert "contoso-branding-template.pptx" in shipped
    assert not any(p.name == "expenses.md" for p in (out / "exports").rglob("*"))
    rows = [ln.split("\t") for ln in (out / "exports/.reports/test-bot/EXCLUDED.tsv").read_text().splitlines()[1:]]
    assert any(r[0].endswith("expenses.md") and "card_number" in r[1] for r in rows), rows
    assert not any(r[0].endswith("contoso-branding-template.pptx") for r in rows), rows
    assert TEST_VISA not in (out / "exports/.reports/RECONNECT.md").read_text()
