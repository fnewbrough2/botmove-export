# Changelog

## 0.4.8 (2026-12-17)

- **Hold long and cut facts instead of splitting them at export time.** Memory facts have been observed cut at 500 characters. A fact must be strictly under 500 characters to ship (target 450 or fewer). `REWRITE_TARGET` is 499.
  - A trailing cut, truncated or trimmed marker (`recovery.CUT_LABEL`, including `[text cut off in source]` and `[truncated]`) is a strong cut at any length (`cut_marker`) and never ships.
  - A fact longer than 120 characters that ends mid-word or without final punctuation is `maybe-truncated` and held until the owner releases it with an approved rewrite (`held:maybe-truncated`).
  - A fact of 500 or more characters is held (`held:split-in-memory-first`). Finalize prints a fix list (ids, types and lengths) and writes `.reports/<slug>/SPLIT-IN-MEMORY.tsv`, telling the owner to capture and split those facts in memory before the next export. `--split-at-export` (pass 1 only, legacy dumps) is the opt-in that still splits at export time; those parts are tagged `unreviewed`.
  - Finalize reports `facts_451_499` (warning toward the 450 target), `facts_500_plus` (must be 0) and `facts_cut_marker` (must be 0).
  - `memrule.looks_cut` is shared by the exporter and verify, so verify fails a pack with a cut marker or a mid-word / unpunctuated ending, not only `len >= 500`.
  - LOAD-PROMPT Step 0b checks each fact before it is saved: strictly under 500 characters and not cut. A failure is not saved, is listed under `held_length` in the load report, and is told to the owner. The rule fact names the 450 target and stays under 500 characters.
  - BOT-STEP has a precondition: in a separate turn, before the dump, lint memory and split any long or cut fact. The dump itself stays verbatim.
- Tests: tests/test_memory_length_gates.py; test_rewrite_pass, test_round3 and test_round19 updated for the new boundary.

## 0.4.7 (2026-12-16), first public release

- **Public release prep.** README disclaimer (community tool, MIT, as is, no warranty) and a "Start here" section; design notes made neutral and the 500-character cut described as observed; invented company names in test fixtures; stale selector.png line removed from vendor/MD5SUMS.txt; pytest.ini testpaths = tests; root conftest.py skips the vendored rclone/age archive tests when those tools are missing.

- **Memory-length probe.** A built-in check to see whether memory facts are still observed being cut at 500 characters. Pass 1 writes `work/MEMORY-LENGTH-PROBE.md` with a deterministic ~800-character test fact (plainly labelled, length and short hash in its header, end marker, nothing HTML-escapable). New BOT-STEP.md section 0: save it once, read it back into `raw/memory-length-probe.jsonl`, forget it, then dump. finalize reports FIXED / STILL CUTTING (cut at N) / NOT TESTED (and CHANGED for an altered copy) in the summary and EXPORT-MANIFEST.json `memory_length_probe` (overall plus per bot).
  - Report only: FIXED never turns the memory-length rule off; it says the platform looks fixed and how to retire the rule (memrule.py setting or `--no-memory-length-rule`) if the owner chooses.
  - The canary never ships: finalize drops every copy (probe file or memory-raw.jsonl), the export refuses one, the pack stage drops it, and verify fails a pack containing one (rule on or off). It never splits or trips the 500+ checks.
  - Standalone: `export-bot.sh --probe-memory-length [FILE...]` and `botmove500.py probe-memory-length [FILE...]`.
- Tests: tests/test_round20_memory_probe.py.

## 0.4.6 (unreleased)

- **Memory-length hard rule baked into every export (TEMPORARY).** Every exported bot carries the under-500-character memory rule as a hard rule, so an imported bot follows it from the start. It works around memory facts having been observed cut off at 500 characters and stays on by default until that no longer happens. New `src/bmexport/memrule.py` holds the one config spot (`MEMORY_FACT_MAX_CHARS = 500`, `ENFORCE_MEMORY_LENGTH_RULE = True`); `--no-memory-length-rule` (pass 1, botmove500 pack/verify) or `BMX_MEMORY_LENGTH_RULE=off` turns it off per run.
  - Every package gets the hard-rule behavior fact (under 500 characters; deduped; added after selection and privacy, and put back at pack time if a selection or the shared-pack dedupe dropped it). The rule names the configured owner (else "your owner").
  - Every LOAD-PROMPT gets "Step 0b: Hard rule, memory length" right after Step 0 (Step 0 stays first): adopt the rule, save the fact, keep every future memory under 500 characters, in force until the owner says the issue is fixed.
  - Facts of 500 characters or more were split at sentence breaks into self-contained facts under 500 (never truncated, no part labels) and logged: `.reports/<slug>/LENGTH-SPLITS.tsv`, EXPORT-MANIFEST.json `memory_length_rule`, the pack's manifest.json `memory_length_rule` and `memory/split-map.tsv`. A 500-character approved rewrite, which used to ship whole, was split. Facts over 500 still needed an approved rewrite. Superseded in 0.4.8: those facts are held to be split in memory first unless `--split-at-export` is set.
  - verify (and the check after pack) fails a pack with no rule fact, no Step 0b after Step 0, or any fact of 500+.
- Tests: tests/test_round19_memory_rule.py; test_rewrite_pass covers rule on and off.

## 0.4.5 (unreleased)

- **Reload keeps earlier names.** The r5 load test showed a reload skips facts that already exist, so workstream names a bot made up on an earlier load stay. The bot pack's LOAD-PROMPT "Workstream and world names" step now says so: skipped facts aren't renamed; any saved name that differs from the pack's `meta` name is logged in load-report.json under `name_mismatches` (fact id, type, old name, pack name) without changing anything, and the owner can ask the bot to move those facts.
- Tests: tests/test_round18_reload_names.py.

## 0.4.4 (2026-12-15)

- **Voice packaging.** New optional `[export] voices_dir` (or `BMX_VOICES_DIR`): the speech setup folder with `voice-map.md`, `speak.sh` and `<slug>-intro.mp3`; `voice_map` defaults to `<voices_dir>/voice-map.md`. Each bot pack gets a `voice/` folder with the bot's voice-map row (`voice-map-row.md`, with its line number), its speak.sh entry (`speak-entry.json`: engine, voice, pitch, rate, fallback and the verbatim line), its intro sample, and `in-app-voice.json` when the bot step captured the app's voice. All are scanned (a speak.sh line with a secret is held), listed in MANIFEST.tsv and MD5SUMS.txt, and follow the voice selection. The intro sample moved from `files/voice/` to `voice/`.
- **Voice map found in the migration copy.** When the configured voices folder has no row for the bot, the exporter now tries the voice-map.md copies inside the bot's migration folder (e.g. identity/voice/team-voices/voice-map.md; backup folders skipped), with speak.sh and the intro sample taken from the same folder. The authoritative Kokoro table may list several slugs in one cell; only its Kokoro rows override the edge-tts table. A real run logged "voice: no voice-map row" though the migration copy had one.
- **Scripted audio is not the app call voice.** edge-tts and Kokoro names are never mapped to an in-app voice. `voice.json` now has `label` ("scripted audio (edge-tts) only"), `scripted_audio` and a separate `in_app_voice` that only the bot's own voice-settings read (owner-started turn) fills; a raw voice.json whose id is an edge-tts or Kokoro name is ignored. speak-entry.json and voice-map-row.md carry the same label. BOT-STEP and the LOAD-PROMPT say the app voice read and set work only in a turn the owner starts.
- **Packs carry voice/.** tools/botmove500.py wraps vendor's identity writer to copy the voice/ extras into the pack before hashing and the final scan (text through vendor's redaction, names through its deny-list), so they're in the pack's manifest.json, MD5SUMS.txt and scan. vendor/ is unchanged.
- **Voice step in LOAD-PROMPT.** "Picture and voice" points to a new "Voice" step: add the speak.sh entry and voice-map row to the receiving setup's voices folder (never overwrite a different existing entry without asking the owner), copy the intro sample, and set the in-app voice with the voice-settings tool only if one was captured. No voice: "Voice: none found, stays default". A vanilla bot still gets no section.
- **Leak fix: identity files in staging folders.** The identity:superseded hold now also covers IDENTITY-CHECKLIST.md, SETTINGS.md, profile/profile.json, profile/settings.json, VOICE-CONFIG.md, EMAIL-IDENTITY.md and PAGES.md anywhere under a staging folder of the migration folder (incoming/, inbox/, staging/, import(s)/, intake/, restore(d)/). A real run shipped incoming/IDENTITY-CHECKLIST.md.
- **Step 0 wording.** finalize's printed next steps now state the 0.4.3 Step 0 rule (own behavior/workstream/world memories or a non-empty description; shared user_profile facts and a placeholder name don't count).
- Tests: tests/test_round17_voice.py.

## 0.4.3 (2026-12-15)

Fixes from an end-to-end load test of a 0.4.2 bot pack.

- **Workstream and world names survive.** Pack lines for workstream facts now carry `"meta": {"name": ...}` and world facts `"meta": {"kind": ..., "name": ...}` (they were missing, so the loader had to invent names). The bot step records meta per fact (BOT-STEP.md); when it's missing, the exporter derives it from the library path (`/bot/workstream/<slug>`, `/bot/<kind>/<slug>`). It travels as `meta.kind:`/`meta.name:` tags and tools/botmove500.py writes it into each pack line. With neither, meta is null and the LOAD-PROMPT tells the loader to make a short title and log it under `derived_names` in load-report.json.
- **Profile step.** A bot pack's LOAD-PROMPT now has a "Profile" step: set the profile name, title and description from `profile/profile.json` (already shipped) with "your profile tool", and use `profile/persona.md` as the persona. The "stays default" wording now applies only to picture and voice.
- **Step 0 no longer trips on a shared account.** It counts only the bot's own behavior, workstream and world memories and a non-empty persona description. The owner's shared user_profile facts (a new bot on a shared account already sees them) and a bare placeholder name with no description don't count. Stop, recommend a new bot, owner's explicit confirmation, never merge: unchanged.
- **Same account: skip the shared pack.** The shared pack's LOAD-PROMPT, the printed next steps, README, SKILL.md and GUIDE-LINUX.md say so; load it only on a different account.
- **Picture and voice.** The missing one gets an explicit line, e.g. "Voice: none found, stays default". A vanilla bot (neither) still gets no section.
- **Backup holds in MANIFEST.tsv.** backup-file holds (files and folders) are now also rows with status `not-copied:backup-file`.
- **Final scan: checksum digits.** Digits inside md5/sha digests in MD5SUMS.txt or manifest.json could match the card-number pattern at random and fail a pack (the cause of the intermittent test_r8_every_load_prompt_starts_with_step0 failure). tools/botmove500.py rechecks such a hit with the hex digests blanked; any other hit still fails. vendor/ is unchanged.
- **Docs.** Headless packaging (feed `exports/.reports/selections/*.json` to `botmove500.py pack`, no selector.html) in README, GUIDE-LINUX.md, SKILL.md and the printed next steps. `approve` is optional: it records the owner's typed approval in manifest.json and rewrites MD5SUMS.txt, and nothing checks it before loading. The bundled Botmove README says 450 characters; the wrapper splits at 500 (noted in README and SKILL.md, since vendor/ must stay byte-identical).
- Tests: tests/test_round16_load.py.

## 0.4.2 (2026-12-15)

- **Backup folders are held.** Any folder segment named backup, backups, pre-update-backup, *-backup or backup-* (any case) is held whole as `backup-file` (for example `.../team/ops/pre-update-backup/tmp-files/`). Only folder segments count, so a file such as `backup-strategy.md` still ships.
- **Decision: superseded migration identity/ files are held.** Now that persona.md has an allowlist and the bot supplies its own picture and voice (BOT-STEP.md step 7), these files in the migration folder's identity/ duplicate or conflict with them and are held as `identity:superseded`: IDENTITY-CHECKLIST.md, SETTINGS.md, profile/profile.json, profile/settings.json, VOICE-CONFIG.md, EMAIL-IDENTITY.md and PAGES.md. voice-map.md is held anywhere in the migration folder, because the exporter reads the box's voice map directly. Other identity content (for example certification and exam material) still ships.
- **Every pass-1 hold is visible.** persona-source-dump, private-backup, transcript-excerpts, backup-file and identity:superseded now appear in pass 1's "held by rule" line and in each pack's EXCLUDED.tsv (they were only in MANIFEST.tsv as not-copied).
- **Docs.** BOT-STEP.md step 7: voice settings can only be read in a run the owner started (otherwise write nothing and the exporter falls back to voice-map.md); avatar.jpeg is accepted; the voice.json schema (voice_id required, speed and language optional, is_default/default/customized flags mean "platform default", file ignored); a box avatar.png ships whenever one exists. Step 2: write [] to routines-raw.json and say so when routines can't be listed. README and SKILL.md explain `workspace=none (first-name-ambiguous)`.
- Tests: tests/test_round15_holds.py; tests/test_round8.py now expects a backup/ folder to be held under --include-other-bots too.

## 0.4.1 (2026-12-15)

- **Privacy fix: persona.md no longer copies migration-folder files.** Pass 1 used to read every `identity/persona/*.md` and `thin-facts.md` in the bot's migration folder into persona.md. On a real box that pulled in transcript excerpts and a private memory backup (memories and journal shard), which broke "transcripts are never copied" and skipped the fact-level cut, the other-bot rule and the privacy tiers. persona.md is now built from an allowlist only: profile name, title and description, plus the bot's own `persona-confirm.md` (first 30 non-blank lines; sections that look like transcripts or backups are held). Persona sections staged by a 0.4.0 pass 1 are ignored and listed as `persona:not-allowlisted` in EXCLUDED.tsv.
- **The same files are held as files too.** `files/migration/<slug>/identity/persona/` is not copied (`persona-source-dump`), and any text file with a transcript-excerpt heading or a SearchTranscripts/readTranscript dump (`transcript-excerpts`) or a private memory backup (`private-backup`) is not copied.
- **Backup files no longer ship.** `*.bak` and `*.bak-*` files (for example `.pronunciation.json.bak-2053`) are held as `backup-file` and listed in EXCLUDED.tsv.
- **Picture and voice come from the bot.** New optional bot-step files `avatar.png`/`avatar.jpg` (copied with the bot's profile-picture tool) and `voice.json` (read with its voice-settings tool), written only when customized. The exporter prefers them over the box's agent-folder avatar and voice-map.md, then falls back to those, then to none. The avatar is scanned like any other avatar file. A bot pack's LOAD-PROMPT gets a "Picture and voice" step only when the pack ships a customized picture or voice; vanilla bots are skipped silently.
- Regression tests on synthetic data (tests/test_round14_persona_allowlist.py, tests/test_round14_bot_media.py).

## 0.4.0 (first public release)

- One-command exporter (export-bot.sh) on top of Botmove 0.1.0 (bundled, MIT).
- Secret floor under every flag, privacy tiers, cut-memory recovery with owner-approved rewrites, other-bot rule, Step 0 fresh-bot check in every load prompt, final scan.
- Site-specific names (owner, team, organisation) moved to config/export.toml.
- Grok Bot skill in skill/SKILL.md.
