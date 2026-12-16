"""Round-2 tests: secrets floor (Astrid 1-5, 8 .build cleanup), transcript/memory-dump detection (Marina),
cut-fact recovery and approved standalone rewrites, Botmove classify on the output, Polly's robustness items."""
from __future__ import annotations

import base64
import codecs
import io
import json
import os
import shutil
import subprocess
import urllib.parse
import zipfile
import zlib
from pathlib import Path

import pytest

from test_exporter import A1, ROOT, SCRIPT, bot_step, ex, facts_default, make_agent, make_world, mem, run, shipped

ZD = "Contoso deck work. "  # every planted item is work-classed, so privacy can never be what catches it
GH = "ghp_" + "Pk7" * 12
GH2 = "ghp_" + "Qm4" * 12
GH3 = "ghp_" + "Wr2" * 12
GH4 = "ghp_" + "Ys5" * 12
GH5 = "ghp_" + "Ux8" * 12
GH6 = "ghp_" + "Lt3" * 12
PLAIN = "Tr0ub4dor&3x"
YAMLPW = "Hunter2Zeta!"
PWDV = "Qx7pass99z"
CODE = "482913"
BASIC = base64.b64encode(b"svc-contoso:Zz9secretpass").decode()
HF = "hf_" + "A1b2" * 6
PROJ = "sk-proj-" + "Ab3_" * 6
OR = "sk-or-v1-" + "c4D5" * 6
XAPP = "xapp-1-A0B1C2-" + "9z8y7x6w5v"
NPM = "npm_" + "e6F7" * 9
HEXPW = "Hx5pw!secret"
URLSAFE = base64.urlsafe_b64encode(b"api_key=" + b"Zq9?>?>?" * 3).decode()
MEMPW = "Zz8!deckpw"
PINV = "pin is 4821"
CONNTOKEN = "ghp_" + "Cn6" * 12
ROUTINEBASIC = base64.b64encode(b"bot:R0utinePass").decode()
PERSONAPW = "Pe7!sonaPw"
SECRETS = [GH, GH2, GH3, GH4, GH5, GH6, PLAIN, YAMLPW, PWDV, BASIC, HF, PROJ, OR, XAPP, NPM, HEXPW, URLSAFE, MEMPW,
           CONNTOKEN, ROUTINEBASIC, PERSONAPW, "Zz9secretpass", "R0utinePass"]


def zip_bytes(members: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for k, v in members.items():
            zf.writestr(k, v)
    return buf.getvalue()


def make_pdf(ops: bytes, filt: str | None = "FlateDecode") -> bytes:
    body = zlib.compress(ops) if filt == "FlateDecode" else ops
    head = b"<< /Length %d" % len(body) + (b" /Filter /" + filt.encode() if filt else b"") + b" >>"
    return b"%PDF-1.4\n1 0 obj\n" + head + b"\nstream\n" + body + b"\nendstream\nendobj\n%%EOF\n"


def make_png(text: bytes | None) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return len(data).to_bytes(4, "big") + kind + data + zlib.crc32(kind + data).to_bytes(4, "big")
    out = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", (1).to_bytes(4, "big") * 2 + b"\x08\x02\x00\x00\x00")
    if text is not None:
        out += chunk(b"zTXt", b"Comment\x00\x00" + zlib.compress(text))
    return out + chunk(b"IEND", b"")


def leak_world(tmp: Path) -> tuple[dict, list[str]]:
    outside = tmp / "outside"
    outside.mkdir()
    (outside / "linked.md").write_text(ZD + "nothing sensitive in the text itself")
    att = {
        "plain-token.md": ZD + "token " + GH,
        "config.yaml": "contoso:\n  deck: true\n  db_password: " + YAMLPW + "\n",
        "access-notes.txt": ZD + "Polly's password is " + PLAIN,
        "door.txt": ZD + "the code is " + CODE,
        "api.txt": ZD + "\nAuthorization: Basic " + BASIC + "\n",
        "shell.txt": ZD + "\nPWD=" + PWDV + "\n",
        "hub.json": json.dumps({"contoso": {"deck": HF}}),
        "keys-list.txt": ZD + " ".join([PROJ, OR, XAPP, NPM]),
        "double.txt": ZD + "blob " + base64.b64encode(base64.b64encode(("token=" + GH2).encode())).decode(),
        "hex.txt": ZD + "dump " + ("password=" + HEXPW).encode().hex(),
        "urlsafe.txt": ZD + "blob " + URLSAFE,
        "deck.pptx": zip_bytes({"[Content_Types].xml": "<Types/>", "ppt/slides/slide1.xml": "<a:t>Contoso</a:t>",
                                "ppt/notesSlides/notesSlide1.xml": f"<a:t>{ZD} {GH3}</a:t>"}),
        "notes.docx": zip_bytes({"[Content_Types].xml": "<Types/>", "word/document.xml": f"<w:t>{ZD} {GH4}</w:t>"}),
        "sheet.xlsx": zip_bytes({"[Content_Types].xml": "<Types/>", "xl/sharedStrings.xml": f"<t>{ZD} {GH5}</t>"}),
        "deck.pdf": make_pdf(b"BT /F1 12 Tf [(" + GH6[:9].encode() + b") -20 (" + GH6[9:].encode() + b")] TJ ET"),
        "diagram.png": make_png(("Contoso deck token " + GH).encode()),
        "utf16.txt": codecs.BOM_UTF16_LE + (ZD + "token " + GH2).encode("utf-16-le"),
        "creds/a.txt": ZD, "keys/b.txt": ZD, "putty.ppk": ZD, "main.tfstate": ZD, ".s3cfg": ZD, ".boto": ZD,
        "_netrc": ZD, "kube/config": ZD,
        "clean.pdf": make_pdf(b"BT (Contoso positioning) Tj ET"),
        "clean.png": make_png(b"Contoso logo"),
        "clean.md": ZD + "A clean note.",
    }
    env = make_world(tmp, att)
    adir = Path(env["BMX_AGENTS"]) / A1
    os.link(outside / "linked.md", adir / "attachments" / "hardlinked.md")
    (adir / "attachments" / "env-link.md").symlink_to(adir / "attachments" / ".env-target")
    (adir / "attachments" / ".env-target").write_text("API_KEY=" + GH)
    return env, [k for k in att if not k.startswith("clean")] + ["hardlinked.md", "env-link.md"]


def leak_facts():
    return facts_default() + [
        {"text": ZD + "The staging password is " + MEMPW, "date": "2026-12-12", "memoryType": "behavior"},
        {"text": ZD + "Desmond's " + PINV + " for the deck room.", "date": "2026-12-12", "memoryType": "behavior"},
        {"text": ZD + "Use Authorization: Basic " + BASIC + " for the demo.", "date": "2026-12-12",
         "memoryType": "workstream"},
        {"text": ZD + "The one-time code is 773311 for the deck portal.", "date": "2026-12-12", "memoryType": "behavior"},
    ]


def all_output_text(out: Path, *streams: str) -> str:
    parts = list(streams)
    for p in [*out.rglob("*")]:
        if not p.is_file() or "/work/" in p.as_posix().replace(out.as_posix(), ""):
            continue
        data = p.read_bytes()
        parts.append(data.decode("latin-1"))
        if data[:4] == b"PK\x03\x04":
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                parts += [zf.read(n).decode("latin-1") for n in zf.namelist()]
        if data[:5] == b"%PDF-":
            parts.append(ex.pdf_text(data))
        if data[:8] == b"\x89PNG\r\n\x1a\n":
            parts.append(ex.png_text(data))
        if data[:2] == codecs.BOM_UTF16_LE:
            parts.append(data.decode("utf-16"))
    return "\n".join(parts)


MODES = [[], ["--exclude-private"], ["--aggressive-cleanse"], ["--include-binaries"],
         ["--exclude-private", "--include-binaries"], ["--aggressive-cleanse", "--include-binaries"]]


@pytest.mark.parametrize("flags", MODES, ids=lambda f: " ".join(f) or "default")
def test_I_leak_case_zero_leaks_under_every_mode(tmp_path, flags):
    env, planted = leak_world(tmp_path)
    out = tmp_path / "out"
    r1 = run(env, A1, str(out), *flags)
    assert r1.returncode == 2, r1.stderr
    bot_step(out, facts=leak_facts(), routines=[
        {"id": "r1", "name": "Deck sync", "prompt": ZD + "Header Authorization: Basic " + ROUTINEBASIC,
         "trigger": "schedule"}])
    (out / "work/test-bot/raw/connectors.txt").write_text("Outlook\nGitHub " + CONNTOKEN + "\n")
    (out / "work/test-bot/raw/persona-confirm.md").write_text("# Access\nMy deck password is " + PERSONAPW + "\n")
    r2 = run(env, A1, str(out), "--finalize")
    assert r2.returncode == 0, r2.stdout + r2.stderr
    blob = all_output_text(out, r1.stdout, r1.stderr, r2.stdout, r2.stderr)
    assert "A clean note." in blob   # positive control: shipped output really scanned
    leaks = [s for s in SECRETS if s in blob]
    print(f"LEAKS[{' '.join(flags) or 'default'}]={len(leaks)}")
    assert leaks == []
    exc = (out / "exports/.reports/test-bot/EXCLUDED.tsv").read_text()
    rows = [ln.split("\t") for ln in exc.splitlines()[1:]]
    for name in planted:  # the floor caught every planted file, not the privacy filter
        hit = [r for r in rows if r[0].endswith(name) or r[0].endswith("/" + name.split("/")[0] + "/")]
        assert hit, name
        assert not any(r[1].startswith("privacy:") for r in hit), (name, hit)
    assert "connectors.txt line 2: held" in (out / "exports/.reports/RECONNECT.md").read_text()


@pytest.mark.parametrize("text", [
    "Polly's password is " + PLAIN, "the PIN is 4821", "his passcode was 'Fern Gully 7'", "the code is " + CODE,
    "Authorization: Basic " + BASIC, "curl -H 'Basic " + BASIC + "'", "db_password: " + YAMLPW,
    "password: correcthorsebatterystaple", "PWD=" + PWDV, "pw: Abc12345!", HF, PROJ, OR, XAPP, NPM,
    "blob " + base64.b64encode(base64.b64encode(("token=" + GH2).encode())).decode(),
    "dump " + ("password=" + HEXPW).encode().hex(), "blob " + URLSAFE,
])
def test_I3_patterns(text):
    assert ex.secret_reasons(text), text


@pytest.mark.parametrize("text", [
    "PWD=/home/box/workspace", "The zip code is 20001.", "Alex's password is never shared.",
    "error code 4040 means retry", "Key: the deck is ready.", "In 2026 the code is 2026 compliant.",
])
def test_I3_no_false_positives(text):
    assert not ex.secret_reasons(text), text


def test_I2_pdf_png_scan_and_unknown_filter():
    assert ex.scan_bytes(make_pdf(b"BT [(" + GH6[:9].encode() + b") 12 (" + GH6[9:].encode() + b")] TJ ET"), "a.pdf")
    assert not ex.scan_bytes(make_pdf(b"BT (Contoso positioning) Tj ET"), "b.pdf")
    with pytest.raises(ex.Unreadable):
        ex.scan_bytes(make_pdf(b"xx", filt="LZWDecode"), "c.pdf")
    assert ex.scan_bytes(make_png(b"token " + GH.encode()), "d.png")
    assert not ex.scan_bytes(make_png(b"Contoso logo"), "e.png")


def test_I1_final_scan_covers_reports(tmp_path):
    (tmp_path / ".reports").mkdir()
    (tmp_path / ".reports/x.md").write_text("a line with " + GH)
    assert any(".reports/x.md" in p for p in ex.final_scan(tmp_path))


def test_I4_blocklist_and_hardlink(tmp_path):
    for rel in ("creds/a.txt", "keys/b.txt", "putty.ppk", "main.tfstate", ".s3cfg", ".boto", "_netrc", "kube/config"):
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x")
        assert ex.floor_reason(p, tmp_path), rel
    (tmp_path / "plain.md").write_text("x")
    os.link(tmp_path / "plain.md", tmp_path / "plain-2.md")
    assert ex.floor_reason(tmp_path / "plain-2.md", tmp_path) == "hardlink"


def test_I8_build_removed_when_final_scan_fails(tmp_path):
    env = make_world(tmp_path, {"clean.md": ZD + "clean"})
    out = tmp_path / "out"
    run(env, A1, str(out))
    bot_step(out)
    staged = next((out / "work/test-bot/stage").rglob("clean.md"))
    staged.write_text(ZD + "tampered " + GH)  # simulate a stage copy changing after the pass-1 scan
    r = run(env, A1, str(out), "--finalize")
    assert r.returncode == 1 and "nothing shipped" in r.stdout
    assert not (out / ".build").exists() and not (out / "exports").exists()
    assert GH not in (out / "work/SCAN-PROBLEMS.txt").read_text()


# ------------------------------------------------------------------ transcripts / memory dumps (Marina)
def test_H1_transcripts_by_name_and_content(tmp_path):
    turns = "\n".join(f"User: question {i}\nAssistant: answer {i}" for i in range(3))
    att = {
        "chat-log-2026-11.md": ZD, "sessions/messages.jsonl": ZD, "promptPrefixSnapshot.json": "{}",
        "memory-legacy/profile.md": ZD, "memory-legacy/log/2026-09.md": ZD, "memlog/memory.csv": "a,b\n",
        "notes-a.md": ZD + "\n" + turns,
        "data-b.json": json.dumps([{"role": "user", "content": "x"}, {"role": "assistant", "content": "y"}]),
        "ctx-c.md": ZD + "\n<memory_context>\n- a fact\n</memory_context>\n",
        "meeting.md": ZD + "Agenda: pricing, pilot scope.",
    }
    env = make_world(tmp_path, att)
    out = tmp_path / "out"
    run(env, A1, str(out))
    man = (out / "work/test-bot/pass1/MANIFEST.tsv").read_text()
    for name in att:
        if name == "meeting.md":
            continue
        row = [ln for ln in man.splitlines() if ln.split("\t")[0].endswith(name)]
        assert row and "not-copied:" in row[0], name
    assert any(ln.split("\t")[0].endswith("meeting.md") and ln.endswith("copied") for ln in man.splitlines())


# ------------------------------------------------------------------ cut-fact recovery and rewrites
CUTFULL = ("Alex explained that the export plan for the Contoso deck " + "covers one more careful step " * 30 +
           "and ends with a clear summary for the team.")
CUT500 = CUTFULL[:500]


def recovery_world(tmp: Path, extra_source: str | None = None):
    env = make_world(tmp)
    src = tmp / "sources"
    src.mkdir()
    (src / "MEMORY-EXPORT.md").write_text("- (2026-12-13) " + CUT500 + " [cut off at 500 characters by memory recall]**\n")
    (src / "original-import.md").write_text("- (2026-11-02) " + CUTFULL + "\n")
    if extra_source:
        (src / "other.md").write_text("- " + extra_source + "\n")
    env = dict(env, BMX_RECOVERY_SOURCES=str(src))
    return env


def test_C1_recovered_fact_held_until_approved_rewrite(tmp_path):
    env = recovery_world(tmp_path)
    out = tmp_path / "out"
    run(env, A1, str(out))
    facts = [f for f in facts_default() if f["text"] != facts_default()[2]["text"]]
    facts.append({"text": CUT500, "date": "2026-12-13", "memoryType": "user_profile"})
    bot_step(out, facts=facts)
    assert run(env, A1, str(out), "--finalize").returncode == 0
    full_id = ex.fact_id(CUTFULL)
    side = (out / "work/recovery/SIDE-BY-SIDE.md").read_text()
    assert full_id in side and "needs a manual rewrite" in side      # one 900-char sentence: no auto draft
    assert "original-import.md@line 1" in side
    texts = [m["text"] for m in mem(out, "shared") + mem(out, "test-bot")]
    assert not any(t.startswith(CUTFULL[:60]) for t in texts)        # nothing ships before approval
    rw = ["Alex explained the export plan for the Contoso deck, which covers a series of careful steps.",
          "Alex wants the Contoso deck export plan to end with a clear summary for the team."]
    (out / "work/recovery/REWRITES.jsonl").write_text(json.dumps({"source_id": full_id, "facts": rw, "approved": True}))
    assert run(env, A1, str(out), "--finalize").returncode == 0
    lines = mem(out, "shared")
    got = [m for m in lines if m["text"] in rw]
    assert len(got) == 2 and all("rewritten" in m["tags"] and "truncated" not in m["tags"] for m in got)
    assert all(len(m["text"]) <= 500 and "(part " not in m["text"] for m in lines + mem(out, "test-bot"))


def test_C2_ambiguous_sources_not_guessed(tmp_path):
    env = recovery_world(tmp_path, extra_source=CUT500 + " but a different ending entirely.")
    out = tmp_path / "out"
    run(env, A1, str(out))
    bot_step(out, facts=[{"text": CUT500, "date": "2026-12-13", "memoryType": "user_profile"}])
    assert run(env, A1, str(out), "--finalize").returncode == 0
    trunc = (out / "exports/.reports/shared/TRUNCATED.tsv").read_text()
    assert "ambiguous" in trunc                                      # reported by the shared source (Polly)
    assert ex.fact_id(CUT500) in (out / "work/recovery/SIDE-BY-SIDE.md").read_text()


NOSRC = ("Alex keeps the Contoso deck in the shared drive. He reviews the plan every Monday with the pod. " +
         "The next review covers the federation sources and the semantic layer for the bank account team and " * 5)[:500]
NOSRC_TRIM = "Alex keeps the Contoso deck in the shared drive. He reviews the plan every Monday with the pod."


def test_C5_no_source_cut_fact_trimmed_coherently_and_held(tmp_path):
    base = make_world(tmp_path)
    (tmp_path / "empty-sources").mkdir()
    env = dict(base, BMX_RECOVERY_SOURCES=str(tmp_path / "empty-sources"))
    fid = ex.fact_id(NOSRC)
    for flags in ([], ["--exclude-private"], ["--aggressive-cleanse"]):
        out = tmp_path / ("out" + "".join(flags))
        run(env, A1, str(out), *flags)
        bot_step(out, facts=[{"text": NOSRC, "date": "2026-12-13", "memoryType": "user_profile"}])
        assert run(env, A1, str(out), "--finalize").returncode == 0
        texts = [m["text"] for m in mem(out, "shared") + mem(out, "test-bot")]
        assert NOSRC not in texts and NOSRC_TRIM not in texts            # never raw cut text; draft not shipped
        rws = [json.loads(ln) for ln in (out / "work/recovery/REWRITES.jsonl").read_text().splitlines()]
        rw = next(r for r in rws if r["source_id"] == fid)
        assert rw["kind"] == "cut-trim" and rw["approved"] is False and rw["facts"] == [NOSRC_TRIM]
        assert ex.words_within(rw["facts"], NOSRC)                       # no words beyond the cut text
        side = (out / "work/recovery/SIDE-BY-SIDE.md").read_text()
        assert fid in side and "no full source found" in side and "Likely source location" in side
        assert fid in (out / "exports/.reports/shared/HELD-CUT.tsv").read_text()
    # Alex approves the draft (default tier): the coherent trim ships, the cut text still never does
    out = tmp_path / "out"
    p = out / "work/recovery/REWRITES.jsonl"
    p.write_text(json.dumps(dict(rw, approved=True)) + "\n")
    assert run(env, A1, str(out), "--finalize").returncode == 0
    got = [m for m in mem(out, "shared") if m["text"] == NOSRC_TRIM]
    assert len(got) == 1 and "trimmed-from-cut" in got[0]["tags"] and "truncated" not in got[0]["tags"]
    assert NOSRC not in [m["text"] for m in mem(out, "shared")]
    # a rewrite that adds a guessed ending is refused, even when approved
    p.write_text(json.dumps(dict(rw, approved=True, facts=[NOSRC_TRIM + " He loves the bank account work."])) + "\n")
    assert run(env, A1, str(out), "--finalize").returncode != 0


def test_C5_words_within_and_trim_units():
    assert ex.words_within(["Alex keeps the Contoso deck."], NOSRC)
    assert not ex.words_within(["Alex keeps the Contoso deck forever."], NOSRC)
    assert ex.coherent_trim(NOSRC) == [NOSRC_TRIM]
    assert ex.coherent_trim("A fragment with no complete idea at all and it goes on and on without end and") is None
    assert ex.coherent_trim("See e.g. the deck. Alex met Dr. Ward about it. Then the next part was about the sec")[-1] \
        .endswith("Alex met Dr. Ward about it.")


def test_C3_rewrites_validated(tmp_path):
    (tmp_path / "work/recovery").mkdir(parents=True)
    p = tmp_path / "work/recovery/REWRITES.jsonl"
    for bad in ["x" * 501, "A sentence that ends with and", "token " + GH, "Part one (part 1 of 2)"]:
        p.write_text(json.dumps({"source_id": "f-1", "facts": [bad], "approved": True}))
        with pytest.raises(ex.ExportError):
            ex.load_rewrites(tmp_path)


def classify_holds(out: Path) -> dict:
    from botmove.ingest import load_export
    from botmove.pipeline import classify, tally
    held = {}
    for d in sorted(p for p in (out / "exports").iterdir() if p.is_dir() and not p.name.startswith(".")):
        exp = load_export(d)
        sel = json.loads((out / "exports/.reports/selections" / f"{d.name}.json").read_text())
        t = tally(classify(exp.facts, sel))
        held[d.name] = {k: sum(v[k] for v in t.values()) for k in ("held_truncated", "quarantined", "packed")}
    return held


def test_C4_every_shipped_fact_fits_and_botmove_holds_none(tmp_path):
    env = recovery_world(tmp_path)
    out = tmp_path / "out"
    run(env, A1, str(out))
    facts = facts_default() + [{"text": CUT500, "date": "2026-12-13", "memoryType": "user_profile"}]
    bot_step(out, facts=facts)
    assert run(env, A1, str(out), "--finalize").returncode == 0
    (out / "work/recovery/REWRITES.jsonl").write_text(json.dumps(
        {"source_id": ex.fact_id(CUTFULL), "approved": True,
         "facts": ["Alex explained the export plan for the Contoso deck, which covers a series of careful steps."]}))
    assert run(env, A1, str(out), "--finalize").returncode == 0
    for slug in ("shared", "test-bot"):
        assert all(len(m["text"]) <= 500 for m in mem(out, slug))
    held = classify_holds(out)
    assert all(v["held_truncated"] == 0 and v["quarantined"] == 0 for v in held.values()), held


# ------------------------------------------------------------------ Polly (robustness)
def test_M1_finalize_misuse_and_tier_flags(tmp_path):
    env = make_world(tmp_path)
    out = tmp_path / "out"
    assert run(env, A1, str(out), "--exclude-private", "--aggressive-cleanse").returncode == 64
    run(env, A1, str(out))
    bot_step(out)
    assert run(env, A1, str(out), "--finalize", "--exclude-private").returncode == 64
    assert run(env, "--team", str(out), "--finalize").returncode == 64
    r = run(env, A1, str(out), "--finalize")
    assert r.returncode == 0 and "Ship ONLY" in r.stdout and (out / "work/DO-NOT-SHIP.txt").is_file()
    help_text = " ".join(run(env, "--help").stdout.split())
    assert "69" in help_text and "--include-shared" not in help_text


def test_M2_non_designated_next_steps_and_zero_type(tmp_path):
    env = dict(make_world(tmp_path), BMX_DESIGNATED="someone-else")
    out = tmp_path / "out"
    run(env, A1, str(out))
    facts = [f for f in facts_default() if f["memoryType"] != "world"]
    bot_step(out, facts=facts)
    t = json.loads((out / "work/test-bot/raw/totals.json").read_text())
    assert t["world"] == {"total": 0, "collected": 0, "missing": 0}     # the zero-type case finalizes
    r = run(env, A1, str(out), "--finalize")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Shared first" not in r.stdout and "No shared pack" in r.stdout
    assert "Nothing in your memory has the type" in (ROOT / "BOT-STEP.md").read_text()


def test_M3_old_exports_never_swept_in(tmp_path):
    env = make_world(tmp_path)
    ws = Path(env["BMX_WORKSPACE"])
    old = ws / "test-bot" / "old-export"
    (old / "work").mkdir(parents=True)
    (old / "work/state.json").write_text("{}")
    (ws / "test-bot" / "notes.md").write_text(ZD)
    out = tmp_path / "out"
    r = run(env, A1, str(out))
    assert "folders: migration=" in r.stdout
    assert "old_export_or_scratch" in (out / "work/test-bot/pass1/EXCLUDED.tsv").read_text()


def test_M4_allsettled_helper_behaviour(tmp_path):
    script = tmp_path / "t.mjs"
    script.write_text(
        f"import {{ runBatched }} from '{(ROOT / 'tools/bot-step-batch.mjs').as_posix()}';\n"
        "const seen = {}; const worker = async (x) => { seen[x] = (seen[x]||0)+1;\n"
        "  if (x === 3 && seen[x] === 1) throw new Error('flaky'); if (x === 5) throw new Error('down'); return x*2; };\n"
        "const r = await runBatched([...Array(20).keys()], worker, {size: 8, retries: 1});\n"
        "console.log(JSON.stringify({ok: r.results.filter(v => v !== undefined).length, failed: r.failed.map(f=>f.index), tries3: seen[3]}));\n")
    res = subprocess.run(["node", str(script)], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr
    assert json.loads(res.stdout) == {"ok": 19, "failed": [5], "tries3": 2}


ROOM = "00000000-room-4000-8000-000000000001"


def test_M5_briarwood_room_skipped(tmp_path):
    env = make_world(tmp_path)
    (Path(env["BMX_CONFIG"]) / "rooms.txt").write_text("# test room\n" + ROOM + "\n")
    make_agent(Path(env["BMX_AGENTS"]), ROOM, "The Briarwood Bakery 🧁")
    assert "\troom\t" in [ln for ln in run(env, "--list").stdout.splitlines() if "briarwood" in ln][0]
    r = run(env, ROOM, str(tmp_path / "o"))
    assert r.returncode == 64 and "room" in r.stderr
    out = tmp_path / "team"
    assert run(env, "--team", str(out)).returncode == 2
    assert not (out / "work/the-briarwood-bakery").exists()
