"""Shared validation and receipt-format helpers for the universal screening card deck kit.

Zero third-party dependencies (Python 3 standard library only).
"""

from __future__ import annotations

import datetime as _dt
import json
import re
from pathlib import Path
from typing import Any

DIRECTIONS = ("right", "left", "up", "down")
DIRECTION_CN = {
    "right": "右滑",
    "left": "左滑",
    "up": "上滑",
    "down": "下滑",
}
DIRECTION_EN = {key: "Swipe " + key for key in DIRECTIONS}

APP_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")
BATCH_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,47}$")
VERSION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,15}$")
SHELF_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,23}$")
CARD_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
STORAGE_KEY_RE = re.compile(
    r"^deck\.[a-z0-9][a-z0-9_-]{0,31}\.[A-Za-z0-9][A-Za-z0-9._-]{0,47}\.v1$"
)
AUDIO_FILE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,127}\.mp3$")
ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

EMBED_MAX_BYTES = 512 * 1024

DEFAULT_FINISH = {
    "enabled": True,
    "tilt": True,
    "intensity": 1.0,
    "maxDegrees": 3.1,
    "sensorTimeout": 3600,
}

DEFAULT_FIELD_LABELS = {
    "summary": "核心看点",
    "premise": "前提与现状",
    "advice": "参考建议",
    "notePlaceholder": "选填：补充备注或修改意见…",
}

DEFAULT_RECEIPT_FOOTER = (
    "仅本地筛选生成文本；须由用户主动复制并贴回给目标应用，经 "
    "parse_receipt.py 核账后方可进入下一步，不会因滑卡或本地保存自动触发任何外部写入。"
)

# Both languages share reserved separators so switching never invalidates author text.
RECEIPT = {
    "zh": {
        "header": "卡包回执", "app": "应用：", "batch": "批次：", "version": "版本：",
        "summary": "摘要：", "recipient": "接收方：", "date": "日期：", "done": "已处理：",
        "shelf": "货架：", "review": "复看日期：", "sources": "源号：",
        "directions": DIRECTION_CN, "empty": "无", "footer": "注：",
    },
    "en": {
        "header": "Deck receipt", "app": "App: ", "batch": "Batch: ", "version": "Version: ",
        "summary": "Summary: ", "recipient": "Recipient: ", "date": "Date: ", "done": "Done: ",
        "shelf": "Shelf: ", "review": "Review date: ", "sources": "Sources: ",
        "directions": DIRECTION_EN, "empty": "None", "footer": "Note: ",
    },
}
FIELD_LABELS = {
    "zh": DEFAULT_FIELD_LABELS,
    "en": {"summary": "Summary", "premise": "Context", "advice": "Next step",
           "notePlaceholder": "Add a note (optional)…"},
}
FOOTERS = {
    "zh": DEFAULT_RECEIPT_FOOTER,
    "en": ("Local review only. Copy this receipt manually and verify it with parse_receipt.py "
           "before taking action. No results are sent automatically."),
}
NOTE_LABELS = {"zh": "备注", "en": "Note"}

ALLOWED_TOP_KEYS = {
    "locale",
    "schemaVersion",
    "app",
    "appLabel",
    "batch",
    "version",
    "storageKey",
    "title",
    "subtitle",
    "fieldLabels",
    "receiptFooterNote",
    "finish",
    "shelves",
    "actions",
    "cards",
}
ALLOWED_FIELD_LABEL_KEYS = {"summary", "premise", "advice", "notePlaceholder"}
ALLOWED_FINISH_KEYS = {"enabled", "tilt", "intensity", "maxDegrees", "sensorTimeout"}
ALLOWED_SHELF_KEYS = {"id", "label", "tone"}
ALLOWED_ACTION_KEYS = {
    "label",
    "stamp",
    "description",
    "groupTitle",
    "noteLabel",
    "confirm",
    "askDate",
}
ALLOWED_CARD_KEYS = {
    "id",
    "shelf",
    "title",
    "subtitle",
    "premise",
    "advice",
    "summary",
    "badge",
    "sourceIds",
    "tags",
    "audioFile",
}


class DeckValidationError(ValueError):
    """Raised when a deck JSON file violates deck.schema.json."""


def is_valid_iso_date(value: str) -> bool:
    if not isinstance(value, str) or not ISO_DATE_RE.match(value):
        return False
    try:
        parsed = _dt.date.fromisoformat(value)
    except ValueError:
        return False
    return parsed.isoformat() == value


def _require_str(
    obj: dict[str, Any],
    key: str,
    *,
    ctx: str,
    min_len: int = 1,
    max_len: int | None = None,
    pattern: re.Pattern[str] | None = None,
) -> str:
    if key not in obj:
        raise DeckValidationError(f"{ctx}: 缺少必填字段 '{key}'")
    val = obj[key]
    if not isinstance(val, str):
        raise DeckValidationError(f"{ctx}.{key}: 必须是字符串")
    stripped = val.strip()
    if len(stripped) < min_len:
        raise DeckValidationError(f"{ctx}.{key}: 不能为空字符串")
    if max_len is not None and len(val) > max_len:
        raise DeckValidationError(f"{ctx}.{key}: 长度超过上限 {max_len}")
    if pattern is not None and not pattern.fullmatch(val):
        raise DeckValidationError(f"{ctx}.{key}: 格式不符合规范 ({val!r})")
    return val


def _receipt_field(value: str, ctx: str, reserved: str = "") -> None:
    """Prevent free text from creating receipt lines or additional fields."""
    if any(c in value for c in "\r\n\x85\u2028\u2029" + reserved):
        raise DeckValidationError(f"{ctx}: 回执字段禁止换行或包含保留字符 {reserved!r}")


def _check_extra_keys(obj: dict[str, Any], allowed: set[str], ctx: str) -> None:
    extra = sorted(set(obj.keys()) - allowed)
    if extra:
        raise DeckValidationError(f"{ctx}: 包含未定义字段 {', '.join(extra)}")


def derive_storage_key(app: str, batch: str) -> str:
    return f"deck.{app}.{batch}.v1"


def validate_deck(raw: Any) -> dict[str, Any]:
    """Validate raw deck object against deck.schema.json and return normalized copy."""
    if not isinstance(raw, dict):
        raise DeckValidationError("卡包根结构必须是 JSON 对象")
    _check_extra_keys(raw, ALLOWED_TOP_KEYS, "deck")

    locale = raw.get("locale", "zh")
    if locale not in ("zh", "en"):
        raise DeckValidationError("deck.locale: 仅支持 zh 或 en / expected zh or en")

    schema_ver = _require_str(raw, "schemaVersion", ctx="deck")
    if schema_ver != "1.0":
        raise DeckValidationError(f"deck.schemaVersion: 仅支持 '1.0'，当前为 {schema_ver!r}")

    app = _require_str(raw, "app", ctx="deck", pattern=APP_RE)
    app_label = _require_str(raw, "appLabel", ctx="deck", max_len=32)
    batch = _require_str(raw, "batch", ctx="deck", pattern=BATCH_RE)
    version = _require_str(raw, "version", ctx="deck", pattern=VERSION_RE)
    title = _require_str(raw, "title", ctx="deck", max_len=48)

    _receipt_field(title, "deck.title", "｜")
    _receipt_field(app_label, "deck.appLabel", "｜")
    expected_key = derive_storage_key(app, batch)
    if "storageKey" in raw:
        storage_key = _require_str(raw, "storageKey", ctx="deck", pattern=STORAGE_KEY_RE)
        if storage_key != expected_key:
            raise DeckValidationError(
                f"deck.storageKey: 必须与 app/batch 一致，期望 {expected_key!r}，实际 {storage_key!r}"
            )
    else:
        storage_key = expected_key

    subtitle = ""
    if "subtitle" in raw:
        if not isinstance(raw["subtitle"], str) or len(raw["subtitle"]) > 120:
            raise DeckValidationError("deck.subtitle: 必须是长度不超过 120 的字符串")
        subtitle = raw["subtitle"]

    field_labels = dict(FIELD_LABELS[locale])
    if "fieldLabels" in raw:
        fl = raw["fieldLabels"]
        if not isinstance(fl, dict):
            raise DeckValidationError("deck.fieldLabels: 必须是对象")
        _check_extra_keys(fl, ALLOWED_FIELD_LABEL_KEYS, "deck.fieldLabels")
        for key, max_len in (
            ("summary", 24),
            ("premise", 24),
            ("advice", 24),
            ("notePlaceholder", 80),
        ):
            if key in fl:
                field_labels[key] = _require_str(
                    fl, key, ctx="deck.fieldLabels", max_len=max_len
                )

    receipt_footer = FOOTERS[locale]
    if "receiptFooterNote" in raw:
        receipt_footer = _require_str(raw, "receiptFooterNote", ctx="deck", max_len=240)

    _receipt_field(receipt_footer, "deck.receiptFooterNote")
    finish = dict(DEFAULT_FINISH)
    if "finish" in raw:
        fin = raw["finish"]
        if not isinstance(fin, dict):
            raise DeckValidationError("deck.finish: 必须是对象")
        _check_extra_keys(fin, ALLOWED_FINISH_KEYS, "deck.finish")
        for bkey in ("enabled", "tilt"):
            if bkey in fin:
                if type(fin[bkey]) is not bool:
                    raise DeckValidationError(f"deck.finish.{bkey}: 必须是布尔值")
                finish[bkey] = fin[bkey]
        if "intensity" in fin:
            val = fin["intensity"]
            if isinstance(val, bool) or not isinstance(val, (int, float)) or not (0.2 <= val <= 1.35):
                raise DeckValidationError("deck.finish.intensity: 必须在 0.2 到 1.35 之间")
            finish["intensity"] = float(val)
        if "maxDegrees" in fin:
            val = fin["maxDegrees"]
            if isinstance(val, bool) or not isinstance(val, (int, float)) or not (0 <= val <= 5):
                raise DeckValidationError("deck.finish.maxDegrees: 必须在 0 到 5 之间")
            finish["maxDegrees"] = float(val)
        if "sensorTimeout" in fin:
            val = fin["sensorTimeout"]
            if type(val) is not int or not (1500 <= val <= 8000):
                raise DeckValidationError("deck.finish.sensorTimeout: 必须是 1500 到 8000 之间的整数")
            finish["sensorTimeout"] = val

    # Validate shelves
    raw_shelves = raw.get("shelves")
    if not isinstance(raw_shelves, list) or not (1 <= len(raw_shelves) <= 6):
        raise DeckValidationError("deck.shelves: 必须是包含 1 到 6 个货架的数组")
    shelves: list[dict[str, Any]] = []
    shelf_ids: set[str] = set()
    for idx, sh in enumerate(raw_shelves):
        ctx = f"deck.shelves[{idx}]"
        if not isinstance(sh, dict):
            raise DeckValidationError(f"{ctx}: 必须是对象")
        _check_extra_keys(sh, ALLOWED_SHELF_KEYS, ctx)
        sid = _require_str(sh, "id", ctx=ctx, pattern=SHELF_ID_RE)
        if sid == "all":
            raise DeckValidationError(f"{ctx}.id: 不能使用保留值 'all'")
        if sid in shelf_ids:
            raise DeckValidationError(f"{ctx}.id: 重复货架标识 {sid!r}")
        shelf_ids.add(sid)
        slabel = _require_str(sh, "label", ctx=ctx, max_len=16)
        _receipt_field(slabel, f"{ctx}.label", "｜")
        if "tone" in sh:
            tone = sh["tone"]
            if type(tone) is not int or not (0 <= tone <= 5):
                raise DeckValidationError(f"{ctx}.tone: 必须是 0 到 5 之间的整数")
        else:
            tone = idx % 6
        shelves.append({"id": sid, "label": slabel, "tone": tone})

    # Validate actions
    raw_actions = raw.get("actions")
    if not isinstance(raw_actions, dict):
        raise DeckValidationError("deck.actions: 必须是包含 right/left/up/down 的对象")
    _check_extra_keys(raw_actions, set(DIRECTIONS), "deck.actions")
    actions: dict[str, dict[str, Any]] = {}
    for direction in DIRECTIONS:
        ctx = f"deck.actions.{direction}"
        if direction not in raw_actions:
            raise DeckValidationError(f"deck.actions: 缺少必填方向 '{direction}'")
        spec = raw_actions[direction]
        if not isinstance(spec, dict):
            raise DeckValidationError(f"{ctx}: 必须是对象")
        _check_extra_keys(spec, ALLOWED_ACTION_KEYS, ctx)
        label = _require_str(spec, "label", ctx=ctx, max_len=12)
        stamp = (
            _require_str(spec, "stamp", ctx=ctx, max_len=16)
            if "stamp" in spec
            else label
        )
        desc = _require_str(spec, "description", ctx=ctx, max_len=120)
        group_title = _require_str(spec, "groupTitle", ctx=ctx, max_len=32)
        note_label = (
            _require_str(spec, "noteLabel", ctx=ctx, max_len=16)
            if "noteLabel" in spec
            else NOTE_LABELS[locale]
        )
        _receipt_field(group_title, f"{ctx}.groupTitle", "】")
        _receipt_field(note_label, f"{ctx}.noteLabel", "：")
        if "confirm" in spec:
            if type(spec["confirm"]) is not bool:
                raise DeckValidationError(f"{ctx}.confirm: 必须是布尔值")
            confirm = spec["confirm"]
        else:
            confirm = False
        if "askDate" in spec:
            if type(spec["askDate"]) is not bool:
                raise DeckValidationError(f"{ctx}.askDate: 必须是布尔值")
            ask_date = spec["askDate"]
        else:
            ask_date = False
        actions[direction] = {
            "key": direction,
            "directionLabel": RECEIPT[locale]["directions"][direction],
            "label": label,
            "stamp": stamp,
            "description": desc,
            "groupTitle": group_title,
            "noteLabel": note_label,
            "confirm": confirm,
            "askDate": ask_date,
        }

    # Validate cards
    raw_cards = raw.get("cards")
    if not isinstance(raw_cards, list) or not (1 <= len(raw_cards) <= 100):
        raise DeckValidationError("deck.cards: 必须是包含 1 到 100 张卡片的数组")
    cards: list[dict[str, Any]] = []
    card_ids: set[str] = set()
    for idx, card in enumerate(raw_cards):
        ctx = f"deck.cards[{idx}]"
        if not isinstance(card, dict):
            raise DeckValidationError(f"{ctx}: 必须是对象")
        _check_extra_keys(card, ALLOWED_CARD_KEYS, ctx)
        cid = _require_str(card, "id", ctx=ctx, pattern=CARD_ID_RE)
        if cid in card_ids:
            raise DeckValidationError(f"{ctx}.id: 重复卡片编号 {cid!r}")
        card_ids.add(cid)
        cshelf = _require_str(card, "shelf", ctx=ctx)
        if cshelf not in shelf_ids:
            raise DeckValidationError(
                f"{ctx}.shelf: 未知货架 {cshelf!r}，可选值为 {sorted(shelf_ids)}"
            )
        ctitle = _require_str(card, "title", ctx=ctx, max_len=80)
        _receipt_field(ctitle, f"{ctx}.title", "｜")
        cpremise = _require_str(card, "premise", ctx=ctx, max_len=400)
        cadvice = _require_str(card, "advice", ctx=ctx, max_len=400)

        norm_card: dict[str, Any] = {
            "id": cid,
            "shelf": cshelf,
            "title": ctitle,
            "premise": cpremise,
            "advice": cadvice,
        }
        if "subtitle" in card:
            if not isinstance(card["subtitle"], str) or len(card["subtitle"]) > 120:
                raise DeckValidationError(f"{ctx}.subtitle: 必须是长度不超过 120 的字符串")
            if card["subtitle"].strip():
                norm_card["subtitle"] = card["subtitle"].strip()
        if "summary" in card:
            if not isinstance(card["summary"], str) or len(card["summary"]) > 240:
                raise DeckValidationError(f"{ctx}.summary: 必须是长度不超过 240 的字符串")
            if card["summary"].strip():
                norm_card["summary"] = card["summary"]
        if "badge" in card:
            if not isinstance(card["badge"], str) or len(card["badge"]) > 24:
                raise DeckValidationError(f"{ctx}.badge: 必须是长度不超过 24 的字符串")
            if card["badge"].strip():
                norm_card["badge"] = card["badge"]
        if "sourceIds" in card:
            sids = card["sourceIds"]
            if not isinstance(sids, list) or len(sids) > 16:
                raise DeckValidationError(f"{ctx}.sourceIds: 必须是最多 16 项的字符串数组")
            clean_sids: list[str] = []
            for j, item in enumerate(sids):
                if not isinstance(item, str) or not item.strip() or len(item) > 64:
                    raise DeckValidationError(f"{ctx}.sourceIds[{j}]: 必须是非空字符串(<=64)")
                _receipt_field(item, f"{ctx}.sourceIds[{j}]", "｜、")
                clean_sids.append(item)
            if clean_sids:
                norm_card["sourceIds"] = clean_sids
        if "tags" in card:
            tags = card["tags"]
            if not isinstance(tags, list) or len(tags) > 8:
                raise DeckValidationError(f"{ctx}.tags: 必须是最多 8 项的字符串数组")
            clean_tags: list[str] = []
            for j, item in enumerate(tags):
                if not isinstance(item, str) or not item.strip() or len(item) > 24:
                    raise DeckValidationError(f"{ctx}.tags[{j}]: 必须是非空字符串(<=24)")
                clean_tags.append(item)
            if clean_tags:
                norm_card["tags"] = clean_tags
        if "audioFile" in card:
            afile = _require_str(card, "audioFile", ctx=ctx, pattern=AUDIO_FILE_RE)
            parts = Path(afile).parts
            if ".." in parts or afile.startswith("/"):
                raise DeckValidationError(f"{ctx}.audioFile: 禁止包含路径穿越或绝对路径")
            norm_card["audioFile"] = afile

        cards.append(norm_card)

    # Translate defaults only. Explicit labels and notes are authored data.
    translations = {
        lang: {
            "fields": {**FIELD_LABELS[lang], **raw.get("fieldLabels", {})},
            "notes": {d: raw_actions[d].get("noteLabel", NOTE_LABELS[lang]) for d in DIRECTIONS},
            "footer": raw.get("receiptFooterNote", FOOTERS[lang]),
        }
        for lang in RECEIPT
    }
    normalized = {
        "locale": locale,
        "translations": translations,
        "schemaVersion": schema_ver,
        "app": app,
        "appLabel": app_label,
        "batch": batch,
        "version": version,
        "storageKey": storage_key,
        "title": title,
        "subtitle": subtitle,
        "fieldLabels": field_labels,
        "receiptFooterNote": receipt_footer,
        "finish": finish,
        "shelves": shelves,
        "actions": actions,
        "cards": cards,
    }

    # Escaped lone surrogates survive json.loads but cannot be written as UTF-8.
    try:
        json.dumps(normalized, ensure_ascii=False).encode("utf-8")
    except UnicodeEncodeError as exc:
        raise DeckValidationError("卡包包含无效 Unicode 字符") from exc
    return normalized


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise DeckValidationError("卡包 JSON 对象存在重复字段")
    return obj


def load_and_validate_deck(path: Path) -> dict[str, Any]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object)
    except FileNotFoundError as exc:
        raise DeckValidationError(f"找不到卡包文件: {path}") from exc
    except DeckValidationError:
        raise
    except (ValueError, RecursionError) as exc:
        raise DeckValidationError(f"卡包 JSON 解析失败 ({path}): {exc}") from exc
    return validate_deck(raw)


def format_receipt_header(app: str, batch: str, version: str, locale: str = "zh") -> str:
    r = RECEIPT[locale]
    return f"【{r['header']}｜{r['app']}{app}｜{r['batch']}{batch}｜{r['version']}{version}】"


def format_receipt(
    deck: dict[str, Any],
    decisions: dict[str, dict[str, Any]],
    notes: dict[str, str] | None = None,
    date_str: str | None = None,
    locale: str | None = None,
) -> str:
    """Format canonical receipt text identical to the HTML client generator."""
    if locale is None:
        locale = deck["locale"]
    if locale not in ("zh", "en"):
        raise DeckValidationError("Invalid receipt locale")
    r = RECEIPT[locale]
    labels = deck["translations"][locale]
    notes = notes or {}
    today = date_str or _dt.date.today().isoformat()
    shelf_map = {s["id"]: s["label"] for s in deck["shelves"]}
    done_count = sum(1 for c in deck["cards"] if c["id"] in decisions)

    lines = [
        format_receipt_header(deck["app"], deck["batch"], deck["version"], locale),
        (
            f"{r['summary']}{deck['title']}｜{r['recipient']}{deck['appLabel']}｜"
            f"{r['date']}{today}｜{r['done']}{done_count} / {len(deck['cards'])}"
        ),
        "",
    ]

    for direction in DIRECTIONS:
        act = deck["actions"][direction]
        lines.append(f"【{r['directions'][direction]}｜{act['groupTitle']}】")
        items = [
            c
            for c in deck["cards"]
            if decisions.get(c["id"], {}).get("action") == direction
        ]
        if not items:
            lines.append(r["empty"])
        else:
            for idx, card in enumerate(items, start=1):
                rec = decisions[card["id"]]
                head = (
                    f"{idx}. [{card['id']}] {card['title']}"
                    f"｜{r['shelf']}{shelf_map[card['shelf']]}"
                )
                review_date = (rec.get("reviewDate") or "").strip()
                if review_date:
                    head += f"｜{r['review']}{review_date}"
                source_ids = card.get("sourceIds") or []
                if source_ids:
                    head += f"｜{r['sources']}{'、'.join(source_ids)}"
                lines.append(head)
                note = (notes.get(card["id"]) or "").strip()
                if note:
                    flat_note = re.sub(r"\s*[\r\n\x85\u2028\u2029]\s*", " / ", note)
                    lines.append(f"   {labels['notes'][direction]}：{flat_note}")
        lines.append("")

    lines.append(r["footer"] + labels["footer"])
    return "\n".join(lines)
