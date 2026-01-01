<p align="center"><a href="README.md">简体中文</a> · <strong>English</strong></p>

<h1 align="center">Card Deck Template · 拍板卡</h1>

<p align="center">
  <strong>Your AI suggested ten changes. How do you say yes to just one?</strong><br>
  Turn the list into offline cards. You pick one at a time. Your agent checks the receipt against the original deck.
</p>

<p align="center">
  <a href="#try"><strong>Try it in 30 seconds</strong></a> · <a href="#agent">Copy the prompt</a> · <a href="#receipt">See the result</a> · <a href="docs/MANUAL_GUIDE.en.md">Manual</a>
</p>

<p align="center">
  <img src="docs/demo-interaction.gif" width="396" alt="A reviewer picks the first Chinese card, switches to English and opens the receipt preview with one of four cards done"><br>
  <sub>One pick in the Chinese demo. Switch to English, open the receipt and the count is still 1/4.</sub>
</p>

> [!IMPORTANT]
> **Swiping right only records a choice.** Decisions, notes and saved progress stay local. You choose when to copy the receipt and paste it into the conversation.

<a id="try"></a>

## 01　Try it in 30 seconds

**Offline**　Select **Code → Download ZIP** in the [GitHub repository](https://github.com/FrontierMindLab/card-deck-template). Unzip it and double-click `demos/blank-demo-en-offline.html`. The root `index.html` opens the Chinese demo. All you need is a browser.

**Online**　[Open the four-card English demo ↗](https://frontiermindlab.github.io/card-deck-template/demos/blank-demo-en-offline.html) once the repository is public and GitHub Pages is enabled.

The first card suggests writing a quick start guide. Type **“Draft only. Leave the files alone.”** and choose **Start**. Leave the other three cards untouched. Open **Copy receipt** in the top right and see which card carries your note.

| What you mean | Swipe the header or tap |
| :--- | :--- |
| “Start here. Follow my note.” | **→ Start** |
| “Let’s revisit this next release.” | **← Later** |
| “How long would this take?” | **↑ Discuss** |
| “Keep it for reference.” | **↓ File** |

Changed your mind? Pull from the right edge to bring the last card back, or edit a choice or note in **Done**. Select **中 / EN** to switch the interface and receipt language. The original card text and your decisions stay intact.

<details>
<summary>See the desktop layout and both mobile examples</summary>

<p align="center">
  <img src="docs/preview-zh-desktop.png" width="720" alt="Desktop deck with a stack of four cards, context, suggested next step, note field and four actions"><br>
  <img src="docs/preview-mobile-bilingual.png" width="590" alt="Chinese and English mobile decks side by side with four actions at the foot of each card">
</p>

</details>

<a id="agent"></a>

## 02　Turn your list into a deck with one prompt

Open the repository in an agent that can read and write files and run **Python 3.10+**. The tools use only the standard library. Copy this prompt and replace the last line with your list.

```text
Follow “Agent instructions” in README.en.md to build an offline deck,
then wait for my receipt and verify it without acting on my choices:
Rewrite the quick start, check contrast, assess offline audio, tidy the FAQ.
```

Double-click **`deck.html`** when it arrives. Stop whenever you like. Choose **Copy receipt** and select **Copy receipt** again in the preview. Paste the entire text into the same chat. If clipboard access is blocked, select all and copy manually.

<details>
<summary><strong>Agent instructions</strong> · Build the deck and verify the receipt</summary>

1. From the repository root, read the [schema](schema/deck.schema.json) and [English example](examples/blank-demo-en.json). Use `"locale": "en"`, one card per item and the example’s four actions. Choose a fresh `batch` and omit `storageKey`. Save as `deck.json`. If any filename below is taken, use fresh names consistently throughout the round.
2. Build the offline page, deliver `deck.html` and pause. Keep the original JSON and wait for the user to paste the full receipt.

   ```sh
   python3 -B tools/build_deck.py --input deck.json --mode offline --output deck.html
   ```

3. Save the receipt verbatim as UTF-8 text in `receipt.txt`. Check it against the exact JSON used to build the page.

   ```sh
   python3 -B tools/parse_receipt.py --deck deck.json --file receipt.txt
   ```

4. Only if the command exits with `0` and `reconciled` is `true`, summarize decisions, notes and pending items by card ID. On failure, stop and report the mismatch. Leave unanswered cards pending. Wait for explicit approval before carrying out any proposal.

</details>

<a id="receipt"></a>

## 03　One pick out of four. What happens to the other three?

**They stay pending.** The receipt lists the choices you made. The checker finds the remaining IDs in the original deck. After one pick in a fresh demo, look for these three fields.

| Result | What it tells you |
| :--- | :--- |
| `reconciled: true` | The receipt matches this deck. |
| `summary.decidedCount: 1` | You recorded one decision. |
| `summary.undecidedCount: 3` | Three cards are still open. Their IDs appear in `undecidedCardIds`. |

**Verification is deterministic.** The script checks the app, batch, version, card IDs and counts. A receipt from another batch, a duplicate card or a mismatched count raises an error. Omit `--deck` and you only get a format check.

<details>
<summary>Check the English demo receipt yourself</summary>

Save the full receipt as UTF-8 text in `receipt.txt` at the repository root. Run this command there. Even if you switched languages, use the JSON for the demo you originally opened.

```sh
python3 -B tools/parse_receipt.py --deck examples/blank-demo-en.json --file receipt.txt
```

</details>

> [!NOTE]
> Verification cannot establish who made a choice or grant permission to act. Decks and receipts are plain text. Review the card contents and notes before sharing.

---

**Explore**　[Manual setup, embedding and tests](docs/MANUAL_GUIDE.en.md) · [Contributing](CONTRIBUTING.md) · [MIT License](LICENSE)

**Acknowledgements**　Thanks to the maintainers of JSON Schema Draft 2020-12, the Python standard library and the open web platform for making it possible to build, review and verify decks locally.
