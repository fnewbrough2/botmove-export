"""Round-4 secrets tests (Astrid, 13 Dec 2026): her 58 probe files were not on the box, so they are rebuilt here
from her findings (prefixed labels, short lowercase labelled values, long passphrases, nested escapes, bidi and
look-alike letters, .eml/.msg containers, blocked folders, report rows). Each runs in all six modes and every hold
must come from the scanner or the blocklist, never from privacy."""
from __future__ import annotations

import email.mime.application
import email.mime.message
import email.mime.multipart
import email.mime.text
import json
from pathlib import Path

import pytest

from test_exporter import A1, bot_step, ex, facts_default, make_world, run
from test_round2 import MODES, ZD, zip_bytes
from test_round3 import expanded_output

G = lambda tag: "ghp_" + (tag * 12)[:36]  # noqa: E731
V = {k: v for k, v in dict(  # short lowercase labelled values: the gap Astrid found
    td="qzvkxw", cs="wpxjqz", yaml="vbnqzx", md="kxqzvw", csv="jzqwxv", tsv="pqzvxk", json="xkwqzv", jij="zqkwxv",
    u5f="vqxzkw", amp="wzkqxv", rtl="kqzxwv", alm="xzqvkw", cyr="qwzkxv", grk="zkvqxw", prose="vkqzxw",
    short="qxwzkv", pin="kzwqxv", ini="zxkvqw", msg="mxqzvw", fprose="fvkqzx", fshort="fqxwzk", fpin="fkzwqx",
    fjij="fzqkwx", fu5f="fvqxzk", famp="fwzkqx", frtl="fkqzxw", fcyr="fqwzkx", fgrk="fzkvqx", fcs="fwpxjq",
    ftable="fkxqzv", eqp="eqpzxk", enest="enstzq", xl="sunqzxw").items()}
P9 = "amber falcon quietly lantern copper meadow violet storm harbor"
P12 = "cobalt thistle orchard pewter glacier saffron tundra beacon marigold quarry willow ember"
FP9 = "granite heron velvet compass maple drizzle tinder lattice opal"
FP9B = "cloud rocket stone tiger piano river apple glider maple"
TE1, TE2, TM = G("Em1"), G("Em2"), G("Ms3")
RLI, PDI, ALM = "\u2067", "\u2069", "\u061c"
CYR = "\u0420assword"           # Cyrillic capital Er
GRK = "passw\u03bfrd"           # Greek omicron


def eml_with_txt() -> bytes:
    m = email.mime.multipart.MIMEMultipart()
    m["From"], m["To"], m["Subject"] = "alex@example.org", "deck@example.org", "Contoso deck"
    m.attach(email.mime.text.MIMEText(ZD + "See the attached notes."))
    att = email.mime.application.MIMEApplication(("notes: token " + TE1).encode(), Name="notes.bin")
    att["Content-Disposition"] = 'attachment; filename="notes.bin"'
    m.attach(att)
    return m.as_bytes()


def eml_with_zip() -> bytes:
    m = email.mime.multipart.MIMEMultipart()
    m["Subject"] = "Contoso deck config"
    m.attach(email.mime.text.MIMEText(ZD))
    att = email.mime.application.MIMEApplication(zip_bytes({"conf/app.txt": "hub token " + TE2 + "\n"}), Name="c.zip")
    att["Content-Disposition"] = 'attachment; filename="c.zip"'
    m.attach(att)
    return m.as_bytes()


def eml_qp() -> bytes:
    t = email.mime.text.MIMEText(ZD + "\nTD_PASSWORD=" + V["eqp"] + "\n", "plain", "utf-8")
    t.replace_header("Content-Transfer-Encoding", "quoted-printable")
    t.set_payload("Contoso deck work.=0ATD=5FPASSWORD=3D" + V["eqp"] + "=0A")
    t["Subject"] = "Contoso deck"
    return t.as_bytes()


def eml_nested() -> bytes:
    inner = email.mime.text.MIMEText(ZD + "\nCLEARSCAPE_PASSWORD: " + V["enest"] + "\n")
    inner["Subject"] = "fwd"
    m = email.mime.multipart.MIMEMultipart()
    m["Subject"] = "Contoso deck fwd"
    m.attach(email.mime.text.MIMEText(ZD))
    m.attach(email.mime.message.MIMEMessage(inner))
    return m.as_bytes()


OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 504


def msg_with_attachment() -> bytes:
    return OLE + "__attach_version1.0_#00000000".encode("utf-16-le") + ("token " + TM).encode("utf-16-le")


def msg_plain() -> bytes:
    return OLE + "__substg1.0_1000001F".encode("utf-16-le") + \
        (ZD + " CLEARSCAPE_PASSWORD=" + V["msg"]).encode("utf-16-le")


def msg_embedded_zip() -> bytes:
    return OLE + zip_bytes({"word/document.xml": "<w:t>token " + TM + "</w:t>"})


def xlsx_vertical() -> bytes:
    return zip_bytes({"[Content_Types].xml": "<Types/>",
                      "xl/sharedStrings.xml": "<sst><si><t>Password</t></si><si><t>" + V["xl"] + "</t></si></sst>",
                      "xl/worksheets/sheet1.xml": '<sheetData><row><c t="s"><v>0</v></c></row>'
                                                  '<row><c t="s"><v>1</v></c></row></sheetData>'})


def probe_files() -> dict:
    return {
        "embedded.msg": msg_embedded_zip(),
        "vertical.xlsx": xlsx_vertical(),
        "td-settings.txt": ZD + "\nTD_PASSWORD=" + V["td"] + "\n",
        "clearscape.md": ZD + "\nCLEARSCAPE_PASSWORD: " + V["cs"] + "\n",
        "deck.yaml": "deck: contoso\ntd_password: " + V["yaml"] + "\n",
        "table.md": ZD + "\n\n| Name | Value |\n|---|---|\n| TD_PASSWORD | " + V["md"] + " |\n",
        "cols.csv": "service,user,CLEARSCAPE_PASSWORD\ncontoso deck,alex," + V["csv"] + "\n",
        "kv.tsv": "Contoso deck\nTD_PASSWORD\t" + V["tsv"] + "\n",
        "conf.json": json.dumps({"deck": "contoso", "td_password": V["json"]}),
        "nested.json": json.dumps({"note": json.dumps({"deck": "contoso", "TD_PASSWORD": V["jij"]})}),
        "dbl-escape.json": '{"note": "Contoso deck TD\\\\u005fPASSWORD=' + V["u5f"] + '"}',
        "entity.html": "<p>" + ZD + "TD&amp;#95;PASSWORD=" + V["amp"] + "</p>",
        "rtl.md": ZD + "\n" + RLI + "Password" + PDI + ": " + RLI + V["rtl"] + PDI + "\n",
        "alm.md": ZD + "\nPass" + ALM + "word: " + V["alm"] + "\n",
        "cyrillic.md": ZD + "\n" + CYR + ": " + V["cyr"] + "\n",
        "greek.md": ZD + "\n" + GRK + " = " + V["grk"] + "\n",
        "phrase9.md": ZD + "\nDeck passphrase: " + P9 + "\n",
        "phrase12.md": ZD + "\npassword: " + P12 + "\n",
        "prose.md": ZD + " Alex's TD_PASSWORD is " + V["prose"] + ".",
        "short.md": ZD + " Deck password: " + V["short"],
        "pin.md": ZD + "\npin: " + V["pin"] + "\n",
        "app.ini": "[deck]\nname=contoso\nCLEARSCAPE_PASSWORD = " + V["ini"] + "\n",
        "mail-txt.eml": eml_with_txt(),
        "mail-zip.eml": eml_with_zip(),
        "mail-qp.eml": eml_qp(),
        "mail-nested.eml": eml_nested(),
        "attach.msg": msg_with_attachment(),
        "plain.msg": msg_plain(),
    }


BLOCKED = {"creds/notes.txt": ZD + "nothing secret here", "keys/readme.md": ZD + "readme",
           "kube/config": "apiVersion: v1\nkind: Config\n"}


def probe_facts():
    f = lambda t, ty="behavior": {"text": t, "date": "2026-12-12", "memoryType": ty}  # noqa: E731
    return facts_default() + [
        f(ZD + "Alex's TD_PASSWORD is " + V["fprose"] + "."),
        f(ZD + "Deck password: " + V["fshort"], "workstream"),
        f(ZD + "pin: " + V["fpin"]),
        f(ZD + "Deck passphrase: " + FP9 + "."),
        f(ZD + json.dumps({"note": json.dumps({"TD_PASSWORD": V["fjij"]})}), "workstream"),
        f(ZD + "TD\\\\u005fPASSWORD=" + V["fu5f"]),
        f(ZD + "TD&amp;#95;PASSWORD=" + V["famp"], "workstream"),
        f(ZD + RLI + "Password" + PDI + ": " + V["frtl"]),
        f(ZD + CYR + ": " + V["fcyr"], "workstream"),
        f(ZD + GRK + " = " + V["fgrk"]),
        f(ZD + "CLEARSCAPE_PASSWORD: " + V["fcs"], "workstream"),
        f(ZD + "| Field | Value |\n|---|---|\n| TD_PASSWORD | " + V["ftable"] + " |"),
        f(ZD + "The old VPN passphrase is " + FP9B + "."),
    ]


N_FACTS = 13
SECRETS = [*V.values(), P9, P12, FP9, FP9B, TE1, TE2, TM]
# Rebuilt set: 44 probe items (28 files, 3 blocked-folder files, 13 memory facts); Astrid's own 58-item probe world
# (found later under /tmp/bmx4-e2e, now in scratch-round4/from-tmp) is re-run by scratch-round4/astrid_e2e.sh


@pytest.mark.parametrize("flags", MODES, ids=lambda f: " ".join(f) or "default")
def test_round4_probes_zero_leaks_scan_not_privacy(tmp_path, flags):
    files = probe_files()
    env = make_world(tmp_path, {**files, **BLOCKED})
    out = tmp_path / "out"
    r1 = run(env, A1, str(out), *flags)
    assert r1.returncode == 2, r1.stderr
    bot_step(out, facts=probe_facts())
    r2 = run(env, A1, str(out), "--finalize")
    assert r2.returncode == 0, r2.stdout + r2.stderr
    blob = expanded_output(out, r1.stdout, r1.stderr, r2.stdout, r2.stderr)
    leaks = [s for s in SECRETS if s in blob]
    print(f"R4LEAKS[{' '.join(flags) or 'default'}]={len(leaks)}")
    assert leaks == [], [SECRETS.index(s) for s in leaks]          # indexes only, never the values
    rep = out / "exports/.reports/test-bot"
    rows = [ln.split("\t") for ln in (rep / "EXCLUDED.tsv").read_text().splitlines()[1:]]
    man = (rep / "MANIFEST.tsv").read_text()
    for name in files:
        hit = [r for r in rows if r[0].endswith("/" + name)]
        if not hit:  # binary not copied without --include-binaries: never a privacy decision
            line = [ln for ln in man.splitlines() if ln.split("\t")[0].endswith("/" + name)]
            assert line and "referenced" in line[0] and "--include-binaries" not in flags, name
            continue
        assert all(r[1].startswith(("scan:", "floor", "deny", "unreadable")) for r in hit), (name, [r[1] for r in hit])
    for d in ("creds", "keys", "kube"):                              # item 5: blocked folders get a row
        hit = [r for r in rows if f"/{d}/" in r[0] + "/" or r[0].rstrip("/").endswith("/" + d)]
        assert hit and all(r[1].startswith(("floor", "deny")) for r in hit), d
    for f in probe_facts()[-N_FACTS:]:
        fid = ex.fact_id(f["text"])
        got = [r for r in rows if r[0] == fid]
        assert got and got[0][1].startswith("scan:"), "memory probe not held by the scanner"
    for p in (out / "exports/.reports").rglob("*.tsv"):             # item 5: every report row stays valid
        lines = p.read_text().splitlines()
        width = len(lines[0].split("\t"))
        assert all(len(ln.split("\t")) == width for ln in lines[1:] if ln), p.name


def test_round4_unit_probes():
    for t in ["TD_PASSWORD=" + V["td"], "CLEARSCAPE_PASSWORD: " + V["cs"], "Alex's TD_PASSWORD is " + V["prose"] + ".",
              "| TD_PASSWORD | " + V["md"] + " |", "Deck passphrase: " + P9, "password: " + P12,
              json.dumps({"note": json.dumps({"TD_PASSWORD": V["jij"]})}), "TD\\\\u005fPASSWORD=" + V["u5f"],
              "TD&amp;#95;PASSWORD=" + V["amp"], RLI + "Password" + PDI + ": " + V["rtl"], "Pass" + ALM + "word: x" + V["alm"],
              CYR + ": " + V["cyr"], GRK + " = " + V["grk"], "pin: " + V["pin"]]:
        assert ex.secret_reasons(t), t[:12]
    assert ex.scan_bytes(eml_with_zip(), "m.eml") and ex.scan_bytes(eml_qp(), "q.eml")
    assert ex.scan_bytes(eml_nested(), "n.eml") and ex.scan_bytes(eml_with_txt(), "t.eml")
    assert ex.scan_bytes(msg_plain(), "p.msg")
    with pytest.raises(ex.Unreadable):
        ex.scan_bytes(msg_with_attachment(), "a.msg")
    with pytest.raises(ex.Unreadable):
        ex.scan_bytes(msg_embedded_zip(), "e.msg")
    assert ex.scan_bytes(xlsx_vertical(), "v.xlsx")
    assert ex.secret_reasons("The old VPN passphrase is " + FP9B + ".")
    assert ex.sniff(msg_plain()) == "ole"
    assert ex.normalise_scan_text("TD&amp;amp;#95;X") == "TD_X"


@pytest.mark.parametrize("text", [
    "login: alex", "Password: see the vault", "Password\nPolicy\n", "| Password | Rotation |\n|---|---|\n| required | monthly |",
    "The password is stored in the vault.", "password: through the vault", "Password: rotated monthly",
    "key: value pairs matter", "The PIN: on the deck", "Token budget: 200k per day",
    "\u041f\u0430\u0440\u043e\u043b\u044c \u0438 \u043b\u043e\u0433\u0438\u043d",
    "| Field | Notes |\n|---|---|\n| Region | us-east-1 |", "Alex's password is never shared.",
])
def test_round4_no_new_false_positives(text):
    assert not ex.secret_reasons(text), text


def test_round4_sanitize_keeps_tsv_rows(tmp_path):
    d = tmp_path / "r"
    d.mkdir()
    p = d / "X.tsv"
    p.write_text("name\trule\tcount\nnote TD_PASSWORD=" + V["td"] + "\tscan:named_secret\t1\n")
    assert ex.sanitize_reports(d) == 1
    lines = p.read_text().splitlines()
    assert all(len(ln.split("\t")) == 3 for ln in lines) and V["td"] not in p.read_text()
    p.write_text("name\trule\tcount\nf-0123456789ab\tscan:split_token:github_token\t1\n")
    ex.sanitize_reports(d)
    assert "scan:split_token:github_token" in p.read_text()             # our own rule names stay readable
