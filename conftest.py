"""Root conftest: skip the vendored Botmove archive tests that need external tools when those tools are missing.

vendor/ stays byte-for-byte identical to its zip, so the skip lives here instead of in the vendored tests.
"""
import shutil

import pytest

_NEEDS = {
    "test_two_destinations_and_refuse_overwrite": ("rclone",),
    "test_real_rclone_local_remote": ("rclone",),
    "test_age_round_trip_hides_plaintext": ("age", "age-keygen"),
}


def pytest_collection_modifyitems(config, items):
    for item in items:
        tools = _NEEDS.get(getattr(item, "originalname", None) or item.name)
        if not tools or "botmove-test-bundle" not in str(item.fspath):
            continue
        missing = [t for t in tools if shutil.which(t) is None]
        if missing:
            item.add_marker(pytest.mark.skip(reason="needs " + ", ".join(missing) + " installed"))
