# Botmove one-command exporter: design (v0.4, 12-13 Dec 2026)

**Status:** built and tested (v0.4.0, format bmexport/2). Built on the bot machine (a Grok Bot Linux box). Site-specific names (owner, team, org) come from config/export.toml; see config/export.example.toml.

## 1. Entry point

export-bot.sh <id|slug|name> <out-dir> [--all | --select FILE | --select-dir DIR] [--exclude-private | --aggressive-cleanse] [--include-binaries] [--finalize] [--resume]; also --list, --team <out-dir>, --help. Exit codes 0 / 2 (pending, expected after pass 1) / 1 / 64 usage / 69 no Python. The out-dir is created only after the target and selection validate, and is refused if it sits inside a source root.

## 2. Layout

- Pass 1 builds <out>.tmp and renames it to <out>: work/state.json, work/PENDING.txt, work/selections/<slug>.json, work/<slug>/raw/ (bot writes here), work/<slug>/stage/ (profile, persona sections, avatar, voice, scanned files), work/<slug>/pass1/ reports.
- Finalize builds <out>/.build/exports and renames it to <out>/exports: one folder per source in Botmove's format (bot.json, profile.json, persona.md, memory.jsonl, voice.json, routines.json, skills/, avatar/, files/), the shared source (slug shared, kind shared_memory), .reports/ (EXPORT-MANIFEST.json, RECONNECT.md, REVIEW-HELD.md, selections/, per source EXCLUDED/TRUNCATED/DEDUPE/PROVENANCE/MANIFEST tsv) and MD5SUMS.txt. Raw dumps never ship and are not in MD5SUMS.

## 3. Box vs bot

The box supplies profile, avatar, voice map, attachments, assets, migration files and skill folders. The bot supplies memory (all four types, via recallMemory with a query; no-query calls are refused), totals.json, routines, skill list, persona confirmation, optional marks and connectors, and (optional, only when customized) its profile picture and voice settings, which win over the box's avatar and voice map: see BOT-STEP.md. persona.md is built only from profile.json and persona-confirm.md (0.4.1); migration-folder files never feed it.

## 4. The owner's requirements

- (a) --all keeps everything the secret floor allows. (b) --select takes Botmove's own selection.json (botmove.selection/1). (c) Cut facts (round 2): never shipped as cut text. Recovery searches the own dump, then a lazy index (bmexport/recovery.py) over the bot's migration folder and the recovery sources; a match needs exactly one candidate that starts with the whole canonical cut text (cut labels, trailing ellipsis or (trimmed) stripped); candidates that are themselves cut are ignored; provenance (path@line or JSON path) and old/new ids are recorded. Drafts: recovered text split at sentence ends into facts of 450 chars or less; no-source text trimmed to its last complete sentence (or clause plus a full stop) using only its own words (words_within is enforced at emit). All drafts go to work/recovery/REWRITES.jsonl (approved false, never overwritten) and SIDE-BY-SIDE.md; a fact ships only from an approved rewrite (tags rewritten, rewrite-of:<id>, trimmed-from-cut, group:g-...). Otherwise it is held and listed in TRUNCATED.tsv and HELD-CUT.tsv (id, pack, outcome, rewrite status, likely source location). Botmove classify therefore holds 0. (d) Shared pool: the loader's user_profile facts plus facts two or more bots hold; each bot's other user_profile facts stay in its pack tagged src:own-user-profile; dedupe keeps the newest date and is logged; shared-pool cut facts are reported in the shared TRUNCATED.tsv. No numbered parts: facts of 500 chars or less ship whole (Botmove itself may split 451-500 at pack). (e) Privacy tiers, below.

## 5. Privacy tiers

The tiers are mutually exclusive: give at most one of --exclude-private and --aggressive-cleanse (both is usage error 64). With neither, the default applies.

The owner: "I'd rather we err on the side of bots maintaining the level of personal relationship with me than losing it."

1. Default (no flag): every personal, relationship and family fact ships unchanged. Classes are tags only.
2. --exclude-private (lenient): drops only strong markers: health and medical, finances, explicit family detail, and owner marks. Persona content and facts about how the owner relates to the bots always stay (class relationship), even when they mention health. Anything unsure is work or relationship and stays.
3. --aggressive-cleanse (opt-in, never default; round 13: relax the hold if unsure): drops only what is clearly identifiable as private. Files and copied skill files: classify_file_aggressive (explicit marker line, privacy/classification field, #private tag, private phrases such as "keep this private" or "private note", a folder or file named private/personal; then health terms in a sentence with a first-person cue or a dose, possessive family details, personal finance and account numbers, labelled government IDs, home address, personal phone, consumer email). Memory facts, routines, persona sections and the profile: classify_fact_aggressive (the same categories adapted for facts: third-person cues such as he/his/the owner count, named relatives, explicit "is personal" / "stay private" marks; privacy round 2 and round 13: clinical forms hold without a cue, drug/condition names before an industry word ship, phones need a personal cue, pets are not family, family holds only with a sensitive term (divorce, illness, school pickup ...), saved-card setup holds, "between us" / "off the record" / "don't share this" / bare "confidential" hold, fictional persona backstories ship unless they name the owner). ship_skills applies is_private and owner file marks exactly like collect_file. No "private when unsure", no keyword-anywhere personal-account list, no weak markers; anything else ships as work.

Owner marks and config/privacy-overrides.txt apply in every tier; the more private of a mark and an override wins. Persona and profile are classified by section. Files are classified by content.

## 6. Hard floor (no flag, selection or tier overrides it)

Blocklist on every resolved path part and symlink target (secrets dirs, .env*, id_* keys, .pgpass, rclone.conf, kubeconfig, service-account*.json, cookie/credential/password/vault/token names, *.db). Content scan before copy: Botmove's scrub plus wider patterns (URL credentials, sk-ant-, xai-, Stripe, Google, GitHub, GitLab, PGP and private-key blocks, named secrets) and one level of base64/URL decoding; BOM and UTF-16 aware; files over 5 MB scanned in chunks; pptx/docx/xlsx/zip members scanned; unreadable files held. Transcripts, conversation blobs and store-db-kv are never copied. The final scan over exports fails the build on any hit or unreadable file. Secrets are never printed and no credential is changed; held items are listed by name with reconnect notes, and sources are never edited. Round 2: also creds/, keys/, kube/, .terraform/, *.ppk, *.tfstate*, *.tfvars, .s3cfg, .boto, _netrc/.netrc and hard-linked files. Patterns: plain-English 'X's password is Y', unquoted YAML/assignments incl. PWD=/pw:, Basic auth (decoded), sk-proj-/sk-or-/hf_/xapp-/xox/npm_ tokens, URL-safe base64, hex and double-layer encodings, short one-time/PIN codes; PDF text streams and PNG text chunks. final_scan covers .reports (names withheld, long tokens hashed; connector lines that look like secrets are held). A failed final scan deletes .build; the swap uses an atomic exchange. Transcripts and memory dumps are held by name (chat/messages/session/*Snapshot.json, memory*/memlog folders) and by content (chat-turn lines, role/tool JSON, prompt-snapshot keys, memory_context). work/ holds raw dumps and DO-NOT-SHIP.txt; ship only exports/.

## 6b. Round 3 (13 Dec 2026, the reviewer's evasion probes)

- Every scan (files, memory, persona, routines, reports) runs on the raw text and then on a normalised copy: NFKC, zero-width characters stripped, JSON \\u/\\x escapes and XML/HTML entities decoded, and tokens rejoined across line breaks (for the rejoined copy only token patterns count, not entropy or card numbers).
- Key/value structure: a header cell, key cell or line naming a secret (password, passphrase, token, API key, secret, credentials...) makes the next cell, column or line a secret value (CSV, TSV, Markdown tables, extracted xlsx rows). Single-word values need a digit, symbol, mixed case or 12+ characters; multi-word values count unless they read as prose.
- Office files: text extracted with the runs of each paragraph or cell joined; xlsx cells resolved against shared strings, one row per line.
- Type by magic bytes at any size: gzip, zlib, bz2, xz, zip/jar, tar, PDF, PNG. Compressed content is decompressed with size (256 MB) and ratio (1000:1) limits, or held; 7z, rar, zstd, lz4, lzip and compress are held as unscannable. Compressed content is never scanned as raw chunks.
- Path names are scanned in collect_file and final_scan, and MD5SUMS.txt is scanned after it is written (a hit removes .build and ships nothing).
- Patterns: mysql/mariadb/psql -p<value> (non-numeric), curl/wget -u user:pass, sshpass -p, --password/--token/--secret flags, 'login/credentials: user / pass', bare 'password:'/'passphrase:' lines (no prose exception), multi-word passphrases, names like PGPASSWORD, base32 decoded last.
- Files marked as local-only review copies (for example a SIDE-BY-SIDE.md sent in chat and saved as an attachment) are not copied (local-only-review).

## 6c. Botmove split threshold

Design decision: 500, to match the 500-char rule. tools/botmove500.py runs Botmove with pipeline.split_text replaced in memory (limit 500), so vendor/ is untouched (no PATCHES.md needed). Facts of 451-500 chars pack as one fact with no part label; finalize prints facts-451-500 per pack.

## 6d. Memory-length hard rule (0.4.6, TEMPORARY workaround)

Design decision: every exported bot (template, backup or migration) carries the under-500-character memory rule as a hard rule, both as a memory fact and in the load steps; it stays until long facts are no longer cut (memory facts of 500+ characters have been observed being cut off at 500). Everything lives in src/bmexport/memrule.py: `MEMORY_FACT_MAX_CHARS = 500` (facts must be strictly under it) and `ENFORCE_MEMORY_LENGTH_RULE = True` are the one config spot; `--no-memory-length-rule` (pass 1, saved in state opts; botmove500 strips it from argv) and `BMX_MEMORY_LENGTH_RULE=off` turn it off per run. Hooks: exporter.emit splits 500+ facts (memrule.split_fact: whole sentences grouped under the limit, a single long sentence cut at clause breaks, all words kept), ensure_rule_line adds the behavior rule fact after selection, check_memory_length refuses to ship a 500+ fact, render_load_prompt inserts Step 0b after Step 0; tools/botmove500.py replaces split_text with memrule.split_fact, wraps classify (rule fact added, or put back if the selection or shared dedupe dropped it; counts stay balanced), wraps _manifest (`memory_length_rule`) and verify_pack (memrule.check_pack). When the platform stores long memories, flip the constant, then delete memrule.py, these hooks and the 0.4.6 tests (tests/test_round19_memory_rule.py, the rule_on case in test_rewrite_pass.py).

## 6e. Memory-length probe (0.4.7)

Design decision: a built-in check to see whether long facts are still cut. memrule.canary_text() is a deterministic ~800-character test fact: marker "BOTMOVE MEMORY-LENGTH TEST FACT", "not a real memory", `len=<n> sha=<10 hex of the body>` header, numbered filler sentences, end marker; ASCII without &, < or >. pending() writes work/MEMORY-LENGTH-PROBE.md (test fact plus steps) and lists the optional raw/memory-length-probe.jsonl. BOT-STEP.md section 0: save once, recall with the marker, write what came back, forget, then dump. run_finalize calls run_memory_probe right after validate_inputs: per bot it judges the probe file (else a copy left in memory-raw.jsonl; HTML escapes undone), drops every canary from the facts, and records status, lengths, cut_at and source. probe_overall: STILL CUTTING beats CHANGED beats FIXED beats NOT TESTED. The result goes to EXPORT-MANIFEST.json `memory_length_probe` and the printed summary. It is report-only: FIXED never changes ENFORCE_MEMORY_LENGTH_RULE. Never-ships guards: check_memory_length raises if a canary reaches the export; botmove500 classify_rule drops canaries; memrule.check_pack (verify) fails a pack containing one, rule on or off.

## 7. Checksums

MD5SUMS.txt over exports (excluding itself), verified with md5sum -c. vendor/ is read-only and checked against vendor/botmove-test-bundle.zip by test_V1.

## 8. Tests

tests/test_round2.py: planted-secret leak case under all three tiers (with and without --include-binaries), round-2 floor, transcript, recovery/rewrite (C1-C5) and robustness tests. tests/test_exporter.py: synthetic boxes, one or more tests per review finding (S1-S3, P1-P7, D1-D7, R1-R7, V1) plus the privacy tiers (T1). tests/test_privacy_regression.py: expected classes for Desmond's v2 export; fails when an id is missing. Run venv/bin/pytest -q tests.
