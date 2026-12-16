"""0.4.5: a reload doesn't rename existing facts; mismatches are logged in name_mismatches. Synthetic only."""
from bmexport import exporter as ex


def test_reload_note_in_memory_names_step():
    step = ex.memory_meta_step({"bot": {"kind": "bot"}, "files": [{"path": "memory/workstream.jsonl"}]})
    assert "## Workstream and world names" in step
    assert "skipped and not renamed" in step and "`name_mismatches`" in step
    assert "change nothing" in step and "ask you to move those facts" in step
    assert step.index("`derived_names`") < step.index("`name_mismatches`")
    assert ex.memory_meta_step({"bot": {"kind": "shared_memory"}, "files": []}) == ""


def test_reload_note_reaches_bot_pack_prompt():
    prompt = ex.identity_load_steps({"bot": {"kind": "bot"}, "files": [{"path": "memory/workstream.jsonl"}]})
    assert ex.RELOAD_NAME_NOTE in prompt and tuple(map(int, ex.EXPORTER_VERSION.split("."))) >= (0, 4, 5)
