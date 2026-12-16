# Third-party notices

This repository's own code (everything outside `vendor/`) is under the MIT License in [LICENSE](LICENSE).

## Bundled: Botmove

`vendor/botmove-test-bundle/` (and the identical `vendor/botmove-test-bundle.zip`) is Botmove 0.1.0,
Copyright (c) 2026 Botmove contributors, released under the MIT License. Its full notice is kept unchanged in
[vendor/botmove-test-bundle/LICENSE](vendor/botmove-test-bundle/LICENSE).

Local change: `vendor/botmove-test-bundle/tests/test_hygiene.py` reads its banned-word list from the
`BOTMOVE_BANNED_WORDS` environment variable instead of a hard-coded list; the zip was rebuilt with only that file
changed and `vendor/MD5SUMS.txt` updated. No other vendored file was modified.

## Not bundled: Python packages used by the tests

Nothing below is redistributed here; install them yourself (`pip install pytest`). Versions and licenses are read
from the installed package metadata.

| Package | Version checked | License |
|---|---|---|
| pytest | 9.2.0 | MIT |
| pluggy | 1.7.0 | MIT |
| iniconfig | 2.3.1 | MIT |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause |
| Pygments | 2.21.0 | BSD-2-Clause |

The exporter itself uses only the Python standard library (Python 3.11 or newer).

## Not bundled: optional command-line tools

Called as separate programs when present; none is redistributed here.

| Tool | Used for | License | Source |
|---|---|---|---|
| zstd (Zstandard) | reading .zst archives during scans; packing files | BSD-3-Clause OR GPL-2.0 (dual) | https://github.com/facebook/zstd (LICENSE, COPYING) |
| rclone | optional cloud archive destinations (Botmove) | MIT | https://github.com/rclone/rclone (COPYING) |
| age | optional archive encryption (Botmove) | BSD-3-Clause | https://github.com/FiloSottile/age (LICENSE) |
| md5sum (GNU coreutils) | verifying MD5SUMS.txt | GPL-3.0-or-later | https://www.gnu.org/software/coreutils/ |
