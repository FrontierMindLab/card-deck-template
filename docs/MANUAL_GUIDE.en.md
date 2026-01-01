[简体中文](MANUAL_GUIDE.md) · **English** · [Back to overview](../README.en.md)

# Manual setup and development guide

Run the commands below from the project root. To try the Chinese demo, download and extract the project, then open `index.html`. It is identical to `demos/blank-demo-offline.html`.

## Quick start

Open your local copy of the [English demo](../demos/blank-demo-en-offline.html) in a modern browser. It works offline without a server, sign-in, keys or installation. To build a deck, check a receipt or run tests, use Python 3.10+.

1. Choose **Start** on the first card. Open **Done** to edit the decision, add notes or restore the card. Tab moves focus, Enter activates a button and the left and right arrows change cards. Choose **Copy receipt** to preview, then **Copy receipt** in the panel. If clipboard access is restricted, select all and copy manually.
2. Save the complete receipt as UTF-8 plain text in `receipt.txt`. Check it against the original JSON. After one decision in a fresh demo, expect `"reconciled": true`, `"decidedCount": 1` and `"undecidedCount": 3`.

   ```sh
   python3 -B tools/parse_receipt.py --deck examples/blank-demo-en.json --file receipt.txt
   ```

3. Save the example below as `my-deck.json`, customize the title and card, then build and open `my-deck.html`. Choose fresh output names because the builder replaces existing files.

   ```sh
   python3 -B tools/build_deck.py --input my-deck.json --mode offline --output my-deck.html
   python3 -B tools/build_deck.py --input my-deck.json --mode embed --output my-embed.html
   ```

## Single-card JSON example

The [Draft 2020-12 schema](../schema/deck.schema.json) describes the input. The builder checks fields, unique IDs, references and batch keys locally.

```json
{
  "schemaVersion": "1.0",
  "locale": "en",
  "app": "reading",
  "appLabel": "Reading list",
  "batch": "round-en-01",
  "version": "v1",
  "title": "Weekend reading",
  "shelves": [{"id": "books", "label": "Books"}],
  "actions": {
    "right": {"label": "Read", "description": "Start this week", "groupTitle": "This week"},
    "left": {"label": "Later", "description": "Choose a review date", "groupTitle": "Later", "askDate": true},
    "up": {"label": "Discuss", "description": "Take to book club", "groupTitle": "Discuss together"},
    "down": {"label": "File", "description": "Skip this round", "groupTitle": "Filed"}
  },
  "cards": [
    {"id": "book-01", "shelf": "books", "title": "City walks", "premise": "One free hour this weekend.", "advice": "Read the first chapter and pick a route."}
  ]
}
```

- Define all four actions, 1–6 shelves and 1–100 cards. Use unique IDs in each list. Shelf ID `all` is reserved. Every card needs `id`, `shelf`, `title`, `premise` and `advice`. Reference an existing shelf.
- Keep deck and card titles, recipient, shelf labels and source IDs on one line without `｜`. Source IDs also exclude `、`. Keep group titles, note labels and footer on one line. Avoid `】` in group titles and `：` in note labels. Use `premise` or `advice` for paragraphs. The receipt joins note lines with ` / `.
- Change `batch` each round and omit or update `storageKey`. Local file storage may be restricted. Use **Backup** before closing and restore on a page with the same app, batch, version and ordered card IDs. A receipt only includes decisions. Keep a separate backup to resume.
- HTML contains all card text. Progress and receipts may include notes. These files are unencrypted. Protect them and consider local storage on shared devices. Verification checks structure and deck identity. It cannot authenticate the sender.
- For offline MP3 playback, use a relative `audioFile` under the JSON directory or set `--audio-dir`. Only use trusted input and inspect referenced files because the HTML includes the recordings. Missing files fail the build unless you pass `--ignore-missing-audio`. Embed builds never read audio.

## Core principles

- **Manual handoff.** Swipes, notes and saves stay local. Copy the full receipt yourself and verify it against the original deck before acting. The parser only prints JSON.
- **Zero dependencies.** Tools and tests use the Python standard library. The page uses native HTML, CSS and JavaScript without remote fonts, scripts or requests.
- **Batch isolation.** The key is always `deck.<app>.<batch>.v1`. Different apps or batches keep separate progress.

## Interaction and controls

- Actions apply immediately. Buttons correspond to left, up, down and right, with right as the primary action. Set `confirm: true` to ask for confirmation or `askDate: true` for an optional review date. Both default to `false` per action.
- Headers share lighting and damped motion. Tap a header or focus it and press Enter for the overview. Reduced motion is supported. Tilt lighting is opt-in.
- Tap or pull the right edge left to bring back the latest decision on the current shelf with its notes. In **Done**, edit the action, note or existing review date. Changing the action keeps the date and original pull-back order.
- Advice is highlighted. The question mark on a card or completed item reveals fields, sources and batch details. On narrow screens note editing follows the visual viewport. Tap **Done** to finish. A continuous edit takes one undo step.
- With local MP3 files the offline player supports pause, close, 0.75×–2× speed and volume where available.

## Directory structure

| Path | Purpose |
| --- | --- |
| `README.md`, `README.en.md`, `CONTRIBUTING.md`, `LICENSE` | Usage, contribution rules and MIT license |
| `schema/deck.schema.json` | Input schema |
| `tools/deck_common.py`, `build_deck.py`, `parse_receipt.py` | Validation and formatting, dual-mode builder, parsing and reconciliation |
| `assets/finish/`, `assets/player/` | Stacked lighting and optional offline player |
| `examples/blank-demo.json`, `blank-demo-en.json`, `starter-deck.json` | Chinese and English blank demos and Chinese starter |
| `demos/` | `blank-demo`, `blank-demo-en` and `starter` each come in `-offline.html` and `-embed.html` |
| `index.html` | Demo entry point, byte-identical to the Chinese offline demo |
| `docs/` | Chinese and English manuals, interaction GIF and desktop/mobile previews |
| `tests/test_deck_kit.py` | Unit and CLI integration tests |

## Offline and embed modes

| Feature | `--mode offline` | `--mode embed` |
| --- | --- | --- |
| Local browser viewing | Yes | Yes |
| Local MP3 | Included on demand | Paths, player and data removed |
| UTF-8 size below 512 KiB | Recommended | Required |
| No CSP meta tag, `100vh`, `100dvh`, `:root`, external URLs or network APIs | Template default | Static gate |
| Host theme variables and `light-dark()` fallback | Yes | Yes |
| In-memory fallback for restricted storage, static list with scripts off | Yes | Yes |

## Standard receipt format

This is the English format. Switching languages produces a [Chinese receipt](MANUAL_GUIDE.md#标准回执格式) for the same deck.

```text
【Deck receipt｜App: <app>｜Batch: <batch>｜Version: <version>】
Summary: <title>｜Recipient: <appLabel>｜Date: YYYY-MM-DD｜Done: <done> / <total>

【Swipe right｜<right.groupTitle>】
1. [<cardId>] <title>｜Shelf: <shelfLabel>｜Sources: <id1>、<id2>
   <right.noteLabel>：<note>

【Swipe left｜<left.groupTitle>】
1. [<cardId>] <title>｜Shelf: <shelfLabel>｜Review date: YYYY-MM-DD
   <left.noteLabel>：<note>

【Swipe up｜<up.groupTitle>】
None

【Swipe down｜<down.groupTitle>】
None

Note: Local review only. Copy this receipt manually and verify it with parse_receipt.py before taking action. No results are sent automatically.
```

Both languages share `【】`, `｜`, source separator `、` and the full-width `：` after a note label. Keep the summary, all four ordered groups, empty markers and footer. Number each group from 1. Review dates, sources and indented notes are optional. Partial reviews are valid.

`tools/parse_receipt.py` accepts `--file` or stdin. Use `--compact` for single-line JSON. Exit code `0` means success. Without `--deck` only syntax is checked and `reconciled` is `false`. Code `1` indicates invalid deck input or I/O failure, `2` indicates malformed structure, dates, duplicate IDs or decision counts, and `3` indicates a mismatch in app, batch, version, cards, total or other deck fields.

## Locale and live 中 / EN switching

Omit `locale` or use `"locale": "zh"` for Chinese. Use `"locale": "en"` for English. Open the [Chinese demo](../demos/blank-demo-offline.html) and select **中 / EN** in the header. Controls, default labels and the open receipt preview change immediately. Authored titles, cards, shelves, actions, custom labels and custom footers keep their original wording.

The current shelf, selection, decisions, notes, pending date and undo history stay intact. Storage keys and backup formats are unchanged. Reloading returns to the deck’s initial language. The parser detects the receipt language from the header, so both versions use the same original JSON. Demo batches are independent.

## Run local tests

To serve the demo after making the repository public, enable GitHub Pages with the root of `main` as its source. Keep private decks out of the site.

After changing sources or examples, rebuild all six pages from the project root and run the suite. This updates `demos/` and the root `index.html`.

```sh
for name in blank-demo blank-demo-en starter; do
  src="$name"
  if [ "$name" = starter ]; then src=starter-deck; fi
  for mode in offline embed; do
    python3 -B tools/build_deck.py --input "examples/$src.json" --mode "$mode" --output "demos/$name-$mode.html"
  done
done
cp demos/blank-demo-offline.html index.html
python3 -B -m unittest discover -v -s tests
```

## Known verification limits

Physical devices still need testing for orientation permission prompts, gyroscope response, WebView touch frame rate, scroll inertia and virtual keyboard behavior. Touch lighting remains available if permission is denied. Some mobile browsers reserve volume for hardware buttons. The player hides the slider when volume cannot be set.
