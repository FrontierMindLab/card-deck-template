"""Unit & CLI integration tests for the universal screening card deck kit.

Zero third-party dependencies (Python 3 stdlib unittest only).
"""

from __future__ import annotations

import copy
import json
import re
import shutil
from fractions import Fraction
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
KIT_ROOT = TESTS_DIR.parent
TOOLS_DIR = KIT_ROOT / "tools"
EXAMPLES_DIR = KIT_ROOT / "examples"
DEMOS_DIR = KIT_ROOT / "demos"
READMES = (KIT_ROOT / "README.md", KIT_ROOT / "README.en.md")
MANUALS = (KIT_ROOT / "docs/MANUAL_GUIDE.md", KIT_ROOT / "docs/MANUAL_GUIDE.en.md")
SCHEMA_PATH = KIT_ROOT / "schema" / "deck.schema.json"

if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from build_deck import ComplianceError, build_html, verify_embed_compliance  # noqa: E402
from deck_common import (  # noqa: E402
    EMBED_MAX_BYTES,
    DeckValidationError,
    format_receipt,
    load_and_validate_deck,
    validate_deck,
)
from parse_receipt import (  # noqa: E402
    ReceiptParseError,
    ReceiptReconcileError,
    parse_receipt_text,
)


def _run_cli(
    script: Path,
    args: list[str],
    *,
    stdin_text: str | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-B", str(script), *args],
        input=stdin_text,
        text=True,
        capture_output=True,
        check=False,
    )


class TestSchemaAndValidation(unittest.TestCase):
    def test_schema_json_is_valid_json(self) -> None:
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        self.assertEqual(schema["type"], "object")
        for req in ("app", "appLabel", "batch", "version", "shelves", "actions", "cards"):
            self.assertIn(req, schema["required"])
        card_required = set(schema["properties"]["cards"]["items"]["required"])
        self.assertEqual(card_required, {"id", "shelf", "title", "premise", "advice"})

    def test_sample_decks_validate_cleanly(self) -> None:
        blank = load_and_validate_deck(EXAMPLES_DIR / "blank-demo.json")
        self.assertEqual(blank["app"], "demo")
        self.assertEqual(blank["batch"], "demo-batch-01")
        self.assertEqual(blank["storageKey"], "deck.demo.demo-batch-01.v1")
        self.assertEqual(len(blank["cards"]), 4)

        starter = load_and_validate_deck(EXAMPLES_DIR / "starter-deck.json")
        self.assertEqual(starter["app"], "starter")
        self.assertEqual(starter["batch"], "starter-2026-01")
        self.assertEqual(starter["storageKey"], "deck.starter.starter-2026-01.v1")
        self.assertEqual(len(starter["cards"]), 4)
        self.assertEqual(
            [s["id"] for s in starter["shelves"]],
            ["reading", "design", "tools"],
        )

    def test_storage_key_auto_derived_and_mismatch_rejected(self) -> None:
        raw = json.loads((EXAMPLES_DIR / "blank-demo.json").read_text(encoding="utf-8"))
        no_key = copy.deepcopy(raw)
        no_key.pop("storageKey", None)
        norm = validate_deck(no_key)
        self.assertEqual(norm["storageKey"], "deck.demo.demo-batch-01.v1")

        mismatched = copy.deepcopy(raw)
        wrong_id = ".".join(["deck", "other", raw["batch"], "v1"])
        mismatched["storageKey"] = wrong_id
        with self.assertRaises(DeckValidationError):
            validate_deck(mismatched)

    def test_missing_core_card_fields_rejected(self) -> None:
        raw = json.loads((EXAMPLES_DIR / "blank-demo.json").read_text(encoding="utf-8"))
        for field in ("id", "shelf", "title", "premise", "advice"):
            broken = copy.deepcopy(raw)
            broken["cards"][0].pop(field)
            with self.assertRaises(DeckValidationError, msg=f"Should reject missing {field}"):
                validate_deck(broken)

    def test_duplicate_card_id_unknown_and_reserved_shelf_rejected(self) -> None:
        raw = json.loads((EXAMPLES_DIR / "blank-demo.json").read_text(encoding="utf-8"))

        dup_id = copy.deepcopy(raw)
        dup_id["cards"][1]["id"] = dup_id["cards"][0]["id"]
        with self.assertRaises(DeckValidationError):
            validate_deck(dup_id)

        bad_shelf = copy.deepcopy(raw)
        bad_shelf["cards"][0]["shelf"] = "nonexistent"
        with self.assertRaises(DeckValidationError):
            validate_deck(bad_shelf)

        reserved_shelf = copy.deepcopy(raw)
        reserved_shelf["shelves"][0]["id"] = "all"
        with self.assertRaises(DeckValidationError):
            validate_deck(reserved_shelf)

    def test_audio_file_path_traversal_rejected(self) -> None:
        raw = json.loads((EXAMPLES_DIR / "blank-demo.json").read_text(encoding="utf-8"))
        raw["cards"][0]["audioFile"] = "../outside.mp3"
        with self.assertRaises(DeckValidationError):
            validate_deck(raw)


class TestInputBoundaries(unittest.TestCase):
    def setUp(self) -> None:
        self.raw = json.loads((EXAMPLES_DIR / "blank-demo.json").read_text(encoding="utf-8"))

    def test_readme_deck_builds_in_both_modes(self) -> None:
        manual = MANUALS[0].read_text(encoding="utf-8")
        raw = json.loads(manual.split("```json\n", 1)[1].split("\n```", 1)[0])
        deck = validate_deck(raw)
        for mode in ("embed", "offline"):
            self.assertIn(deck["storageKey"], build_html(deck, mode=mode))

    def test_markup_remains_text_in_static_and_script_contexts(self) -> None:
        value = """</script><img title='"&'><b>sample</b>"""
        self.raw["title"] = self.raw["cards"][0]["title"] = value
        for mode in ("embed", "offline"):
            page = build_html(validate_deck(self.raw), mode=mode)
            self.assertNotIn(".innerHTML", page)
            self.assertNotIn("<img", page)
            self.assertIn("&lt;/script&gt;&lt;img", page)
            self.assertEqual(page.count("</script>"), 1)
            obj = json.loads(page.split("const DECK = ", 1)[1].split(";\n", 1)[0])
            self.assertEqual(obj["cards"][0]["title"], value)

    def test_receipt_delimiters_and_trailing_line_break_rejected(self) -> None:
        for field, value in [
            ("title", "标题\r2. [demo-02] 额外行"),
            ("title", "一｜复看日期：2030-03-01"),
            ("id", "demo-01\n"),
            ("sourceIds", ["x、y"]),
            ("sourceIds", ["x\u2028y"]),
            ("premise", "\ud800"),
        ]:
            with self.subTest(field=field, value=value), self.assertRaises(DeckValidationError):
                raw = copy.deepcopy(self.raw)
                raw["cards"][0][field] = value
                validate_deck(raw)

    def test_duplicate_json_key_and_invalid_encoding_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "input.json"
            text = json.dumps(self.raw)
            for data in [b'{"app":"other",' + text[1:].encode(), b"\xff"]:
                source.write_bytes(data)
                with self.assertRaises(DeckValidationError):
                    load_and_validate_deck(source)

    def test_note_label_and_multiline_note_round_trip(self) -> None:
        self.raw["actions"]["right"]["noteLabel"] = "注"
        deck = validate_deck(self.raw)
        text = format_receipt(deck, {"demo-01": {"action": "right"}},
                              {"demo-01": "第一行\r第二行\n第三行\u2029末行"})
        parsed = parse_receipt_text(text, deck)
        self.assertEqual(parsed["decisions"][0]["note"], "第一行 / 第二行 / 第三行 / 末行")

    def test_inconsistent_receipt_counts_rejected(self) -> None:
        deck = validate_deck(self.raw)
        text = format_receipt(deck, {"demo-01": {"action": "right"}})
        for done in ("2", "9" * 5000):
            with self.assertRaises(ReceiptParseError):
                parse_receipt_text(text.replace("1 / 4", done + " / 4"), deck)
        with self.assertRaises(ReceiptReconcileError):
            parse_receipt_text(text.replace("1 / 4", "1 / 5"), deck)

    def test_builder_protects_input_and_reports_output_errors(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "deck.json"
            text = json.dumps(self.raw)
            source.write_text(text, encoding="utf-8")
            for dest in (source, Path(tmp)):
                result = _run_cli(TOOLS_DIR / "build_deck.py", [
                    "--input", str(source), "--mode", "offline", "--output", str(dest),
                ])
                self.assertEqual(result.returncode, 1)
                self.assertIn("[IO ERROR]", result.stderr)
                self.assertNotIn("Traceback", result.stderr)
                self.assertEqual(source.read_text(encoding="utf-8"), text)

    def test_duplicate_summary_rejected(self) -> None:
        deck = validate_deck(self.raw)
        text = format_receipt(deck, {})
        summary = text.splitlines()[1]
        with self.assertRaises(ReceiptParseError):
            parse_receipt_text(text.replace(summary, summary + "\n" + summary), deck)

    def test_audio_symlink_outside_base_is_rejected(self) -> None:
        self.raw["cards"][0]["audioFile"] = "clip.mp3"
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "audio"
            base.mkdir()
            outside = Path(tmp) / "other.mp3"
            outside.write_bytes(b"ID3")
            try:
                (base / "clip.mp3").symlink_to(outside)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks unavailable")
            with self.assertRaises(DeckValidationError):
                build_html(validate_deck(self.raw), mode="offline", deck_dir=base)


class TestInteractionContract(unittest.TestCase):
    def setUp(self) -> None:
        self.raw = json.loads((EXAMPLES_DIR / "blank-demo.json").read_text(encoding="utf-8"))

    def test_four_direct_swipes_by_default(self) -> None:
        for spec in self.raw["actions"].values():
            spec.pop("confirm", None)
            spec.pop("askDate", None)
        specs = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))["$defs"]["actionSpec"]["properties"]
        for field in ("confirm", "askDate"):
            self.assertIs(specs[field]["default"], False)
        for deck in [validate_deck(self.raw), *(load_and_validate_deck(p) for p in sorted(EXAMPLES_DIR.glob("*.json")))]:
            self.assertEqual(set(deck["actions"]), {"left", "right", "up", "down"})
            for action in deck["actions"].values():
                self.assertIs(action["confirm"], False)
                self.assertIs(action["askDate"], False)

    def test_opt_in_confirmation_or_date(self) -> None:
        for direction in self.raw["actions"]:
            for confirm, ask_date in [(True, False), (False, True), (True, True)]:
                spec = self.raw["actions"][direction]
                spec.update(confirm=confirm, askDate=ask_date)
                html = build_html(validate_deck(self.raw), mode="embed")
                client = json.loads(html.split("const DECK = ", 1)[1].split(";\n", 1)[0])
                action = client["actions"][direction]
                self.assertEqual((action["confirm"], action["askDate"]), (confirm, ask_date))
                self.assertIn("if(act.confirm || act.askDate)", html)
                self.assertIn("if(act.askDate)", html)
                self.assertIn("if(act.askDate || rec.reviewDate)", html)
            for key in ("confirm", "askDate"):
                spec[key] = 1
                with self.assertRaises(DeckValidationError):
                    validate_deck(self.raw)
                spec[key] = False

    def test_card_subtitle_optional_safe_and_bounded(self) -> None:
        card = self.raw["cards"][0]
        for value in (False, "字" * 121):
            card["subtitle"] = value
            with self.assertRaises(DeckValidationError):
                validate_deck(self.raw)
        card["subtitle"] = "  "
        self.assertNotIn("subtitle", validate_deck(self.raw)["cards"][0])
        card["subtitle"] = "</script>__AUDIO_BIND__"
        html = build_html(validate_deck(self.raw), mode="embed")
        self.assertIn("&lt;/script&gt;__AUDIO_BIND__", html)
        self.assertEqual(html.count("</script>"), 1)

    def test_interaction_hooks_in_both_modes(self) -> None:
        for mode in ("offline", "embed"):
            html = build_html(validate_deck(self.raw), mode=mode)
            for hook in (
                "attachEdge()",
                "cc-edge-grip",
                "arrivingFromEdge",
                "rememberPosition()",
                "restorePosition()",
                "arrange(before",
                "inlineDecision(",
                "cc-status-select",
                "cc-inline-note",
                "cc-review-date",
                "cc-linkline",
                "cc-peek",
                "cc-advice",
                "contextualHelp(",
                "cc-context",
                "ta.rows = 1",
                "compositionend",
                "visualViewport",
                "完成输入",
                '["left", "up", "down", "right"]',
            ):
                self.assertIn(hook, html)
            self.assertNotIn("cc-swipe-hint", html)

    def test_missing_audio_omits_entire_player(self) -> None:
        self.raw["cards"][0]["audioFile"] = "absent.mp3"
        deck = validate_deck(self.raw)
        with self.assertRaises(DeckValidationError):
            build_html(deck, mode="offline", deck_dir=EXAMPLES_DIR)
        for mode in ("offline", "embed"):
            html = build_html(deck, mode=mode, deck_dir=EXAMPLES_DIR, ignore_missing_audio=True)
            self.assertIsNone(re.search(r"cc-speaker|cc-capsule|cardNarrator|OFFLINE_RECORDINGS|data:audio/", html))

    def test_embed_strict_size_and_player_gate(self) -> None:
        deck = validate_deck(self.raw)
        html = build_html(deck, mode="embed")
        remaining = EMBED_MAX_BYTES - len(html.encode("utf-8"))
        verify_embed_compliance(html + " " * (remaining - 1), deck["storageKey"])
        for suffix in (" " * remaining, "cc-capsule", "cc-speaker", "100vh", "new Audio()"):
            with self.assertRaises(ComplianceError):
                verify_embed_compliance(html + suffix, deck["storageKey"])


class TestDualModeBuildAndCompliance(unittest.TestCase):
    def _assert_embed_gates(self, html_text: str, deck: dict) -> None:
        verify_embed_compliance(html_text, deck["storageKey"])
        self.assertLess(len(html_text.encode("utf-8")), EMBED_MAX_BYTES)
        self.assertIsNone(re.search(r"content-security-policy", html_text, re.IGNORECASE))
        self.assertIsNone(re.search(r"100d?vh", html_text, re.IGNORECASE))
        self.assertIsNone(re.search(r":root\b", html_text))
        self.assertIsNone(re.search(r"https?://", html_text, re.IGNORECASE))
        self.assertIsNone(
            re.search(r"\b(?:fetch\s*\(|(?:XMLHttpRequest|WebSocket|sendBeacon)\b)", html_text, re.IGNORECASE)
        )
        self.assertIsNone(
            re.search(
                r"<audio\b|new\s+Audio|data:audio/|createElement\(\s*['\"]audio",
                html_text,
                re.IGNORECASE,
            )
        )
        # Required runtime features
        for marker in (
            deck["storageKey"],
            "--background",
            "--foreground",
            "--card",
            "--muted",
            "--border",
            "SecurityError",
            "cc-static-fallback",
            "createWalletFinish",
            "wf-mark",
        ):
            self.assertIn(marker, html_text, f"Missing required marker: {marker}")
        # Every card must appear in static fallback
        for card in deck["cards"]:
            self.assertIn(f'data-static-id="{card["id"]}"', html_text)
            self.assertIn(card["title"], html_text)

    def test_demo_artifacts_match_fresh_builds_and_pass_gates(self) -> None:
        pairs = [
            (EXAMPLES_DIR / "blank-demo.json", "blank-demo"),
            (EXAMPLES_DIR / "starter-deck.json", "starter"),
        ]
        for deck_path, prefix in pairs:
            deck = load_and_validate_deck(deck_path)
            for mode in ("offline", "embed"):
                demo_file = DEMOS_DIR / f"{prefix}-{mode}.html"
                self.assertTrue(demo_file.is_file(), f"Missing built file: {demo_file}")
                built = build_html(deck, mode=mode, deck_dir=deck_path.parent)
                self.assertEqual(demo_file.read_text(encoding="utf-8"), built)
                self.assertIsNone(
                    re.search(r"cc-speaker|cc-capsule|cardNarrator|OFFLINE_RECORDINGS|data:audio/", built)
                )
                if mode == "embed":
                    self._assert_embed_gates(built, deck)
                else:
                    # Default offline build embeds no audio when audioFile is absent
                    self.assertNotIn("data:audio/mpeg;base64,", built)
                    self.assertIn(deck["storageKey"], built)
                    self.assertIn("createWalletFinish", built)

    def test_offline_optional_audio_hook_and_embed_stripping(self) -> None:
        raw = json.loads((EXAMPLES_DIR / "blank-demo.json").read_text(encoding="utf-8"))
        raw["cards"][0]["audioFile"] = "sample-clip.mp3"

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            deck_file = tmp_dir / "deck-with-audio.json"
            deck_file.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
            # Minimal synthetic MP3 frame header bytes (no external dependency)
            (tmp_dir / "sample-clip.mp3").write_bytes(b"ID3\x03\x00\x00\x00\x00\x00\x00\xff\xfb\x90\x00")

            offline_out = tmp_dir / "out-offline.html"
            embed_out = tmp_dir / "out-embed.html"

            r_off = _run_cli(
                TOOLS_DIR / "build_deck.py",
                [
                    "--input",
                    str(deck_file),
                    "--mode",
                    "offline",
                    "--output",
                    str(offline_out),
                    "--audio-dir",
                    str(tmp_dir),
                ],
            )
            self.assertEqual(r_off.returncode, 0, r_off.stderr)
            offline_html = offline_out.read_text(encoding="utf-8")
            self.assertIn("OFFLINE_RECORDINGS", offline_html)
            self.assertIn("cardNarrator", offline_html)
            for marker in ("cc-speaker", "cc-capsule", "cc-speed", "cc-level", "cc-dismiss", "data:audio/mpeg"):
                self.assertIn(marker, offline_html)

            r_emb = _run_cli(
                TOOLS_DIR / "build_deck.py",
                ["--input", str(deck_file), "--mode", "embed", "--output", str(embed_out)],
            )
            self.assertEqual(r_emb.returncode, 0, r_emb.stderr)
            embed_html = embed_out.read_text(encoding="utf-8")
            self._assert_embed_gates(embed_html, validate_deck(raw))
            self.assertNotIn("OFFLINE_RECORDINGS", embed_html)
            self.assertNotIn("cardNarrator", embed_html)
            self.assertNotIn("sample-clip.mp3", embed_html)
            self.assertNotIn("cc-capsule", embed_html)

    def test_compliance_gate_catches_violations(self) -> None:
        base = "deck.a.b.v1 cc-static-fallback SecurityError createWalletFinish --background --foreground"
        for bad_snippet in (
            ":root{color:red}",
            "height:100dvh;",
            "height:100vh;",
            '<meta http-equiv="Content-Security-Policy">',
            "<audio src='x'>",
            "cc-capsule",
            "https://example.invalid/asset.js",
            "fetch('/api')",
        ):
            with self.assertRaises(ComplianceError, msg=f"Should reject {bad_snippet}"):
                verify_embed_compliance(f"{bad_snippet} {base}", "deck.a.b.v1")


class TestReceiptRoundTripAndReconciliation(unittest.TestCase):
    def setUp(self) -> None:
        self.deck_path = EXAMPLES_DIR / "starter-deck.json"
        self.deck = load_and_validate_deck(self.deck_path)

    def test_round_trip_via_stdin_and_file(self) -> None:
        decisions = {
            "starter-01": {"action": "right"},
            "starter-02": {"action": "left", "reviewDate": "2026-12-28"},
            "starter-03": {"action": "up"},
            "starter-04": {"action": "down"},
        }
        notes = {
            "starter-01": "先补齐 4 组写入延迟对比维度",
            "starter-02": "下周统一核对暗黑模式对比度",
            "starter-03": "确认错误退出码与文档一致",
        }
        receipt = format_receipt(self.deck, decisions, notes, date_str="2026-12-18")
        self.assertTrue(
            receipt.startswith("【卡包回执｜应用：starter｜批次：starter-2026-01｜版本：v1】")
        )

        # CLI via stdin
        res_stdin = _run_cli(
            TOOLS_DIR / "parse_receipt.py",
            ["--deck", str(self.deck_path)],
            stdin_text=receipt,
        )
        self.assertEqual(res_stdin.returncode, 0, res_stdin.stderr)
        data_stdin = json.loads(res_stdin.stdout)

        # CLI via --file
        with tempfile.TemporaryDirectory() as tmp:
            rfile = Path(tmp) / "receipt.txt"
            rfile.write_text(receipt, encoding="utf-8")
            res_file = _run_cli(
                TOOLS_DIR / "parse_receipt.py",
                ["--file", str(rfile), "--deck", str(self.deck_path)],
            )
            self.assertEqual(res_file.returncode, 0, res_file.stderr)
            self.assertEqual(res_file.stdout, res_stdin.stdout)

        self.assertTrue(data_stdin["reconciled"])
        self.assertEqual(data_stdin["app"], "starter")
        self.assertEqual(data_stdin["appLabel"], "示例工作台")
        self.assertEqual(data_stdin["batch"], "starter-2026-01")
        self.assertEqual(data_stdin["version"], "v1")
        self.assertEqual(data_stdin["storageKey"], "deck.starter.starter-2026-01.v1")
        self.assertEqual(data_stdin["summary"]["decidedCount"], 4)
        self.assertEqual(data_stdin["summary"]["undecidedCount"], 0)
        self.assertEqual(
            data_stdin["summary"]["countsByAction"],
            {"right": 1, "left": 1, "up": 1, "down": 1},
        )

        by_id = {d["cardId"]: d for d in data_stdin["decisions"]}
        self.assertEqual(by_id["starter-01"]["action"], "right")
        self.assertEqual(by_id["starter-01"]["note"], "先补齐 4 组写入延迟对比维度")
        self.assertEqual(by_id["starter-02"]["action"], "left")
        self.assertEqual(by_id["starter-02"]["reviewDate"], "2026-12-28")
        self.assertEqual(by_id["starter-03"]["action"], "up")
        self.assertEqual(by_id["starter-04"]["action"], "down")
        self.assertEqual(by_id["starter-04"]["note"], "")

    def test_edited_decision_keeps_existing_date_and_note(self) -> None:
        card = self.deck["cards"][0]
        cid = card["id"]
        text = format_receipt(
            self.deck,
            {cid: {"action": "up", "reviewDate": "2030-03-01"}},
            {cid: "已改决定，保留日期"},
        )
        result = parse_receipt_text(text, deck=self.deck)
        self.assertTrue(result["reconciled"])
        (item,) = result["decisions"]
        self.assertEqual(
            (item["cardId"], item["action"], item["note"], item["reviewDate"]),
            (cid, "up", "已改决定，保留日期", "2030-03-01"),
        )

    def test_wrong_batch_returns_nonzero(self) -> None:
        receipt = format_receipt(self.deck, {"starter-01": {"action": "right"}}, {}, date_str="2026-12-18")
        bad_batch = receipt.replace("批次：starter-2026-01", "批次：starter-2026-99")
        res = _run_cli(
            TOOLS_DIR / "parse_receipt.py",
            ["--deck", str(self.deck_path)],
            stdin_text=bad_batch,
        )
        self.assertEqual(res.returncode, 3)
        self.assertIn("批次编号不匹配", res.stderr)

    def test_wrong_app_returns_nonzero(self) -> None:
        receipt = format_receipt(self.deck, {"starter-01": {"action": "right"}}, {}, date_str="2026-12-18")
        bad_app = receipt.replace("应用：starter", "应用：otherapp")
        res = _run_cli(
            TOOLS_DIR / "parse_receipt.py",
            ["--deck", str(self.deck_path)],
            stdin_text=bad_app,
        )
        self.assertEqual(res.returncode, 3)
        self.assertIn("应用标识不匹配", res.stderr)

    def test_unknown_card_id_returns_nonzero(self) -> None:
        receipt = format_receipt(self.deck, {"starter-01": {"action": "right"}}, {}, date_str="2026-12-18")
        bad_id = receipt.replace("[starter-01]", "[starter-999]")
        res = _run_cli(
            TOOLS_DIR / "parse_receipt.py",
            ["--deck", str(self.deck_path)],
            stdin_text=bad_id,
        )
        self.assertEqual(res.returncode, 3)
        self.assertIn("starter-999", res.stderr)

    def test_duplicate_card_id_malformed_header_and_wrong_version_rejected(self) -> None:
        bad_header = "【随便写的抬头】\n【右滑｜优先推进】\n1. [starter-01] 测试\n"
        with self.assertRaises(ReceiptParseError):
            parse_receipt_text(bad_header, deck=self.deck)

        dup_card = (
            "【卡包回执｜应用：starter｜批次：starter-2026-01｜版本：v1】\n"
            "【右滑｜优先推进】\n"
            "1. [starter-01] 梳理分布式复制章节核心对比表｜货架：读书笔记\n"
            "【左滑｜改期再看】\n"
            "1. [starter-01] 梳理分布式复制章节核心对比表｜货架：读书笔记\n"
        )
        with self.assertRaises(ReceiptParseError):
            parse_receipt_text(dup_card, deck=self.deck)

        bad_date = (
            "【卡包回执｜应用：starter｜批次：starter-2026-01｜版本：v1】\n"
            "【左滑｜改期再看】\n"
            "1. [starter-02] 统一组件库深浅模式高对比度色板｜货架：设计评审｜复看日期：2026-02-31\n"
        )
        with self.assertRaises(ReceiptParseError):
            parse_receipt_text(bad_date, deck=self.deck)

        wrong_ver = (
            "【卡包回执｜应用：starter｜批次：starter-2026-01｜版本：v9】\n"
            "【右滑｜优先推进】\n"
            "1. [starter-01] 梳理分布式复制章节核心对比表｜货架：读书笔记\n"
        )
        with self.assertRaises(ReceiptReconcileError):
            parse_receipt_text(wrong_ver, deck=self.deck)


class TestBilingualDeck(unittest.TestCase):
    def setUp(self) -> None:
        self.path = EXAMPLES_DIR / "blank-demo-en.json"
        self.raw = json.loads(self.path.read_text(encoding="utf-8"))
        self.deck = validate_deck(self.raw)

    def test_locale_schema_and_defaults(self) -> None:
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        self.assertNotIn("locale", schema["required"])
        spec = schema["properties"]["locale"]
        self.assertEqual(spec["enum"], ["zh", "en"])
        self.assertEqual(spec["default"], "zh")
        self.assertEqual(self.deck["locale"], "en")
        self.assertEqual(self.deck["fieldLabels"]["summary"], "Summary")
        self.assertEqual(self.deck["actions"]["up"]["directionLabel"], "Swipe up")
        del self.raw["locale"]
        zh = validate_deck(self.raw)
        self.assertEqual(zh["locale"], "zh")
        self.assertEqual(zh["storageKey"], self.deck["storageKey"])
        self.assertEqual(zh["fieldLabels"]["summary"], "核心看点")

    def test_invalid_locale(self) -> None:
        for value in ("", "EN", "zh-CN", "fr", None, False, 1, [], {}):
            with self.subTest(value=value), self.assertRaisesRegex(DeckValidationError, "locale"):
                validate_deck({**self.raw, "locale": value})

    def test_english_artifacts_and_embed_gate(self) -> None:
        for mode in ("offline", "embed"):
            page = build_html(self.deck, mode=mode)
            self.assertEqual(page, (DEMOS_DIR / f"blank-demo-en-{mode}.html").read_text(encoding="utf-8"))
            self.assertIn('<html lang="en">', page)
            self.assertIn("Scripts are off", page)
            self.assertNotRegex(page.split("<script>", 1)[0].replace(">中<", "><"), r"[\u4e00-\u9fff]")
            if mode == "embed":
                TestDualModeBuildAndCompliance()._assert_embed_gates(page, self.deck)

    def test_switch_preserves_controls_and_progress_contract(self) -> None:
        for mode in ("offline", "embed"):
            page = build_html(self.deck, mode=mode)
            self.assertIn('id="cc-locale"', page)
            self.assertIn('>中</span> / <span lang="en">EN<', page)
            self.assertIn('toggleLocale.addEventListener("click", switchLocale)', page)
            self.assertIn('const STORAGE_KEY = DECK.storageKey;', page)
            switch = page.split("function switchLocale(){", 1)[1].split("\n}", 1)[0]
            self.assertIn("document.documentElement.lang", switch)
            self.assertIn("bindings.get(el)", switch)
            self.assertNotRegex(switch, r"\b(S|undoStack|persist|render|mode|spread|STORAGE_KEY|localStorage|reload)\b")
            self.assertIn('bindCopy(area, buildReceiptText, "value")', page)
            self.assertIn("writeText(area.value)", page)
            self.assertIn('t("待筛选", "Pending")', page)
            self.assertIn('t("倾斜","Tilt")', page)

    def test_english_receipt_cli(self) -> None:
        text = format_receipt(self.deck, {"demo-02": {"action": "left", "reviewDate": "2030-01-02"}},
                              {"demo-02": "one\ntwo"}, "2029-12-31")
        self.assertTrue(text.startswith("【Deck receipt｜App: demo｜Batch: demo-en-01｜Version: v1】"))
        self.assertIn("【Swipe left｜Revisit later】", text)
        self.assertIn("Done: 1 / 4", text)
        res = _run_cli(TOOLS_DIR / "parse_receipt.py", ["--deck", str(self.path)], stdin_text=text)
        self.assertEqual(res.returncode, 0, res.stderr)
        result = json.loads(res.stdout)
        self.assertEqual(result, parse_receipt_text(text, self.deck))
        self.assertFalse(parse_receipt_text(text)["reconciled"])
        self.assertTrue(result["reconciled"])
        self.assertEqual(result["summary"]["countsByAction"], {"right": 0, "left": 1, "up": 0, "down": 0})
        item, = result["decisions"]
        self.assertEqual(item["reviewDate"], "2030-01-02")
        self.assertEqual(item["sourceIds"], ["UI-01", "UI-02"])
        self.assertEqual(item["note"], "one / two")

    def test_both_receipt_languages_against_each_deck(self) -> None:
        for path in EXAMPLES_DIR.glob("*.json"):
            deck = load_and_validate_deck(path)
            decisions = {c["id"]: {"action": d} for c, d in zip(deck["cards"], deck["actions"])}
            notes = {cid: "Review: 备注｜OK" for cid in decisions}
            results = []
            for lang in ("zh", "en"):
                text = format_receipt(deck, decisions, notes, locale=lang)
                result = parse_receipt_text(text, deck)
                self.assertEqual(result["storageKey"], deck["storageKey"])
                self.assertEqual(result["summary"]["decidedCount"], 4)
                results.append(result["decisions"])
            self.assertEqual(results[0], results[1])

    def test_receipt_structure_and_counts_fail_closed(self) -> None:
        text = format_receipt(self.deck, {"demo-01": {"action": "right", "reviewDate": "2030-01-31"}})
        for old, new in [
            ("Done: 1 / 4", "Done: 2 / 4"), ("Done: 1 / 4", "Done: 1 / 4｜Done: 1 / 4"),
            ("Swipe up", "Swipe left"), ("Swipe up", "上滑"), ("None", "无"),
            ("2030-01-31", "2030-02-31"), ("1. [", "2. ["), ("Shelf: ", "Extra: "),
            ("None", "1. [demo-01] X｜Shelf: Inbox"), ("None", ""), ("Note: ", "Extra: "),
        ]:
            with self.subTest(old=old, new=new), self.assertRaises(ReceiptParseError):
                parse_receipt_text(text.replace(old, new, 1), self.deck)
        for old, new in [("demo-en-01", "other"), ("App: demo", "App: other"),
                         ("Version: v1", "Version: v2"), ("demo-01", "unknown"),
                         ("1 / 4", "1 / 5"), ("Inbox", "Other"), ("DOC-01", "DOC-02")]:
            with self.subTest(old=old), self.assertRaises(ReceiptReconcileError):
                parse_receipt_text(text.replace(old, new, 1), self.deck)

    def test_explicit_labels_and_footer_survive_language_change(self) -> None:
        self.raw["actions"]["right"]["noteLabel"] = "Why: now"
        self.raw["fieldLabels"] = {"summary": "Custom"}
        self.raw["receiptFooterNote"] = "Manual"
        deck = validate_deck(self.raw)
        for lang in ("en", "zh"):
            self.assertEqual(deck["translations"][lang]["fields"]["summary"], "Custom")
            text = format_receipt(deck, {"demo-01": {"action": "right"}}, {"demo-01": "yes"}, locale=lang)
            result = parse_receipt_text(text, deck)
            self.assertEqual(result["footerNote"], "Manual")
            self.assertEqual(result["decisions"][0]["note"], "yes")

    def test_no_dynamic_markup_or_unsafe_svg(self) -> None:
        page = build_html(self.deck, mode="embed")
        for snippet in (".innerHTML = data", ".insertAdjacentHTML(", '<svg onload="x">',
                        "<svg><foreignObject>", "<svg><use href='x'>"):
            with self.assertRaises(ComplianceError):
                verify_embed_compliance(page + snippet, self.deck["storageKey"])
        for path in DEMOS_DIR.glob("*.html"):
            html = path.read_text(encoding="utf-8")
            self.assertIn('q("#cc-glyph").content.cloneNode(true)', html)
            self.assertNotRegex(html, r"\.(?:innerHTML|outerHTML|insertAdjacentHTML)|document\.write")
            self.assertNotRegex(html, r"https?://|\b(?:fetch\s*\(|XMLHttpRequest|WebSocket|sendBeacon)")

    def test_neutral_project_files(self) -> None:
        private = re.compile(r"\b(?:10|127|192\.168|172\.(?:1[6-9]|2[0-9]|3[01]))\."
                             r"(?:[0-9]{1,3}\.){1,2}[0-9]{1,3}\b")
        paths = [*READMES, *MANUALS, KIT_ROOT / "CONTRIBUTING.md", KIT_ROOT / "index.html"]
        for folder in ("assets", "schema", "examples", "demos", "tools", "tests"):
            paths.extend((KIT_ROOT / folder).rglob("*"))
        for path in paths:
            if path.is_file() and path.suffix in (".json", ".md", ".py", ".html", ".js", ".css"):
                text = path.read_text(encoding="utf-8")
                self.assertNotIn("/" + "Users" + "/", text, path.name)
                self.assertIsNone(private.search(text), path.name)

    def test_both_documented_decks_build(self) -> None:
        for lang, path in zip(("zh", "en"), MANUALS):
            inputs = re.findall(r"```json\n(.*?)\n```", path.read_text(encoding="utf-8"), re.S)
            self.assertEqual(len(inputs), 1, path.name)
            deck = validate_deck(json.loads(inputs[0]))
            self.assertEqual(deck["locale"], lang)
            for mode in ("offline", "embed"):
                self.assertIn(deck["storageKey"], build_html(deck, mode=mode))


class TestDocumentationMedia(unittest.TestCase):
    gif = "docs/demo-interaction.gif"
    previews = ("docs/preview-zh-desktop.png", "docs/preview-mobile-bilingual.png")

    def test_local_png_previews(self) -> None:
        for name in self.previews:
            with self.subTest(name=name):
                path = KIT_ROOT / name
                self.assertTrue(path.is_file())
                data = path.read_bytes()
                self.assertTrue(data.startswith(b"\x89PNG\r\n\x1a\n"))
                self.assertIn(b"IDAT", data)
                self.assertTrue(data.endswith(b"IEND\xaeB\x60\x82"))
                width = int.from_bytes(data[16:20], "big")
                height = int.from_bytes(data[20:24], "big")
                if name == self.previews[0]:
                    self.assertEqual((width, height), (1280, 860))
                else:
                    self.assertGreaterEqual(width, 2 * 390)
                    self.assertGreaterEqual(height, 844)

    def test_looping_gif_size(self) -> None:
        path = KIT_ROOT / self.gif
        self.assertTrue(path.is_file())
        self.assertLessEqual(path.stat().st_size, 1_200_000)
        data = path.read_bytes()
        self.assertTrue(data.startswith(b"GIF89a"))
        self.assertTrue(data.endswith(b";"))
        self.assertIn(b"NETSCAPE2.0\x03\x01\x00\x00", data)
        self.assertGreater(data.count(b"\x21\xf9\x04"), 1)

    def test_readme_media_in_both_languages_are_local(self) -> None:
        for path in READMES:
            section = path.read_text(encoding="utf-8")
            self.assertNotRegex(section, r"(?i)<(?:picture|source)\b|!\[")
            links = re.findall(r'<img src="([^"]+)" width="[0-9]+" alt="[^"]+">', section)
            self.assertEqual(len(re.findall(r"(?i)<img\b", section)), len(links))
            self.assertCountEqual(links, [self.gif, *self.previews])
            for link in links:
                self.assertTrue((KIT_ROOT / link).is_file(), link)

    def test_demo_timing(self) -> None:
        path = KIT_ROOT / self.gif
        data = path.read_bytes()
        self.assertGreaterEqual(data.count(b"\x21\xf9\x04"), 81)
        probe = shutil.which("ffprobe")
        if probe:
            report = subprocess.check_output([
                probe, "-v", "error", "-select_streams", "v:0", "-show_entries",
                "stream=avg_frame_rate,nb_frames:format=duration", "-of", "json", str(path),
            ], text=True)
            info = json.loads(report)
            stream = info["streams"][0]
            seconds = float(info["format"]["duration"])
            self.assertTrue(4.5 <= seconds <= 5.5)
            self.assertGreaterEqual(Fraction(stream["avg_frame_rate"]), 18)
            self.assertGreaterEqual(int(stream["nb_frames"]) / seconds, 18)

    def test_pages_entry_matches_chinese_offline_demo(self) -> None:
        self.assertEqual((KIT_ROOT / "index.html").read_bytes(),
                         (DEMOS_DIR / "blank-demo-offline.html").read_bytes())

    def test_short_agent_readmes(self) -> None:
        for path, language, thanks, instructions, demo, guide in zip(
            READMES, ('<p align="center"><strong>简体中文</strong> · <a href="README.en.md">English</a></p>',
                      '<p align="center"><a href="README.md">简体中文</a> · <strong>English</strong></p>'),
            ("致谢", "Acknowledgements"), ("Agent 操作约定", "Agent instructions"),
            ("index.html", "demos/blank-demo-en-offline.html"), MANUALS,
        ):
            doc = path.read_text(encoding="utf-8")
            self.assertEqual(doc.splitlines()[0], language)
            self.assertLessEqual(len(doc.splitlines()), 140)
            self.assertIn(thanks, doc)
            route = "" if demo == "index.html" else demo
            self.assertIn(f"](https://frontiermindlab.github.io/card-deck-template/{route})", doc)
            self.assertIn("Pages", doc)
            self.assertIn("Code → Download ZIP", doc)
            self.assertIn("index.html", doc)
            self.assertIn(f"`{demo}`", doc)
            self.assertTrue((KIT_ROOT / demo).is_file())
            self.assertIn(f"](docs/{guide.name})", doc)
            self.assertIn("](CONTRIBUTING.md)", doc)
            for anchor in ("try", "agent", "receipt"):
                self.assertIn(f'href="#{anchor}"', doc)
                self.assertEqual(doc.count(f'<a id="{anchor}"></a>'), 1)
            prompts = re.findall(r"```text\n(.*?)\n```", doc, re.S)
            self.assertEqual(len(prompts), 1)
            self.assertIn(path.name, prompts[0])
            self.assertIn(instructions, prompts[0])
            summary = f"<summary><strong>{instructions}</strong>"
            self.assertIn(summary, doc)
            steps = doc.split(summary, 1)[1].split("</details>", 1)[0]
            for marker in ("schema/deck.schema.json", "tools/build_deck.py --input deck.json --mode offline",
                           "tools/parse_receipt.py --deck deck.json --file receipt.txt", "`reconciled`", "`true`"):
                self.assertIn(marker, steps)

    def test_local_document_links(self) -> None:
        for path in (*READMES, *MANUALS, KIT_ROOT / "CONTRIBUTING.md"):
            doc = path.read_text(encoding="utf-8")
            self.assertTrue(doc.strip(), path.name)
            self.assertNotRegex(doc, r"(?i)!\[[^\]]*\]\(\s*<?(?:[a-z]+:|//)")
            urls = re.findall(r"\]\(([^)]+)\)", doc)
            urls.extend(re.findall(r'<a href="([^"]+)"', doc))
            for url in urls:
                if url.startswith("https://"):
                    continue
                name, _, fragment = url.partition("#")
                target = (path.parent / name).resolve() if name else path
                self.assertTrue(target.is_relative_to(KIT_ROOT) and target.is_file(), url)
                if fragment:
                    content = target.read_text(encoding="utf-8")
                    anchors = re.findall(r'<a id="([^"]+)"', content)
                    for heading in re.findall(r"^#+ (.+)$", content, re.M):
                        anchors.append(re.sub(r"[^\w -]", "", heading.lower()).replace(" ", "-"))
                    self.assertIn(fragment, anchors, url)


if __name__ == "__main__":
    unittest.main()
