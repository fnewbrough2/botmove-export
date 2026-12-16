from pathlib import Path

from botmove.denylist import deny_reason
from botmove.scrub import redact_text, scan_reasons


def test_personal_sentence_is_not_a_secret():
    text = "The owner has a sibling who likes long walks on Sundays. The word password is not a secret by itself."
    assert scan_reasons(text) == []


def test_secret_patterns_are_named_and_not_returned():
    samples = {
        "openai_style_key": "An old note contains the key sk-FAKEKEYONLY0000000000NOTREAL today.",
        "github_token": "token ghp_FAKEGITHUBTOKEN000000 was pasted",
        "aws_access_key": "key AKIAFAKEAWSKEY000000",
        "slack_token": "token xoxb-FAKE-SLACK-TOKEN",
        "bearer_token": "Authorization bearer abcdefghijklmnop",
        "private_key": "-----BEGIN PRIVATE KEY-----\nFAKEKEYMATERIALONLY\n-----END PRIVATE KEY-----",
        "assignment": "password=hunter2-example",
        "connection_string": "postgres://appuser:app-secret@db.example/app",
        "otp": "verification code 123456",
        "card_number": "The test card 4242424242424242 was typed into a mock form.",
    }
    needles = (
        "sk-FAKEKEYONLY0000000000NOTREAL",
        "ghp_FAKEGITHUBTOKEN000000",
        "AKIAFAKEAWSKEY000000",
        "xoxb-FAKE",
        "abcdefghijklmnop",
        "FAKEKEYMATERIALONLY",
        "hunter2-example",
        "app-secret",
        "123456",
        "4242424242424242",
    )
    for reason, text in samples.items():
        assert reason in scan_reasons(text), reason
        redacted, _reasons = redact_text(text)
        for needle in needles:
            if needle in text:
                assert needle not in redacted


def test_card_redaction_keeps_the_following_word():
    text = "The test card 4242424242424242 was typed into a mock form."
    redacted, reasons = redact_text(text)
    assert reasons == ["card_number"]
    assert " was " in redacted
    assert "4242" not in redacted


def test_deny_list_blocks_secret_paths(tmp_path: Path):
    root = tmp_path / "export"
    secret = root / "files" / ".secrets" / "token.json"
    secret.parent.mkdir(parents=True)
    secret.write_text('{"token":"ghp_FAKEGITHUBTOKEN000000"}\n', encoding="utf-8")
    (root / "files" / "box-secrets.json").write_text("{}\n", encoding="utf-8")
    (root / "files" / "host-secrets.json").write_text("{}\n", encoding="utf-8")
    (root / "files" / "chrome-cookie-seed.json").write_text("{}\n", encoding="utf-8")
    (root / "files" / "teach-queue-key.json").write_text("x\n", encoding="utf-8")
    browser = root / "files" / "chromium-profile" / "User Data" / "Default"
    browser.mkdir(parents=True)
    (browser / "Cookies").write_text("cookie\n", encoding="utf-8")
    (root / "files" / "Cookies").write_text("cookie\n", encoding="utf-8")
    (root / "files" / "Login Data").write_text("x\n", encoding="utf-8")
    (root / "files" / "key4.db").write_text("x\n", encoding="utf-8")
    (root / "files" / "logins.json").write_text("{}\n", encoding="utf-8")
    (root / "files" / ".env").write_text("TOKEN=x\n", encoding="utf-8")
    (root / "files" / "id_rsa").write_text("key\n", encoding="utf-8")
    (root / "files" / "notes.txt").write_text("plain\n", encoding="utf-8")
    link = root / "files" / "shortcut.txt"
    link.symlink_to(".secrets/token.json")
    outside = tmp_path / "outside.txt"
    outside.write_text("MARKER_OUTSIDE\n", encoding="utf-8")
    escape = root / "files" / "escape.txt"
    escape.symlink_to(outside)

    denied = [
        secret,
        root / "files" / "box-secrets.json",
        root / "files" / "host-secrets.json",
        root / "files" / "chrome-cookie-seed.json",
        root / "files" / "teach-queue-key.json",
        browser / "Cookies",
        root / "files" / "Cookies",
        root / "files" / "Login Data",
        root / "files" / "key4.db",
        root / "files" / "logins.json",
        root / "files" / ".env",
        root / "files" / "id_rsa",
        link,
        escape,
    ]
    for path in denied:
        assert deny_reason(path, root), path
    assert deny_reason(root / "files" / "notes.txt", root) is None
    assert deny_reason(escape, root) == "escapes_root"
