# Security

Botmove prepares a pack of memories and files. It is not a place to store secrets, and a pack is not a place to move them.

## What never goes into a pack

The deny-list is part of the tool. A selection cannot turn it off. It is applied after `realpath`, so a symlink cannot point at a secret under a harmless name. A link that resolves outside the export folder is refused.

These are never read into a pack:

- Anything under a `.secrets`, `.ssh`, `.aws`, or `.croc-code` directory
- Browser profile and cookie files, including `Cookies`, `Login Data`, `Local State`, `key4.db`, `logins.json`, and a `User Data` directory
- Secret and token files, including names that contain `token`, JSON files whose names contain `secret`, and `box-secrets.json`, `host-secrets.json`, `chrome-cookie-seed.json`, `teach-queue-key.json`
- `id_rsa*`, `*.pem`, `*.key`, `.env*`, and `.netrc`

Denied paths are listed by path and rule in `logs/scrub-report.json`. Their contents are not copied and are not written into the report.

## Suspected secrets in text

Before packing, and again on the finished pack, Botmove scans memory text, persona text, routine prompts, skill files, and text files that were allowed through.

It looks for private-key blocks, common token shapes (`sk-`, `ghp_`, `AKIA`, `xox*-`, bearer tokens, JWTs), `password=` and `secret=` style assignments, connection strings with a password, card numbers that pass the Luhn check, and one-time codes next to words like "OTP".

A memory fact that matches is **held back**, not edited. `memory/quarantine.tsv` has the id, the type, and the reason. It does not have the text. Logs, the inventory, and the archive report do not print the matched value.

A text file that matches is replaced with a copy where each match is X characters of the same length. The original file is not packed.

A sentence that merely contains a word like "password", or a personal or family fact with no credential in it, is not removed. Holding a fact back on purpose is a selection (`exclude_tags`), and only the count is stored.

If a scan result is a false positive, add its id to `release_ids` in the selection and pack again. The release is recorded by id. The report still does not contain the value.

## Checksums

`MD5SUMS.txt` covers every file in the pack except itself. `botmove verify` recomputes those checksums. `botmove archive` copies the pack, reads every file back from the destination, and compares it to the same list. A mismatch is a failed line in the report and a non-zero exit. Checksums are not a substitute for the secret scan. Both run.

## Credentials stay in their own tools

- Do not put tokens, passwords, or private keys in `botmove.toml`, in a selection file, or in this repository.
- rclone remotes use the config rclone already has on your machine. Botmove only runs `rclone copy` and `rclone lsf`. It does not read or write `rclone.conf`.
- age encryption, if you turn it on, needs a **public** `age1...` recipient. The identity file stays where you generated it. The config may hold the path to that file. It must not hold the secret line from it.
- Encryption is off unless you set it.

If rclone or age prints an error, Botmove redacts secret-shaped text before showing the message.

## What the tool will not do

- It will not write memories into a bot. The target bot saves them.
- It will not send email, post a message, or upload anything except the archive destination you named.
- It will not overwrite an existing pack or an archive folder that already has files.
- It does not make network calls of its own. Cloud copies happen only because you asked `rclone` to do them.

## The repository

This repository is for the tool and for synthetic tests. Do not commit an export, a pack, `botmove.toml`, an age identity, or an rclone config. `tests/test_hygiene.py` rejects a few names and paths that do not belong in a generic tool. The synthetic fixtures contain obvious fake secrets so the scrubber can be tested. Those strings are not real credentials.
