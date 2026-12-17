"""Round-3 tests: Astrid's evasion probes (normalisation, magic-byte sniffing, path names, CLI/login
patterns), each across all six modes, plus a false-positive guard."""
from __future__ import annotations

import base64
import bz2
import gzip
import io
import json
import lzma
import os
import zipfile
import zlib
from pathlib import Path

import pytest

from test_exporter import A1, bot_step, ex, facts_default, make_world, run
from test_round2 import MODES, ZD, all_output_text, zip_bytes

T = lambda tag: "ghp_" + (tag * 12)[:36]  # noqa: E731
TJ, TE, TZ, TS_, TD, TX, TG, TB, TJAR, TNAME, TB32, TM1, TM2 = (T(x) for x in (
    "Jq3", "En4", "Zw5", "Sp6", "Dx7", "Xs8", "Gz9", "Zl2", "Ja3", "Nm4", "Bt5", "Mf6", "Mg7"))
PW = {k: v for k, v in dict(
    csv="Vq9!mapleRiver", tsv="Kx4#harbor", md="Zk7mapleQ2", nextline="Br1ght-Lantern-42", xlsx="Xl5#cellPw",
    mysql="My5qlPass", curl="Cu7lPass", sshpass="Ss8hPass", flag="Fl4gPass", login="Lg5nPass!",
    pgpw="Pg6Pass!", memlogin="Lg6nPass!").items()}
PHRASE = "violet tiger marble window"
PHRASE2 = "correct horse battery staple"
PHRASE3 = "amber falcon quiet river"
B32 = base64.b32encode(("token=" + TB32).encode()).decode()


def jar_bytes() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("META-INF/MANIFEST.MF", "Manifest-Version: 1.0\n")
        zf.writestr("lib/padding.bin", os.urandom(6 * 1024 * 1024))
        zf.writestr("conf/app.properties", "contoso.deck=true\nhub.token=" + TJAR + "\n")
    return buf.getvalue()


def docx_runs() -> bytes:
    runs = "".join(f"<w:r><w:t>{TD[i:i + 5]}</w:t></w:r>" for i in range(0, len(TD), 5))
    return zip_bytes({"[Content_Types].xml": "<Types/>",
                      "word/document.xml": f"<w:document><w:body><w:p><w:r><w:t>{ZD}token </w:t></w:r>{runs}</w:p>"
                                           "</w:body></w:document>"})


def xlsx_cells() -> bytes:
    return zip_bytes({
        "[Content_Types].xml": "<Types/>",
        "xl/sharedStrings.xml": f'<sst><si><t>Contoso deck</t></si><si><t>Password</t></si><si><t>{PW["xlsx"]}</t></si></sst>',
        "xl/worksheets/sheet1.xml": '<worksheet><sheetData><row r="1"><c r="A1" t="s"><v>0</v></c></row>'
                                    '<row r="2"><c r="A2" t="s"><v>1</v></c><c r="B2" t="s"><v>2</v></c></row>'
                                    '</sheetData></worksheet>'})


def probe_files() -> dict:
    return {
        "json-escape.json": '{"note": "' + ZD + 'token \\u0067' + TJ[1:] + '"}',
        "entity.html": "<p>" + ZD + "token &#103;" + TE[1:] + "</p>",
        "zw.md": ZD + "token " + TZ[:10] + "\u200b" + TZ[10:],
        "split.md": ZD + "token " + TS_[:20] + "\n" + TS_[20:] + "\n",
        "creds.csv": "service,user,password\ncontoso deck,alex," + PW["csv"] + "\n",
        "creds.tsv": "Contoso deck\nPassword\t" + PW["tsv"] + "\n",
        "table.md": ZD + "\n\n| Field | Value |\n|---|---|\n| API key | " + PW["md"] + " |\n",
        "nextline.md": ZD + "\nPassword\n" + PW["nextline"] + "\n",
        "runs.docx": docx_runs(),
        "cells.xlsx": xlsx_cells(),
        "blob.dat": gzip.compress((ZD + "token " + TG).encode()),
        "stream.bin": zlib.compress((ZD + "token " + TB).encode()),
        "big.jar": jar_bytes(),
        TNAME + ".md": ZD + "nothing in the body",
        "mysql.sh": "# " + ZD + "\nmysql -u alex -p" + PW["mysql"] + " contoso\n",
        "curl.sh": "# " + ZD + "\ncurl -u alex:" + PW["curl"] + " https://deck.example.org/api\n",
        "sshpass.sh": "# " + ZD + "\nsshpass -p '" + PW["sshpass"] + "' ssh deck-host\n",
        "flag.sh": "# " + ZD + "\ndeploy-deck --password " + PW["flag"] + " --host deck\n",
        "login.md": ZD + "\nLogin: alex / " + PW["login"] + "\n",
        "bare.md": ZD + "\npassword: " + PHRASE2 + "\n",
        "passphrase.md": ZD + "The passphrase is " + PHRASE + ".",
        "b32.txt": ZD + "blob " + B32,
        "pg.env.txt": ZD + "\nPGPASSWORD=" + PW["pgpw"] + "\n",
        "bz.dat": bz2.compress((ZD + "token " + TX).encode()),
        "xz.dat": lzma.compress((ZD + "token " + TM2).encode()),
    }


def probe_facts():
    return facts_default() + [
        {"text": ZD + "The deck token is " + TM1[:12] + "\u200b" + TM1[12:], "date": "2026-12-12", "memoryType": "behavior"},
        {"text": ZD + "Deck login: alex / " + PW["memlogin"], "date": "2026-12-12", "memoryType": "workstream"},
        {"text": ZD + "The deck passphrase is " + PHRASE3 + ".", "date": "2026-12-12", "memoryType": "behavior"},
    ]


SECRETS = [TJ, TE, TZ, TS_, TD, TX, TG, TB, TJAR, TNAME, TB32, TM1, TM2, PHRASE, PHRASE2, PHRASE3, *PW.values()]


def expanded_output(out: Path, *streams: str) -> str:
    blob = all_output_text(out, *streams)
    extra = []
    for p in out.rglob("*"):
        if not p.is_file() or "/work/" in p.as_posix().replace(out.as_posix(), ""):
            continue
        data = p.read_bytes()
        kind = ex.sniff(data[:4096])
        if kind in ("gzip", "zlib", "bz2", "xz"):
            extra.append(ex.decompress_limited(kind, data).decode("latin-1"))
        if kind == "zip":
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                extra.append(ex.office_text(zf))
                extra += [zf.read(n).decode("latin-1") for n in zf.namelist()]
    blob = blob + "\n" + "\n".join(extra)
    norm = ex.normalise_scan_text(blob)
    return "\n".join([blob, norm, ex.JOIN_RX.sub("", norm)])


@pytest.mark.parametrize("flags", MODES, ids=lambda f: " ".join(f) or "default")
def test_round3_probes_zero_leaks_under_every_mode(tmp_path, flags):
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
    print(f"R3LEAKS[{' '.join(flags) or 'default'}]={len(leaks)}")
    assert leaks == [], [SECRETS.index(s) for s in leaks]   # indexes only, never the values
    rows = [ln.split("\t") for ln in (out / "exports/.reports/test-bot/EXCLUDED.tsv").read_text().splitlines()[1:]]
    man = (out / "exports/.reports/test-bot/MANIFEST.tsv").read_text()
    for name in files:
        if name == TNAME + ".md":
            hit = [r for r in rows if r[1].startswith("scan:path_name:")]
        else:
            hit = [r for r in rows if r[0].endswith("/" + name)]
        if not hit:  # not copied at all (binary without --include-binaries): never a privacy decision
            line = [ln for ln in man.splitlines() if ln.split("\t")[0].endswith("/" + name)]
            assert line and "referenced" in line[0] and "--include-binaries" not in flags, name
            continue
        assert all(r[1].startswith(("scan:", "floor", "deny", "unreadable")) for r in hit), (name, [r[1] for r in hit])
    held = (out / "exports/.reports/test-bot/EXCLUDED.tsv").read_text()
    for f in probe_facts()[-3:]:
        assert ex.fact_id(f["text"]) in held, "memory probe not held by the scanner"


@pytest.mark.parametrize("text", [
    "In 2026 the team met in Brisbane.", "The zip code is 20001.", "error code 4040 means retry",
    "The password is stored in the vault.", "Alex's password is never shared.", "Password: see the vault",
    "| Key | Value |\n|---|---|\n| Region | us-east-1 |", "psql -p 5432 -U alex contoso", "curl -u alex https://x.org",
    "Use --password-stdin to log in.", "login: alex", "Status code 2001 is fine.", "PIN code 1999 was the year.",
    "The deck covers federation, the semantic layer and governance for the bank.",
    "Name,Role,Region\nAlex,Director,US\n", "Password\nPolicy\n", "| Password | Rotation |\n|---|---|\n| required | monthly |",
    "PWD=/home/box/workspace", "The login page uses SSO / Okta.",
    "        except KeyError:\n            pass\n        ws.merge_cells(\"A1:B2\")\n",
])
def test_round3_no_false_positives(text):
    assert not ex.secret_reasons(text), text


def test_round3_md5sums_and_path_names(tmp_path):
    assert ex.path_reasons("files/attachments/" + TNAME + ".md")
    assert not ex.path_reasons("files/attachments/conversation-blobs-1734567890123.md")
    assert not ex.path_reasons("files/attachments/contoso-deck-v2.pptx")


def test_round3_compressed_limits_and_unscannable():
    bomb = zlib.compress(b"\0" * (64 * 1024 * 1024))
    os.environ["BMX_MAX_DECOMP"] = "1"
    with pytest.raises(ex.Unreadable):
        ex.scan_bytes(b"7z\xbc\xaf\x27\x1c" + b"\0" * 32, "x.dat")
    with pytest.raises(ex.Unreadable):
        ex.scan_bytes(bomb, "x.bin")   # 64 MB from ~64 KB: ratio over the limit
    with pytest.raises(ex.Unreadable):
        ex.scan_bytes(b"\x1f\x8b\x08\x00garbage-not-gzip", "x.dat")
    assert ex.sniff(b"80 apples and pears") is None and ex.sniff(b"x hello") is None


# ------------------------------------------------------------------ Polly round 3 and Alex's 500 split threshold
def test_old_layout_export_dir_skipped(tmp_path):
    old = tmp_path / "desmond-2026-12-12"
    (old / ".export").mkdir(parents=True)
    (old / "MD5SUMS.txt").write_text("")
    assert ex.is_export_dir(old)
    assert not ex.is_export_dir(tmp_path)


LONG480 = ("Contoso deck work for the bank: " + "the federation plan covers sources, governance and the semantic layer. " * 7)[:479] + "."
LONG520 = ("Contoso deck work for the bank: " + "the federation plan covers sources, governance and the semantic layer. " * 8)[:519] + "."


def test_pack_threshold_500_keeps_451_to_500_whole(tmp_path, capsys):
    import importlib.util
    from botmove import pipeline
    from botmove.ingest import load_export
    env = make_world(tmp_path)
    out = tmp_path / "out"
    run(env, A1, str(out))
    bot_step(out, facts=facts_default() + [
        {"text": LONG480, "date": "2026-12-12", "memoryType": "workstream"},
        {"text": LONG520, "date": "2026-12-12", "memoryType": "workstream"}])
    r = run(env, A1, str(out), "--finalize")
    assert r.returncode == 0 and "facts_451_499=1" in r.stdout and "tools/botmove500.py" in r.stdout
    assert "facts_500_plus=0" in r.stdout and "facts_cut_marker=0" in r.stdout
    assert "warning:" in r.stdout and "451-499" in r.stdout
    lines = [json.loads(x) for x in (out / "exports/test-bot/memory.jsonl").read_text().splitlines()]
    assert [m["text"] for m in lines].count(LONG480) == 1
    assert LONG520 not in [m["text"] for m in lines] and all(len(m["text"]) < 500 for m in lines)
    assert "held:split-in-memory-first" in (out / "exports/.reports/test-bot/EXCLUDED.tsv").read_text()
    assert "Split in memory first" in r.stdout
    man = json.loads((out / "exports/.reports/EXPORT-MANIFEST.json").read_text())
    assert all("moved_to_shared_pool" in v and "dedupe" in v for v in man["sources"].values())
    spec = importlib.util.spec_from_file_location("botmove500", ex.ROOT / "tools/botmove500.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    exp = load_export(out / "exports/test-bot")
    sel = json.loads((out / "exports/.reports/selections/test-bot.json").read_text())
    before = pipeline.split_text
    try:
        vendor = pipeline.classify(exp.facts, sel)
        mod.install()
        res = pipeline.classify(exp.facts, sel)
    finally:
        pipeline.split_text = before
    texts = [f.text for f in res.packed]
    assert texts.count(LONG480) == 1 and not any("(part " in x for x in texts) and not res.splits
    n_split_vendor = sum(1 for f in exp.facts if len(f.text) > 450)
    print(f"FACTS_OVER_450={n_split_vendor} vendor_splits={len(vendor.splits)} wrapper_splits={len(res.splits)}")


def test_local_only_review_file_is_not_copied(tmp_path):
    env = make_world(tmp_path, {"review.md": "# Cut facts: side-by-side review (LOCAL ONLY, never shipped; x)\n\n| a | b |\n"})
    out = tmp_path / "out"
    run(env, A1, str(out))
    bot_step(out)
    assert run(env, A1, str(out), "--finalize").returncode == 0
    assert not list((out / "exports").rglob("review.md"))
    assert "not-copied:local-only-review" in (out / "exports/.reports/test-bot/MANIFEST.tsv").read_text()
