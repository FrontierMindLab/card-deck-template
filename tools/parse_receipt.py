#!/usr/bin/env python3
"""Universal screening card deck receipt parser & reconciler.

Zero third-party dependencies (Python 3 standard library only).
Reads a Chinese or English receipt from `--file` or stdin,
validates structure, optionally reconciles against `--deck <deck.json>`, and emits
deterministic JSON to stdout.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from deck_common import (  # noqa: E402
    APP_RE, BATCH_RE, CARD_ID_RE, VERSION_RE,
    RECEIPT,
    DIRECTIONS,
    DeckValidationError,
    derive_storage_key,
    is_valid_iso_date,
    load_and_validate_deck,
)

ITEM_RE = re.compile(r"([1-9][0-9]{0,2})\. \[([^\]]+)\] (.+)")
NOTE_RE = re.compile(r"   ([^：]{1,16})：(.+)")
MAX_RECEIPT_CHARS = 512 * 1024


class ReceiptParseError(ValueError):
    """Raised when the receipt text is malformed or incomplete."""


class ReceiptReconcileError(ValueError):
    """Raised when the receipt fails reconciliation against the target deck."""


def _field(part: str, prefix: str) -> str:
    if not part.startswith(prefix) or not part[len(prefix):].strip():
        raise ReceiptParseError(f"字段缺失或顺序错误 / Expected {prefix}")
    return part[len(prefix):].strip()


def _header(line: str) -> tuple[str, str, str, str]:
    parts = line[1:-1].split("｜")
    if line.startswith("【") and line.endswith("】") and len(parts) == 4:
        for locale, r in RECEIPT.items():
            if parts[0] != r["header"]:
                continue
            values = []
            for part, name, pattern in zip(parts[1:], ("app", "batch", "version"),
                                           (APP_RE, BATCH_RE, VERSION_RE)):
                value = _field(part, r[name])
                if part != r[name] + value or not pattern.fullmatch(value):
                    raise ReceiptParseError(f"无效标识 / Invalid {name}")
                values.append(value)
            return locale, values[0], values[1], values[2]
    raise ReceiptParseError("回执抬头格式不合法 / Invalid receipt header")


def _summary(line: str, r: dict[str, Any]) -> dict[str, Any]:
    parts = line.split("｜")
    if len(parts) != 4:
        raise ReceiptParseError("摘要字段不完整 / Invalid summary")
    title, recipient, date, counts = (
        _field(part, r[key])
        for part, key in zip(parts, ("summary", "recipient", "date", "done"))
    )
    m = re.fullmatch(r"([0-9]{1,3})\s*/\s*([0-9]{1,3})", counts)
    if not m or not is_valid_iso_date(date):
        raise ReceiptParseError("摘要日期或数量无效 / Invalid date or counts")
    done, total = map(int, m.groups())
    if not 1 <= total <= 100 or done > total:
        raise ReceiptParseError("摘要数量越界 / Invalid counts")
    return {"title": title, "appLabel": recipient, "date": date,
            "reportedDone": done, "reportedTotal": total}


def parse_receipt_text(
    text: str,
    deck: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Read both canonical formats independently of the deck's initial language."""
    if not isinstance(text, str) or len(text) > MAX_RECEIPT_CHARS or not text.strip():
        raise ReceiptParseError("回执为空或过长 / Empty or oversized receipt")
    if any(c in text for c in "\x85\u2028\u2029"):
        raise ReceiptParseError("非法换行 / Invalid line break")
    lines = [line for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
             if line.strip()]
    locale, header_app, header_batch, header_version = _header(lines[0].strip())
    r = RECEIPT[locale]
    if deck is not None:
        for key, actual, error in (
            ("app", header_app, "应用标识不匹配"),
            ("batch", header_batch, "批次编号不匹配"),
            ("version", header_version, "卡包版本不匹配"),
        ):
            if actual != deck[key]:
                raise ReceiptReconcileError(f"{error} / Wrong {key}")
    if len(lines) < 11:
        raise ReceiptParseError("缺少摘要、分区或尾注 / Incomplete receipt")
    summary_meta = _summary(lines[1], r)
    footer = _field(lines[-1], r["footer"])
    groups: dict[str, dict[str, Any]] = {}
    seen_card_ids: set[str] = set()
    pos = 2
    for direction in DIRECTIONS:
        prefix = "【" + r["directions"][direction] + "｜"
        if pos >= len(lines) - 1:
            raise ReceiptParseError("缺少分区 / Missing group")
        section = lines[pos]
        if not section.endswith("】") or "】" in section[:-1]:
            raise ReceiptParseError("分区格式错误 / Invalid group")
        title = _field(section[:-1], prefix)
        if len(title) > 32:
            raise ReceiptParseError("分区名过长 / Group name too long")
        items: list[dict[str, Any]] = []
        groups[direction] = {"groupTitle": title, "items": items}
        pos += 1
        if lines[pos] == r["empty"]:
            pos += 1
            continue
        while pos < len(lines) - 1:
            m = ITEM_RE.fullmatch(lines[pos])
            if not m:
                break
            number, cid, body = m.groups()
            if int(number) != len(items) + 1 or not CARD_ID_RE.fullmatch(cid) or cid in seen_card_ids:
                raise ReceiptParseError("卡片序号或编号错误 / Invalid numbering or duplicate ID")
            seen_card_ids.add(cid)
            parts = body.split("｜")
            if len(parts) < 2 or not parts[0].strip():
                raise ReceiptParseError("卡片缺少标题或货架 / Missing title or shelf")
            shelf = _field(parts[1], r["shelf"])
            extra = parts[2:]
            review = ""
            sources: list[str] = []
            if extra and extra[0].startswith(r["review"]):
                review = _field(extra.pop(0), r["review"])
                if not is_valid_iso_date(review):
                    raise ReceiptParseError("复看日期无效 / Invalid review date")
            if extra:
                sources = [src.strip() for src in _field(extra.pop(0), r["sources"]).split("、")]
                if not all(sources) or len(sources) > 16:
                    raise ReceiptParseError("源号无效 / Invalid sources")
            if extra:
                raise ReceiptParseError("多余字段 / Unexpected item field")
            pos += 1
            note = ""
            match = NOTE_RE.fullmatch(lines[pos])
            if match:
                label, note = (v.strip() for v in match.groups())
                if not note or not label:
                    raise ReceiptParseError("备注为空 / Empty note")
                if deck and label != deck["translations"][locale]["notes"][direction].strip():
                    raise ReceiptReconcileError("备注标签不匹配 / Wrong note label")
                pos += 1
            items.append({"cardId": cid, "action": direction, "groupTitle": title,
                          "title": parts[0].strip(), "shelfLabel": shelf, "reviewDate": review,
                          "note": note, "sourceIds": sources})
        if not items:
            raise ReceiptParseError("空分区缺少标记 / Missing empty marker")
    if pos != len(lines) - 1:
        raise ReceiptParseError("存在额外内容 / Unexpected content")

    # Flatten decisions deterministically in canonical direction order
    decisions: list[dict[str, Any]] = []
    for direction in DIRECTIONS:
        decisions.extend(groups[direction]["items"])

    reconciled = False
    app_out = header_app
    app_label_out = summary_meta.get("appLabel", "")
    storage_key = ""
    undecided_ids: list[str] = []
    total_cards = summary_meta.get("reportedTotal", len(decisions))

    if deck is not None:
        reconciled = True
        expected_app = deck["app"]
        expected_app_label = deck["appLabel"]
        if (summary_meta["title"] != deck["title"].strip()
                or app_label_out != expected_app_label.strip()
                or footer != deck["translations"][locale]["footer"].strip()):
            raise ReceiptReconcileError("摘要或尾注不匹配 / Wrong summary or footer")
        for direction, group in groups.items():
            if group["groupTitle"] != deck["actions"][direction]["groupTitle"].strip():
                raise ReceiptReconcileError("分区名称不匹配 / Wrong group name")

        card_map = {c["id"]: c for c in deck["cards"]}
        shelf_map = {s["id"]: s["label"] for s in deck["shelves"]}

        unknown_ids = [item["cardId"] for item in decisions if item["cardId"] not in card_map]
        if unknown_ids:
            raise ReceiptReconcileError(
                f"回执包含未知卡片编号 / Unknown card IDs: {', '.join(unknown_ids)}"
            )

        # Enrich each decision with canonical deck fields
        for item in decisions:
            card = card_map[item["cardId"]]
            act = deck["actions"][item["action"]]
            if (item["title"] != card["title"].strip()
                    or item["shelfLabel"] != shelf_map[card["shelf"]].strip()
                    or item["sourceIds"] != [v.strip() for v in card.get("sourceIds", [])]):
                raise ReceiptReconcileError("卡片字段不匹配 / Wrong card fields")
            item["actionLabel"] = act["label"]
            item["shelf"] = card["shelf"]
            item["shelfLabel"] = shelf_map[card["shelf"]]
            item["title"] = card["title"]
            item["sourceIds"] = list(card.get("sourceIds") or [])

        app_out = expected_app
        app_label_out = expected_app_label
        storage_key = deck.get("storageKey") or derive_storage_key(
            expected_app, deck["batch"]
        )
        total_cards = len(deck["cards"])
        undecided_ids = [
            c["id"] for c in deck["cards"] if c["id"] not in seen_card_ids
        ]

    counts_by_action = {
        direction: len(groups[direction]["items"]) for direction in DIRECTIONS
    }
    decided_count = len(decisions)

    if summary_meta.get("reportedDone", decided_count) != decided_count:
        raise ReceiptParseError("摘要中的已处理数量与正文条目数不符 / Decision count mismatch")
    if reconciled and summary_meta.get("reportedTotal", total_cards) != total_cards:
        raise ReceiptReconcileError("摘要中的卡片总数与卡包不符 / Total count mismatch")

    result: dict[str, Any] = {
        "schemaVersion": "1.0",
        "reconciled": reconciled,
        "app": app_out,
        "appLabel": app_label_out,
        "batch": header_batch,
        "version": header_version,
        "storageKey": storage_key,
        "date": summary_meta.get("date", ""),
        "summary": {
            "totalCards": total_cards,
            "decidedCount": decided_count,
            "undecidedCount": len(undecided_ids) if reconciled else max(0, total_cards - decided_count),
            "countsByAction": counts_by_action,
        },
        "groups": groups,
        "decisions": decisions,
        "undecidedCardIds": undecided_ids,
        "footerNote": footer,
    }
    return result


def build_arg_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="解析中英文回执。 Parse receipts and reconcile against a deck."
    )
    ap.add_argument(
        "--file",
        "-f",
        type=Path,
        default=None,
        help="回执文本路径。 Receipt file (default: stdin).",
    )
    ap.add_argument(
        "--deck",
        "-d",
        type=Path,
        default=None,
        help="用于严格对账的卡包。 Original JSON deck for strict reconciliation.",
    )
    ap.add_argument(
        "--compact",
        action="store_true",
        help="输出紧凑单行 JSON。 Print compact JSON.",
    )
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    try:
        deck = load_and_validate_deck(args.deck) if args.deck else None
    except (DeckValidationError, OSError) as exc:
        print(f"[DECK ERROR] {exc}", file=sys.stderr)
        return 1

    try:
        if args.file is not None:
            with args.file.open(encoding="utf-8") as source:
                text = source.read(MAX_RECEIPT_CHARS + 1)
        else:
            text = sys.stdin.read(MAX_RECEIPT_CHARS + 1)
    except (OSError, UnicodeError) as exc:
        print(f"[IO ERROR] 读取回执失败: {exc}", file=sys.stderr)
        return 1

    try:
        parsed = parse_receipt_text(text, deck=deck)
    except ReceiptParseError as exc:
        print(f"[PARSE ERROR] {exc}", file=sys.stderr)
        return 2
    except ReceiptReconcileError as exc:
        print(f"[RECONCILE ERROR] {exc}", file=sys.stderr)
        return 3

    if args.compact:
        print(json.dumps(parsed, ensure_ascii=False, separators=(",", ":")))
    else:
        print(json.dumps(parsed, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
