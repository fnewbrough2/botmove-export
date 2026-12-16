import json
import re
import subprocess
from pathlib import Path

from botmove.selection import validate_selection

ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT / "ui" / "selector.html"


def test_page_is_self_contained():
    text = HTML.read_text(encoding="utf-8")
    assert "http://" not in text
    assert "https://" not in text
    assert "fetch(" not in text
    assert 'id="selection-model"' in text
    assert "Shared memory" in text
    assert "destinations" in text
    for label in ("user_profile", "behavior", "workstream", "world", "skills", "routines", "avatar", "voice"):
        assert label in text


def test_selection_model_builds_a_cli_selection():
    html = HTML.read_text(encoding="utf-8")
    model = re.search(r'<script id="selection-model">([\s\S]*?)</script>', html)
    assert model
    program = model.group(1) + """
const source = {
  slug: "shared",
  kind: "shared_memory",
  file_roots: [],
  counts: {}
};
const state = {
  modes: {
    user_profile: "keep", behavior: "keep", workstream: "skip", world: "keep",
    profile: "skip", persona: "skip", skills: "skip", routines: "skip", avatar: "skip", voice: "skip", files: "skip"
  },
  rules: {
    dropSharedCopies: false,
    excludeTags: "private",
    dateFrom: "",
    dateTo: "",
    designatedBot: "guide",
    skipTiedToOldInbox: true
  },
  destinations: ["./archive", "b2:backups/botmove"],
  decidedBy: "owner",
  now: "2026-12-13T00:00:00Z"
};
const selection = BotmoveSelection.build(source, state);
if (BotmoveSelection.validate(selection).length) throw new Error("invalid");
process.stdout.write(JSON.stringify(selection));
"""
    proc = subprocess.run(["node", "-e", program], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr
    selection = json.loads(proc.stdout)
    validate_selection(selection)
    assert selection["source_kind"] == "shared_memory"
    assert selection["shared_memory"]["load_once"] is True
    assert selection["shared_memory"]["designated_bot"] == "guide"
    assert selection["destinations"] == ["./archive", "b2:backups/botmove"]
    assert selection["memory"]["world"]["exclude_tags"] == ["private"]
