# Known issues

Accepted edge cases after the last review round (secrets, privacy, card check, .zst scanning, Step 0 load prompt, other-bot rule).

1. A bot's persona that names it by first name only with a bare "persona" (e.g. "Rowan's persona: ...") ships flagged, not excluded, so the other-bot review has to catch it.
2. TEAM_BOT_FILE matches exact names only, so versioned or dated files (persona-v2.md, backup-2026-12-01.md, persona-notes.md) in a teammate's team/ folder ship with no flag. Cheap fix if touched again: flag stems that start with persona, memory or backup.
3. First-name team folders ship flagged and are listed in OTHER-BOTS.tsv.
4. "The owner says I am <bot full name>..." flags rather than excludes.
5. Over-blocks: s12 (4+-turn chats) and s4_template under --exclude-private.
6. Secret residuals from round 7: my-credentials/a.txt, key_bytes_somewhere, the GitHub "rotated" sentence (ships on purpose), a blank line after "credentials:", "login -" without "here's", capitalised-cue -ing lines, policy-word passphrases, colon-less labels with values of 4+ words, images, and plain Luhn numbers in prose.
