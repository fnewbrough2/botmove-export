# Security policy

This tool handles assistant memory, which can hold personal and confidential information. Please treat reports
with the same care.

## Reporting a vulnerability

- For anything that could leak a secret or private data (a credential that ships, a privacy hold that can be
  bypassed, a scan that can be evaded), **do not open a public issue**. Use the repository's private
  vulnerability reporting ("Security" tab, "Report a vulnerability") so maintainers can fix it first.
- For ordinary bugs, open a normal issue.
- We aim to acknowledge reports within 7 days.

## No real data in reports

- Never paste real memory facts, exports, packages, LOAD-PROMPTs, SIDE-BY-SIDE tables, logs or reports from a
  real bot into an issue, pull request or test.
- Reproduce with **synthetic** text: invented names, fake keys built in code (for example `"ghp_" + "x" * 36`),
  test card numbers such as 4111 1111 1111 1111.
- Report fact ids and rule names (`held:cut-no-source`, `card_number`) instead of the text they refer to.
- If you accidentally posted real data, delete it and tell the maintainers so it can be purged.

## What the tool promises

- Secrets never ship, under any flag. Suspected secrets are held and listed by name or id, never by value.
- Nothing is edited at the source; the exporter only reads.
- See [README.md](README.md) ("Never exported") and [vendor/botmove-test-bundle/SECURITY.md](vendor/botmove-test-bundle/SECURITY.md).
