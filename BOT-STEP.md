# BOT-STEP: Botmove self-export (the part only the bot can do)

## Precondition (a separate turn, before this step)

Memory facts have been observed cut at 500 characters. Before you run this step, in a separate turn, lint and check memory and split any long fact (500 characters or more) or any fact that was cut. Each replacement must be one self-contained fact strictly under 500 characters (target 450 or fewer), with no cut-off marker and no mid-word ending.

Then run this step. During this step, dump facts verbatim as returned, without editing them, so the exporter can gate them cleanly. The split belongs in that earlier turn. The "Change nothing" rule below applies while you are dumping.

The owner or exporter gives you two values: **OUT** (the export folder) and **SLUG** (your slug, e.g. `jane-roe`). Write every file below into `OUT/work/SLUG/raw/`. Pass 1 created it; `OUT/work/PENDING.txt` shows the exact path.

**Rules for every file**
- Change nothing. Don't add, edit or forget any memory, and don't create, edit or delete any routine or skill. The one exception is the memory-length test fact in section 0: save it once, read it back, then forget it. Long or cut facts are split in the precondition turn above, not during this dump.
- Never write a password, API key, token, cookie, one-time code, card number or vault item. Leave that fact out and add a line to held.txt (section 6).
- Don't print fact text in chat. Report counts only.
- UTF-8 (no other encoding). Write files with your file tool, not by pasting into chat.

## 0. Memory-length probe (each export, before the memory dump)

This checks whether the platform still cuts memory facts at 500 characters (0.4.7). The exporter reports FIXED, STILL CUTTING or NOT TESTED. A FIXED result never turns off the under-500 rule; the owner decides that.

1. Get the test fact: it's in `OUT/work/MEMORY-LENGTH-PROBE.md` (or run `bash export-bot.sh --probe-memory-length`). It starts with "BOTMOVE MEMORY-LENGTH TEST FACT", is about 800 characters, and is plainly labelled as a test, not a real memory.
2. Save it ONCE as a behavior memory, word for word (one line, nothing added). This is the only memory you add.
3. Read it back: `memory.recallMemory({query: "BOTMOVE MEMORY-LENGTH TEST FACT", within: "behavior", limit: 5})`.
4. Write every returned fact that contains "BOTMOVE MEMORY-LENGTH TEST FACT", exactly as returned, to `OUT/work/SLUG/raw/memory-length-probe.jsonl`, one JSON object per line: `{"text": "<as returned>", "memoryType": "behavior"}`.
5. Forget the test fact (every copy) with your memory tool, then do section 1. If a copy still shows up in your dump, leave it in: the exporter drops it, and the canary never ships.

If you can't save or forget memories, skip this section (no probe file); the exporter then reports NOT TESTED.

## 1. memory-raw.jsonl and totals.json (required)

Dump **all four memory types** (user_profile, behavior, workstream, world). Every bot does this, the designated loader included; there is no separate shared dump. The exporter builds the shared pool itself (loader's user_profile facts plus facts two or more bots hold) and keeps each bot's leftover user_profile facts in that bot's own pack.

What memory.recallMemory does (measured 12-13 Dec 2026): a call with no query is refused; each call returns up to the limit you pass (limit: 50 returns 50, rechecked live 13 Dec 2026), so always pass limit: 50; searched gives a type's total when within is set.

**Zero-type case.** If the totals call for a type answers "Nothing in your memory has the type ..." (or searched is 0), that type is empty: write {"total": 0, "collected": 0, "missing": 0} for it and skip it in steps 2 to 4. That is a complete dump, not a failure.

Run calls 8 at a time with Promise.allSettled, retrying each rejected call once, so one failed call never loses the batch. The reference helper is tools/bot-step-batch.mjs (runBatched(inputs, worker, {size: 8, retries: 1})); paste it into your cell. Key collected facts by exact text.

1. **Totals (4 calls).** For each type, call recallMemory({query: "The owner", within: <type>, limit: 50}). searched is that type's total. Keep the facts returned.
2. **Library paths.** Call recallMemory({path, limit: 50}) for every library path in your memory context (/bot/workstream/..., /bot/person/...).
3. **Opening-phrase snowball (main loop).** For each collected fact not yet used, query its first 8 words with limit: 50. Stop as soon as every type's collected count reaches its total.
4. **Fallback.** Query single words found in only one collected fact, rarest first, within the short type. Stop at the total, or after 3 batches in a row add nothing.

Expected cost: 4 totals calls + one per library path + roughly one snowball call per fact until the totals are reached, plus up to 3 fallback batches of 8: about TARGET + 30 calls in the worst case (one test run: 534 facts in 576 calls, about 1.08 calls per fact).

memory-raw.jsonl: one JSON object per line, fields exactly as returned, nothing paraphrased or fixed:

```
{"text": "<verbatim>", "date": "YYYY-MM-DD", "memoryType": "user_profile|behavior|workstream|world", "file": "/me/profile, /bot/... or null", "via": null, "note": null, "meta": null}
```

**meta (workstream and world facts).** Your memory tool files workstream facts under a name and world facts under a kind and a name, and the new bot needs them to save each fact in the right place. For every workstream fact write `"meta": {"name": "<workstream name>"}`, and for every world fact `"meta": {"kind": "<kind, e.g. person>", "name": "<name>"}`. Take them from the library entry the fact came from (its `file`, for example `/bot/workstream/<slug>` or `/bot/person/<slug>`, and the name your memory context shows for it). Other types: `"meta": null`. If you can't tell, write null: the exporter then derives the name from `file`, and if that's missing too, the loading bot makes a short title and logs it.

totals.json (finalize fails if any type has missing > 0, so write the truth):

```
{"user_profile": {"total": 499, "collected": 499, "missing": 0}, "behavior": {...}, "workstream": {...}, "world": {...}}
```

## 2. routines-raw.json (required)

A JSON array of every routine you own; [] if none. If you have no tool that lists your routines, write [] and say so in your final reply ("routines: not listable, wrote []") so the owner can check them by hand; don't guess. id, name, prompt must be strings; schedule and timezone string or null; enabled and tied_to_inbox booleans.

```
[{"id": "<id>", "name": "<name>", "prompt": "<verbatim>", "schedule": "<cron or null>", "timezone": "<IANA or null>", "trigger": "schedule | email | event:<kind>", "enabled": true, "tied_to_inbox": false}]
```

## 3. skills.txt (required)

One skill folder name per line (no leading dot, no slashes). Only skills from your template or written for or by you; leave out platform skills. # starts a comment. Empty file if none.

## 4. persona-confirm.md (required)

Up to 30 lines of Markdown in your own words, with # headings: who you are, your role, your voice style, your exact sign-off, your standing rules from the owner (one line each). Each section is classified on its own. Lines after the 30th are held.

This file, plus your profile name, title and description, is the only source of persona.md. Don't paste transcript excerpts, memory backups or journal entries into it; sections that look like them are held, and your memories ship separately through memory-raw.jsonl.

## 5. privacy-marks.txt (optional)

Items the owner told you are personal, one per line: fact: <first 6 to 10 words> or file: <name or glob>. They're classed owner-marked and dropped by --exclude-private and --aggressive-cleanse. Marks apply to the shared pool too.

## 6. connectors.txt and held.txt (optional)

- connectors.txt: service names only (Outlook, Teams, OneDrive, Runway, X). Listed in RECONNECT.md. Never ids or keys.
- held.txt: one line per fact left out for a secret: first 5 words + (secret, held). Never the secret.

## 7. avatar and voice.json (optional; only if customized)

- **Profile picture.** If you have a custom profile picture, use your profile-picture tool to copy it to a file and save it as `avatar.png`, `avatar.jpg` or `avatar.jpeg` in the raw folder (PNG or JPEG only; anything else is held as `avatar:not-an-image`). If you have no picture or only the default, write nothing.
- **Voice (in-app call voice only, owner-started turn only).** This is the app's call voice (names like altair, ara or eve), not an edge-tts or Kokoro voice from speak.sh; never put a speak.sh voice name here (the exporter ignores one). The app voice read and set work only in a turn the owner starts. Read your current voice with your voice-settings tool. If it has been customized, write `voice.json`:

```
{"voice_id": "<id exactly as the tool shows it>", "speed": 1.0, "language": "en-US"}
```

  Schema: `voice_id` (string) is required. `speed` (number, 0 to 4, default 1.0) and `language` (string, default "en") are optional. `is_default: true`, `default: true` or `customized: false` mark the voice as the platform default, and the file is then ignored, the same as a missing one; a voice_id of "default" or "none" counts the same way.

  If the tool shows the platform default voice, write nothing.

  **The owner has to start the run.** Some platforms refuse voice-settings calls in a run the owner didn't start (Grok Bot says "a run the owner didn't start can't change your voice settings", and that covers reading them too). If the read is refused, or the owner isn't present, write nothing. The exporter then falls back to voice-map.md, then to no voice. Don't guess a voice id.

Both are optional: a missing file never blocks the build. A captured in-app call voice ships as `voice/in-app-voice.json` and as `in_app_voice` in `voice.json`. The speech setup the exporter finds itself (voice-map row, speak.sh entry, intro sample, from the configured voices folder or your migration copy's voice-map.md) is labelled "scripted audio (edge-tts) only" and is never used as the in-app voice, so you don't need to write those yourself. When they're there, the exporter uses them in place of anything it found on the box (the agent folder's avatar.png, voice-map.md); when they're not, it falls back to those, then to nothing. The box stores an agent-folder avatar.png only when the bot has an uploaded picture (a bot with the default picture has none), so the fallback ships a box avatar whenever one exists; the exporter can't tell a custom picture from any other file there. A bot with the default picture and voice gets no picture or voice step at load time, so the loading bot keeps its defaults.

## 8. Finish

Reply with counts only: facts per type, routines, skills, held. The owner then runs the command at the bottom of OUT/work/PENDING.txt:

```
bash <repo>/export-bot.sh <slug> OUT --finalize
```
