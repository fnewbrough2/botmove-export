# Botmove

Botmove prepares a move of a Grok Bot assistant from one account to another. It reads an export you already have, lets you choose what to keep, and writes a pack the **target bot loads itself**.

A bot can only save its own memories. Botmove does not inject them. It scrubs secrets, drops owner facts that already live in the shared pool, splits long memories, writes checksums, and tells the target bot exactly what to do.

The repository holds code and a synthetic example only. Your exports, your config, and your archives stay on your machine.

## Install

You need Python 3.11 or newer. `zstd` is optional and is used when packing files. `rclone` is optional and is used for cloud archives. `age` is optional and is used only if you turn encryption on.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
botmove --help
```

## Configure

```bash
cp botmove.example.toml botmove.toml
```

`botmove.toml` is git-ignored. Put local paths there. Do not put cloud keys, tokens, or an age identity in it. rclone keeps its own login. See [SECURITY.md](SECURITY.md).

```toml
[paths]
exports = "./exports"
scratch = "./scratch"

[load]
designated_bot = "guide"

[archive]
destinations = ["./archive"]
encrypt = "off"
```

`destinations` can be a local folder or an rclone `remote:path`. You can also pass `--dest` on the archive command, more than once.

## Try the synthetic example

The folder `examples/synthetic` is fake data: two assistants (`guide` and `keeper`) and one shared memory pool. Nothing in it is a real memory.

### 1. Build an inventory

```bash
botmove inventory --exports examples/synthetic --out inventory.json
```

This writes counts and names only. It does not copy memory text into the inventory.

### 2. Choose what to keep

Open `ui/selector.html` in a browser. It is one file. It does not need a server, and it does not use the network.

1. Click **Load sample**, or choose the `inventory.json` you just wrote.
2. The dropdown lists **Shared memory** first, then each bot. Shared memory is the account-level pool of facts about the owner. Every assistant on the account can see it. It is not part of any one bot.
3. Each row is a keep/skip switch and a count: profile, persona, the four memory types (`user_profile`, `behavior`, `workstream`, `world`), skills, routines, avatar, voice, and files.
4. Optional rules: drop facts already in the shared pack, a date range, tags to exclude, and skip routines tied to the old inbox. For shared memory, name the **designated bot** that will load that pack once.
5. Destinations are one per line. A local folder, or an rclone remote such as `s3:my-bucket/botmove`. Leave the box empty to use `botmove.toml`.
6. **Download selection.json** or **Copy**. The command line reads that file.

The page's selection rules live in the `BotmoveSelection` object in `ui/selector.html`. A hosted card can call that object later without redoing them.

The repository also includes ready-made selections if you want to run the commands before opening the page:

- `examples/selection-shared.json`
- `examples/selection-guide.json`
- `examples/selection-keeper.json`

### 3. Pack shared memory first

```bash
botmove pack \
  --exports examples/synthetic \
  --selection examples/selection-shared.json \
  --out scratch
```

This writes a new folder such as `scratch/shared-YYYYMMDD`. Botmove will not overwrite an existing pack.

The shared pack has its own manifest section, `shared_memory`, with counts and the rule that it is loaded **once**, by the designated bot, **before** any per-bot pack. `LOAD-PROMPT.md` and `CHECKLIST.md` say that, and they include the before/after count check.

The same scrub, split, and checksum rules apply. A fact over 450 characters is split into self-contained `(part N of M)` pieces. 500 characters is the hard cap, so every packed fact stays at or under 450. A fact that looks cut off near 500 characters is held back and listed by id, not packed. Suspected secrets are held back the same way. The report lists ids and reasons. It does not print the values.

### 4. Pack each bot

```bash
botmove pack \
  --exports examples/synthetic \
  --selection examples/selection-guide.json \
  --shared-pack scratch/shared-YYYYMMDD \
  --out scratch
```

Facts whose wording matches the shared pack are left out of the bot pack. The shared pack is the one copy. The bot's `LOAD-PROMPT.md` says to load it only after the shared pack's counts have been checked.

To pack several selections in small batches (default 1, maximum 3):

```bash
mkdir -p selections
cp examples/selection-*.json selections/
botmove pack --exports examples/synthetic --selections selections --out scratch --batch-size 1
```

Shared memory is packed first. The command stops after the batch and writes `scratch/status.json`. Run the same command again to continue. It does not start the next bot until the previous pack has been verified.

### 5. Check the pack

```bash
botmove verify scratch/shared-YYYYMMDD
```

This recomputes every checksum, checks the count equation, and scans the pack again for secret-shaped text and deny-listed names.

After the target bot has loaded the pack, compare its counts. The bot writes a small JSON file:

```json
{
  "before": {"user_profile": 0, "behavior": 0, "workstream": 0, "world": 0},
  "after": {"user_profile": 8, "behavior": 1, "workstream": 0, "world": 1},
  "skipped_existing": {"user_profile": 0, "behavior": 0, "workstream": 0, "world": 0}
}
```

The equation is `after = before + packed − skipped_existing` for each memory type. Packed numbers come from the manifest.

```bash
botmove verify scratch/shared-YYYYMMDD --load-report load-report.json
```

Add `--after after.jsonl` to spot-check that a sample of packed fact texts are in the bot's post-load export. A mismatch exits non-zero and names the memory type. It does not print memory text.

### 6. Give the prompts to the bots, in order

1. On the target account, ask the **designated bot** to follow `LOAD-PROMPT.md` from the shared pack. It records before counts, saves each fact word for word with its own memory tool, keeps every `(part N of M)` label, records after counts, and writes `load-report.json`.
2. Run `botmove verify` with that report.
3. Only then give each bot its own `LOAD-PROMPT.md`.
4. Avatar, voice, routines, skills, and profile are files in the pack. The bot or the owner sets them. A routine tied to the old inbox is listed so it can be left behind.
5. Sign in to connectors on the new account yourself. Secrets are not in the pack.

`botmove approve PACK --text "approve load for shared"` records that you typed the approval. The phrase has to include `approve load for <slug>`.

## Archive

The archive command copies a finished pack and then **reads it back** from the destination. It checks every file against `MD5SUMS.txt`, prints `PASS` or `FAIL` per file, and exits non-zero if anything differs. It will not overwrite a destination that already has files.

A destination is either:

- a local path: a disk, an external drive, or a network share that is already mounted, or
- an rclone remote: `remote:path`

Several destinations can be used in one run. Set them in `botmove.toml`, in the selection JSON from the page, or with repeated `--dest` flags. The command line wins, then the selection, then the config.

```bash
# Local folder, external drive, or a mounted share
botmove archive scratch/shared-YYYYMMDD --dest ./archive

# Read it back later without copying again
botmove archive scratch/shared-YYYYMMDD --dest ./archive/shared-YYYYMMDD --check-only
```

The pack is placed in `<destination>/<pack-folder-name>/` unless the path already ends with that name.

### Cloud, through rclone

Install rclone and run `rclone config` once. Botmove never reads that file and never asks you to paste a key into `botmove.toml`. Any remote rclone supports can be a destination, including S3-compatible storage, Google Drive, Dropbox, OneDrive, Box, and Azure Blob.

```bash
# S3-compatible
rclone config   # create a remote named s3
botmove archive scratch/guide-YYYYMMDD --dest s3:my-bucket/botmove

# Google Drive
botmove archive scratch/guide-YYYYMMDD --dest gdrive:Botmove

# Dropbox
botmove archive scratch/guide-YYYYMMDD --dest dropbox:Botmove

# More than one place in the same run
botmove archive scratch/guide-YYYYMMDD \
  --dest ./archive \
  --dest s3:my-bucket/botmove
```

OneDrive is the same shape: `onedrive:Botmove`, after you create that remote in rclone.

### Encryption (off by default)

Leave `encrypt = "off"` unless you want it.

**rclone crypt.** In `rclone config`, create a crypt remote that wraps the cloud remote. Then point Botmove at that remote. rclone encrypts and decrypts. Botmove still reads the files back and checks `MD5SUMS.txt`.

```bash
botmove archive scratch/guide-YYYYMMDD --dest secret:botmove --encrypt rclone-crypt
```

`rclone-crypt` does not encrypt by itself. The destination has to be a crypt remote. A plain local folder is rejected in this mode.

**age.** Generate a key on your machine. Put only the public `age1...` recipient in the config or pass it with `--age-recipient`. Point `age_identity` at the identity **file**. Do not paste the secret key into the config.

```bash
age-keygen -o ~/keys/botmove-identity.txt
botmove archive scratch/guide-YYYYMMDD \
  --dest ./archive \
  --encrypt age \
  --age-recipient "age1...." \
  --age-identity ~/keys/botmove-identity.txt
```

Botmove uploads an encrypted tar, reads that file back, decrypts it with the identity file, and then checks `MD5SUMS.txt`. The plaintext pack stays in `scratch/`.

## Your own export

Point `--exports` at a folder with one directory per bot, plus `shared` for the account pool.

```text
exports/
  shared/
    bot.json          # "kind": "shared_memory"
    memory.jsonl
  guide/
    bot.json          # "kind": "bot"
    profile.json
    persona.md
    memory.jsonl
    skills/<name>/SKILL.md
    routines.json
    voice.json
    avatar/avatar.png
    files/...
```

`memory.jsonl` is one JSON object per line: `type`, `text`, and optional `date` and `tags`. `type` is `user_profile`, `behavior`, `workstream`, or `world`. A `memory.md` file with `##` type headings is also accepted. A line in `## Counts` must match the facts under it, or the pack stops.

Files under `files/` are packed only when the selection keeps them, and only from the roots you list. The deny-list still wins. See [SECURITY.md](SECURITY.md).

## Tests

```bash
python3 -m pytest
```

The tests use the synthetic example and data they generate in a temporary directory.

## Adding a storage backend

`botmove.storage.Backend` is three methods: `nonempty`, `put_tree`, and `get_tree`. Register another kind with `register_backend`. Local folders and rclone are the two built-in kinds. A backend should keep credentials in its own tool, not in `botmove.toml`.

## Left for later

- Saving memories, avatar, voice, and routines is still the target bot's job. The pack tells it what to save.
- A hosted chat card. The selection page is the v1 interface. `BotmoveSelection` in `ui/selector.html` is the piece a card would call.
- Picking individual memories in the page. Keep, skip, dates, and tags are the filters. A selection file can also list ids (`mode: "items"`).
- Near-duplicates and contradictions. Exact wording is deduped. Meaning is left to the bot and the owner.
- Keeping several accounts in step on a schedule.
- A plugin package.

## Layout of a pack

```text
<slug>-YYYYMMDD/
  manifest.json
  MD5SUMS.txt
  README-LOAD.md
  LOAD-PROMPT.md
  CHECKLIST.md
  selection.json
  memory/*.jsonl
  memory/MEMORY-READABLE.md
  memory/split-map.tsv
  memory/quarantine.tsv
  memory/held.tsv
  memory/dropped-duplicates.tsv
  memory/withheld.json
  memory/dedupe-ids.txt
  logs/scrub-report.json
  logs/pipeline.log
```

Profile, persona, skills, routines, avatar, voice, and `files/files-1.tar.zst` are included when the selection keeps them.
