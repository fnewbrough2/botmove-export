"""Paths that are never read into a pack.

The deny-list wins over any allow-list. It is applied after ``realpath``,
so a symlink cannot point at a secret and slip through under a harmless name.
"""

from __future__ import annotations

from pathlib import Path

# Directory names, matched against every component of the resolved path.
DENY_DIR_NAMES = {
    ".secrets",
    ".ssh",
    ".aws",
    ".croc-code",
    "user data",
    "userdata",
}

# Exact filenames. Compared in lower case.
DENY_FILE_NAMES = {
    "box-secrets.json",
    "host-secrets.json",
    "chrome-cookie-seed.json",
    "teach-queue-key.json",
    "cookies",
    "login data",
    "logindata",
    "local state",
    "localstate",
    "key4.db",
    "logins.json",
    ".netrc",
}

BROWSER_DIR_NAMES = {
    "chrome",
    "chromium",
    "google-chrome",
    "firefox",
    "mozilla",
    "microsoft-edge",
    "edge",
}


def reason_for_parts(parts: list[str]) -> str | None:
    """Return a rule name for a path's components, or None when it may be packed."""
    if not parts:
        return None
    lowered = [part.lower() for part in parts]
    name = lowered[-1]
    for part in lowered:
        if part in DENY_DIR_NAMES:
            return f"deny_dir:{part}"
    if name in DENY_FILE_NAMES:
        return f"deny_file:{name}"
    if "token" in name:
        return "deny_name:token"
    if name.endswith(".json") and "secret" in name:
        return "deny_name:secret_json"
    if name.endswith((".pem", ".key")):
        return "deny_name:key_material"
    if name.startswith("id_rsa") or name.startswith(".env"):
        return "deny_name:credential"
    if set(lowered) & BROWSER_DIR_NAMES and (
        set(lowered) & DENY_DIR_NAMES or name in DENY_FILE_NAMES or "profile" in lowered
    ):
        return "deny_browser_profile"
    return None


def deny_reason(path: Path, root: Path | None = None) -> str | None:
    """Return a rule name when ``path`` must not be packed.

    Symlinks are resolved first. A target outside ``root`` is denied even
    when the link's own name looks harmless.
    """
    try:
        resolved = path.resolve(strict=False)
    except OSError:
        return "unreadable"
    if not resolved.exists():
        return reason_for_parts(list(path.parts)) or "unreadable"
    if root is not None:
        try:
            resolved.relative_to(root.resolve())
        except ValueError:
            return "escapes_root"
    return reason_for_parts(list(resolved.parts))
