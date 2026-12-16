# Contributing

Thanks for helping. A few rules keep this project safe to work on in public.

## Ground rules

1. **Synthetic data only.** Tests, fixtures, examples and bug reports must never contain real memories, real
   names from your own setup, real ids, real paths from your machine, or real credentials. See [SECURITY.md](SECURITY.md).
2. **Secrets never ship.** No change may let a credential into a package under any flag. Changes to the secret
   or privacy rules need tests for both the case that must be held and a nearby case that must ship.
3. **Site-specific names go in config**, not code: owner, team and company names belong in
   `config/export.toml` (see `config/export.example.toml`), read through `src/bmexport/settings.py`.
4. **Don't edit `vendor/`** unless the change is also made upstream in Botmove; `test_V1_vendor_untouched`
   checks the folder against the zip.
5. **Keep the safety steps.** The Step 0 fresh-bot check must stay first in every LOAD-PROMPT, personas are
   never merged, and nothing is finalized for delivery without the owner's explicit approval.

## Development

```
python3 -m venv .venv
.venv/bin/pip install pytest
.venv/bin/python -m pytest -q tests
```

The tests use `tests/fixtures/export.test.toml` (synthetic names). To check that your branch carries none of your own
names, run the vendor hygiene test with your words:

```
BOTMOVE_BANNED_WORDS="yourname,yourcompany" .venv/bin/python -m pytest -q vendor/botmove-test-bundle/tests/test_hygiene.py
```

Three vendor archive tests need `rclone` and `age` installed.

## Pull requests

- One topic per pull request, with tests.
- Describe behaviour changes to holds or privacy classes in the PR text and, if they are accepted edge cases, in
  [KNOWN-ISSUES.md](KNOWN-ISSUES.md).
- By contributing you agree your contribution is licensed under the MIT License ([LICENSE](LICENSE)).
