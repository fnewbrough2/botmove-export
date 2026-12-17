# botmove-export

Export a Grok Bot's memory, persona, routines, skills and files from its Linux box into a package that a **new, empty bot** can load. It builds on [Botmove](vendor/botmove-test-bundle/README.md) (bundled under MIT), which packs, verifies and writes the load prompts.

> **Community tool, not an official Grok Bot or xAI product.** Released under the MIT License and provided "as is", without warranty of any kind. Review every package before you load it; you are responsible for what you export and share.

## Start here

New to this? The short version:

1. **Where it runs.** On the Grok Bot's own Linux box (the bot's shell). It expects the standard box layout: bots under `/home/box/agent-data/agents` and work files under `/workspace`. Different layout? Set `BMX_AGENTS`, `BMX_SKILL_DIRS` and `BMX_WORKSPACE`.
2. **Easiest route.** Install [skill/SKILL.md](skill/SKILL.md) as a skill on the bot you want to export and ask it to run the export; it walks through every step below.
3. **The flow.** (a) Pass 1: `bash export-bot.sh <bot> <out-dir> --all` (exit code 2 is expected). (b) Bot step: the bot follows [BOT-STEP.md](BOT-STEP.md) and dumps its memory, routines, skills and persona. (c) Finalize: `--finalize` builds the export and a side-by-side review of anything it had to rebuild; you approve and rerun. (d) Pack and verify with `tools/botmove500.py`. (e) Load: give the LOAD-PROMPT to a **brand-new, empty bot**.
4. **Step 0, the fresh-bot check.** Every LOAD-PROMPT starts by making the loading bot stop if it already has its own persona or memories. Packages are meant for a new bot that becomes the exported bot; identities are never merged.
5. **The 500-character memory rule and probe.** Memory facts have been observed cut at 500 characters, so by default every package carries a rule that keeps facts strictly under 500 characters (target 450 or fewer). A fact of 500 or more is held until it is split in memory first (`--split-at-export` is the legacy opt-in and tags those parts unreviewed). A cut marker, or a mid-word ending longer than 120 characters, is held too. Turn the rule off per run with `--no-memory-length-rule` or `BMX_MEMORY_LENGTH_RULE=off`. To check whether long facts are still cut, run `bash export-bot.sh --probe-memory-length` (or let the bot step run the probe); it reports FIXED, STILL CUTTING or NOT TESTED and never turns the rule off by itself. Before the bot step, in a separate turn, lint memory and split any long or cut fact; the dump itself stays verbatim.
6. **Limitations.** Secret and privacy detection is pattern-based and can miss things or over-hold; see [KNOWN-ISSUES.md](KNOWN-ISSUES.md). Nothing is ever deleted or edited at the source.

What it does:

- **Secrets never ship.** A path blocklist and a content scan (including inside Office files, archives and encoded text) hold credentials under every flag; held items are listed by name or id, never by value.
- **Privacy tiers.** Ship everything personal (default), drop only strong private markers, or opt in to an aggressive cleanse.
- **Cut memories are rebuilt, not shipped cut.** Truncated facts are held until a rewrite is approved by the owner in a side-by-side review.
- **Other-bot rule.** A single-bot export leaves out other bots' own memories, flagging anything unclear.
- **Step 0 fresh-bot check.** Every load prompt starts by making the loading bot stop if it already has its own persona or memories (its own behavior, workstream or world memories, or a non-empty description; the owner's shared user_profile facts and a bare placeholder name don't count); identities are never merged.
- **Picture and voice from the bot itself.** The bot copies its custom profile picture and reads its voice settings during the bot step, so any Grok Bot can carry them over; a bot with the defaults is skipped silently.
- **Final scan** of the finished package, with MD5 checksums.

Version 0.4.8 (format bmexport/2). Docs: [GUIDE-LINUX.md](GUIDE-LINUX.md) (step by step), [BOT-STEP.md](BOT-STEP.md) (the bot's part), [skill/SKILL.md](skill/SKILL.md) (a Grok Bot skill that walks a bot through the whole export), [DESIGN.md](DESIGN.md), [KNOWN-ISSUES.md](KNOWN-ISSUES.md).

## Configure

Copy config/export.example.toml to config/export.toml and fill in the owner's names, the team's bot first names, company/product names and any extra privacy terms. Optional: config/rooms.txt, config/privacy-overrides.txt, config/held-cut-locations.txt (see the *.example.txt files). All of these are git-ignored. The other-bot rule for single-bot exports reads the team roster from the bot list on the box (BMX_AGENTS), not from config. Paths can be overridden with BMX_AGENTS, BMX_SKILL_DIRS, BMX_WORKSPACE, BMX_CONFIG and BMX_SETTINGS.

## Quick start

Python 3.11 or newer; no packages needed to run. Optional: zstd.

```
git clone <this repo> && cd botmove-export
cp config/export.example.toml config/export.toml   # then edit it
bash export-bot.sh --list                                   # agents: id, slug, bot/room, name
bash export-bot.sh jane-roe /path/out --all            # pass 1 (exit 2 is expected)
#   ...the bot follows BOT-STEP.md and writes /path/out/work/jane-roe/raw/...
bash export-bot.sh jane-roe /path/out --finalize       # review build; rerun after the owner approves the side-by-side
```

Pass 1 prints the folders it matched. Folders are matched by slug, then by first name only when exactly one folder is named <first> or starts with <first>-; `workspace=none (first-name-ambiguous)` means several folders matched the first name, so none was used (nothing is guessed). Rename the right folder to the bot's slug to include it.

Targets: agent id, slug, profile name, or first name when unique. --team exports every bot except group-chat rooms (config/rooms.txt).

## Privacy tiers

Pick at most one tier flag: --exclude-private and --aggressive-cleanse are mutually exclusive (usage error, exit 64, if both are given). The secret floor applies under every tier on its own.

Default policy: keep the bots' personal relationship with their owner rather than lose it.

| Flag | What drops | When unsure |
|---|---|---|
| (none, default) | nothing: every personal, relationship and family fact ships unchanged | ships |
| --exclude-private | only strong markers: health and medical, finances, explicit family detail, owner marks. How the owner relates to the bots and their personas always stays | ships (tagged work or relationship) |
| --aggressive-cleanse | only what is clearly identifiable as private, in facts, routines, persona/profile, files and skill files: explicit private/personal marks (marker line such as "Private" or "Confidential - personal", privacy/classification field, #private tag, "keep this private", "private note", a folder named private/personal), and clear personal categories: health details (clinical readings such as BP/A1C/lab numbers, "diagnosed with", dose changes and mental-health check-ins always; drug and condition names only with a personal cue or a dose, never before an industry word such as portfolio/market/platform), a family member's details in files (in facts only clearly sensitive family details such as divorce, illness or a child's school; harmless family memories ship), saved payment-card setup in facts, private markers in facts ("between us", "off the record", "don't share this", any "confidential"), a "personal" handle; fictional bot persona backstories ship; personal finance (salary, mortgage, personal/household budget, account numbers), home address, personal phone (with a personal cue, so a switchboard number ships), consumer email, labelled government ID. Copied skills drop under --exclude-private / --aggressive-cleanse exactly like files (a private SKILL.md drops the whole skill; owner file marks apply). No keyword-anywhere, file-name or entropy rules (relax the hold if unsure) | ships. Opt-in only, never default |

Every item carries privacy:<class>; droppable ones also carry private.

Cut (truncated) memory facts never ship as cut text (they are held until rebuilt properly). The exporter looks for the full text on the box (the bot's own dump, its migration folder, and config/recovery-sources.txt or BMX_RECOVERY_SOURCES); a match counts only when exactly one source starts with the whole cut text. Recovered text is drafted into standalone facts of 450 characters or less. When no full source exists, the surviving part is trimmed to its last complete idea, adding nothing (the exporter refuses any rewrite of a cut fact that uses words not in the cut text). Every draft lands in <out>/work/recovery/REWRITES.jsonl with "approved": false and in the local review table <out>/work/recovery/SIDE-BY-SIDE.md (never shipped). Until the owner sets "approved": true and reruns --finalize, the fact is held under every flag (EXCLUDED.tsv held:cut-no-source / held:recovered-awaiting-approval / held:needs-approved-rewrite / held:maybe-truncated / held:split-in-memory-first) and listed by id with its likely off-box source location in .reports/<slug>/HELD-CUT.tsv (locations: config/held-cut-locations.txt). A cut marker such as `[text cut off in source]` or `[truncated]` is a cut at any length. A fact longer than 120 characters that ends mid-word or without final punctuation is held as maybe-truncated until the owner releases it with an approved rewrite. No numbered parts: facts strictly under 500 characters ship whole (451-499 is a warning toward the 450 target). A fact of 500 or more is held so it can be split in memory first. Facts about how the owner relates to the bots stay under --exclude-private even when they mention health.

## Never exported, under any flag

Credentials, API keys, tokens, .env files, SSH/PGP keys, cookies, browser profiles, saved logins, vault contents, card data (path blocklist on every path part and symlink target, content scan before copy including inside pptx/docx/xlsx, BOM/UTF-16, files over 5 MB in chunks, base64/URL-decoded rescans). Unreadable files are held. Transcripts, transcript excerpts, conversation blobs, store-db-kv dumps, private memory backups (journal or memory shards) editor backup files (*.bak, *.bak-*) and backup folders (backup, backups, pre-update-backup, *-backup, backup-*) are never copied. Migration identity/ files (and the same files in staging folders such as incoming/, inbox/, staging/, import(s)/, intake/ and restore(d)/) that the persona allowlist and the bot-supplied picture and voice replace (IDENTITY-CHECKLIST.md, SETTINGS.md, profile/profile.json, profile/settings.json, VOICE-CONFIG.md, EMAIL-IDENTITY.md, PAGES.md, voice-map.md) are held as identity:superseded. Every one of these holds is counted in pass 1's "held by rule" line and listed in EXCLUDED.tsv. persona.md is built only from an allowlist: the profile name, title and description plus the bot's own persona-confirm.md (at most 30 lines); it never reads migration-folder files. Held items are listed by name in exports/.reports/RECONNECT.md and REVIEW-HELD.md; nothing is ever edited at source.

## Packaging and loading

- **Headless packaging (no browser).** finalize writes the --all selections to `OUT/exports/.reports/selections/` (`shared.json` and `<slug>.json`). Feed them straight to the wrapper; selector.html is only needed to narrow a selection:
  ```
  python3 tools/botmove500.py pack --exports OUT/exports --selection OUT/exports/.reports/selections/shared.json --out PACKS
  python3 tools/botmove500.py verify PACKS/shared-YYYYMMDD
  python3 tools/botmove500.py pack --exports OUT/exports --selection OUT/exports/.reports/selections/<slug>.json --out PACKS --shared-pack PACKS/shared-YYYYMMDD
  python3 tools/botmove500.py verify PACKS/<slug>-YYYYMMDD
  ```
- **`approve` is optional.** `botmove500.py approve PACK --text "approve load for <slug>"` only records the owner's typed approval in manifest.json (`owner_gate`) and rewrites MD5SUMS.txt. Neither verify nor the LOAD-PROMPT checks it, so it isn't needed before loading; if you use it, run verify again afterwards.
- **Same account: skip the shared pack.** When the new bot is created on the same account the bots were exported from, the owner's facts already exist there, so don't load the shared pack (its LOAD-PROMPT says so). Load it only on a different account.
- **Memory-length hard rule (0.4.6, TEMPORARY).** Design decision: every exported bot carries the under-500-character memory rule as a hard rule, so it follows it from the moment it is imported. This is a workaround: memory facts of 500+ characters have been observed being cut off at 500 characters; it stays on by default until that no longer happens, then gets retired. While on: (a) every package's memory gets the hard-rule behavior fact (deduped if one exists; added after selection and privacy, and put back at pack time if a selection or the shared-pack dedupe dropped it); (b) every LOAD-PROMPT gets "Step 0b: Hard rule, memory length" right after Step 0 (adopt the rule, save the fact, keep every future memory strictly under 500 characters with a target of 450 or fewer, in force until the owner says the issue is fixed). Step 0b also gates the load: before saving each fact, check it is strictly under 500 characters and not cut; if it fails, do not save it, list its id under `held_length` in the load report, and tell the owner; (c) a fact of 500 characters or more is held (`held:split-in-memory-first`) and listed in `.reports/<slug>/SPLIT-IN-MEMORY.tsv` and the finalize fix list, so it is captured and split in memory before the next export. `--split-at-export` (pass 1, legacy dumps only) is the opt-in that still splits at export time; those parts are tagged `unreviewed` and logged in `.reports/<slug>/LENGTH-SPLITS.tsv`, EXPORT-MANIFEST.json and the pack's `manifest.json` `memory_length_rule` / `memory/split-map.tsv`; (d) `botmove500.py verify` (and the check after `pack`) fails a pack with no rule fact, no Step 0b, any fact of 500 or more, a cut marker, or a mid-word / unpunctuated ending. Finalize reports `facts_451_499` (warning), `facts_500_plus` (must be 0) and `facts_cut_marker` (must be 0). **To retire it:** set `ENFORCE_MEMORY_LENGTH_RULE = False` in `src/bmexport/memrule.py` (the one config spot, with `MEMORY_FACT_MAX_CHARS = 500`), or per run pass `--no-memory-length-rule` (export pass 1; botmove500 pack/verify) or set `BMX_MEMORY_LENGTH_RULE=off`.
- **Memory-length probe (0.4.7): is the platform still cutting facts at 500?** A built-in check shows whether long facts are still being cut. Pass 1 writes `OUT/work/MEMORY-LENGTH-PROBE.md` with a deterministic test fact (canary) of about 800 characters, plainly labelled as a test, with its own length, a short hash and an end marker, in plain ASCII with nothing that gets HTML-escaped. BOT-STEP.md section 0 has the bot save it once, read it back into `raw/memory-length-probe.jsonl` and forget it, before the memory dump. finalize reports **FIXED** (came back whole, length and hash match), **STILL CUTTING** (cut at N characters), **NOT TESTED** (no canary) or **CHANGED** (altered, not simply cut), in the end-of-run summary and EXPORT-MANIFEST.json `memory_length_probe` (overall plus per bot). FIXED never turns the rule off; it only says the platform looks fixed and how to retire the rule if the owner chooses. The canary is dropped from the facts (also a copy left in memory-raw.jsonl), so it never ships, splits or trips the 500+ checks; the pack stage drops it too, and verify fails a pack that contains it. Standalone: `export-bot.sh --probe-memory-length` prints the test fact and steps; `export-bot.sh --probe-memory-length FILE` or `botmove500.py probe-memory-length FILE` judges a file.
- **Pack strictly under 500, not at 450.** The bundled Botmove README says facts over 450 characters are split. tools/botmove500.py keeps a fact strictly under 500 characters as one fact (451-499 is a warning toward the 450 target) and does not split a fact of 500 or more unless `--split-at-export` is set. vendor/ is kept byte-for-byte identical to its zip (a test checks this), so its README is not edited.
- **Voice packaging (optional; only for setups that render audio with a `speak.sh` script and a `voice-map.md`; skipped when `voices_dir` is unset).** Set `voices_dir` under [export] in config/export.toml to the folder that holds the speech setup (`voice-map.md`, `speak.sh`, `<slug>-intro.mp3`); `voice_map` then defaults to `<voices_dir>/voice-map.md`. For each exported bot (matched by slug, then first name) the bot pack gets a `voice/` folder: `voice-map-row.md` (its row, with the line number), `speak-entry.json` (engine, voice, pitch, rate, fallback, and the verbatim speak.sh line), `<slug>-intro.mp3` if it exists, and `in-app-voice.json` when the bot step captured the app's voice. Every file is scanned, listed in MANIFEST.tsv and MD5SUMS.txt, and carried into the pack by tools/botmove500.py (vendor/ unchanged). The LOAD-PROMPT's Voice step has the loader add the speak.sh entry and voice-map row to the receiving setup's voices folder (never overwriting a different existing entry without asking the owner), copy the intro sample, and set the in-app voice with its voice-settings tool if one was captured. With no row in voices_dir, the exporter looks for voice-map.md in the bot's migration copy. All of voice/ except in-app-voice.json is labelled "scripted audio (edge-tts) only": edge-tts and Kokoro names are never used as the app call voice (altair, ara, eve and so on), which comes only from the bot's own read in a turn the owner starts.
- **What a bot pack's LOAD-PROMPT asks for**, after Step 0 and the memory load: save workstream and world facts with the `meta` on each line (or derive a short title and log it in load-report.json under `derived_names`), set the profile name, title and description from `profile/profile.json` with the bot's profile tool, set the picture and voice only when the pack has them (otherwise "none found, stays default"), and restore the speech setup in the Voice step.

## Exit codes

0 done, 2 waiting on the bot-side step (expected after pass 1), 1 error, 64 usage error, 69 Python missing.

## Tests

python3 -m venv .venv && .venv/bin/pip install pytest && .venv/bin/python -m pytest -q tests

The tests use synthetic data only and point BMX_SETTINGS at tests/fixtures/export.test.toml. In the vendor tests (vendor/botmove-test-bundle/tests), three archive tests need rclone and age; set BOTMOVE_BANNED_WORDS (comma-separated) to make its hygiene test check for your own names.

## Known issues

See [KNOWN-ISSUES.md](KNOWN-ISSUES.md).

## Contributing and security

See [CONTRIBUTING.md](CONTRIBUTING.md). Report vulnerabilities privately as described in [SECURITY.md](SECURITY.md), and never put real memory data in an issue.

## License

MIT, see [LICENSE](LICENSE). The bundled Botmove code keeps its own MIT notice; see [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
