# Try Botmove on Windows

Unzip this folder, then follow the steps in order. The selector page does not use a server or the network. The commands below use a local folder only.

Replace `C:\path\to\botmove-test-bundle` with the folder you unzipped. In File Explorer, open that folder, click the address bar, and copy the path.

## 1. Open the selector

1. Open File Explorer and go to the unzipped folder.
2. Open `ui\selector.html` in Microsoft Edge or Google Chrome. Double-click it, or right-click it and choose **Open with**.
3. If the browser shows a blank warning about local files, choose **Keep** or **Allow**. The page does not connect to the internet.

## 2. Load the sample inventory

The file to load is `inventory.json` in the unzipped folder. It has shared memory plus three sample bots: Guide, Archivist, and Scribe.

1. On the page, under **1. Inventory**, click **Choose File**.
2. Select `inventory.json`.
3. The dropdown should read **Shared memory**, with a date and a memory count (72). Open the dropdown and confirm Guide, Archivist, and Scribe are listed too.

**Load sample** is a smaller example baked into the page (two bots). Use **Choose File** and `inventory.json` for this test.

## 3. Make a selection

Shared memory is selected first. That pack is loaded once, by one bot, before the others.

1. In **Designated bot**, type:

```
guide
```

2. Leave the memory switches on. Each row shows a count.
3. Under **Destinations**, type this on one line (change the drive letter if you have no D: drive):

```
D:\botmove-test
```

4. The box labeled **Selection** fills in as you change switches. Turn **World** off and confirm that line in the JSON says `"mode": "skip"`. Turn it back on if you want it kept.
5. Open the dropdown and choose **Archivist**. The counts change (many world memories, many files, no voice). Choose **Scribe** and confirm files is 0 and the file switch is off.
6. Choose **Guide** if you want a bot selection. **Drop facts that are already in the shared pack** should be checked.

## 4. Export the selection

1. Click **Download selection.json**. The file lands in your Downloads folder. Its name starts with `selection-`.
2. Click **Copy**. The page should say **Copied.** If it does not, click in the Selection box, press Ctrl+A, then Ctrl+C.
3. Open the downloaded file in Notepad. You should see `"schema": "botmove.selection/1"` and `"destinations"` containing `D:\botmove-test`.

You can stop here. The rest runs the same selection through the command line, still with no cloud upload.

## 5. Optional: run the CLI

Install Python 3.11 or newer from [https://www.python.org/downloads/windows/](https://www.python.org/downloads/windows/). On the installer, check **Add python.exe to PATH**.

The page itself never needed that download. These commands do need Python on the PC. `pip` may contact the network once to install the package. After that, inventory, pack, verify, and a local archive do not.

Open **Command Prompt** (not a special terminal) and paste:

```
cd /d C:\path\to\botmove-test-bundle
py -3 -m venv .venv
.venv\Scripts\activate
py -3 -m pip install -e .
```

If `py` is not recognized, use `python` instead of `py -3` in every command below.

`botmove.toml` in this folder points exports at `examples\synthetic` and the archive at `D:\botmove-test`. Those exports are the small synthetic bots (shared, guide, keeper) with real files the packer can read. They are separate from the three-bot inventory used in the browser.

Build an inventory from those fixtures:

```
botmove inventory --out inventory-from-cli.json
```

Pack shared memory first. The command prints a new folder under `scratch`. It will not overwrite an existing pack.

```
botmove pack --selection examples\selection-shared.json --out scratch
```

Copy the folder path from that output. The examples below use `scratch\shared-20261213`. Use the path you were given.

```
botmove verify scratch\shared-20261213
botmove pack --selection examples\selection-guide.json --shared-pack scratch\shared-20261213 --out scratch
botmove verify scratch\guide-20261213
```

Archive to a local folder and read the files back. Checksums are printed as PASS or FAIL. This does not upload anywhere.

```
botmove archive scratch\shared-20261213 --dest D:\botmove-test
```

If this PC has no D: drive, use a folder you can write, for example:

```
botmove archive scratch\shared-20261213 --dest C:\botmove-test
```

Then open `D:\botmove-test` (or `C:\botmove-test`) in File Explorer. You should see a folder whose name starts with `shared-`, and inside it `MD5SUMS.txt`, `manifest.json`, and `LOAD-PROMPT.md`.

A second check only reads that folder back:

```
botmove archive scratch\shared-20261213 --dest D:\botmove-test\shared-20261213 --check-only
```

Use the shared folder name that was actually created.

## If something fails

- The selector stays empty until you choose `inventory.json`. **Load sample** is a different, smaller inventory.
- `botmove` is not recognized: run `.venv\Scripts\activate` again, or call `py -3 -m botmove` instead of `botmove`.
- Archive says the destination already has files: pick a new folder, such as `D:\botmove-test-2`. The tool does not overwrite a pack.
- No network is required for the page, for verify, or for `--dest` on a local disk.
