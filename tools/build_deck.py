#!/usr/bin/env python3
"""Universal screening card deck HTML generator.

Zero third-party dependencies (Python 3 standard library only).
Integrates the reusable stacked optical finish component (`整叠光影`) and
on-demand offline capsule audio player (`assets/player/`), supporting two modes:
  - `--mode offline`: Standalone offline HTML (optional local MP3 capsule player; zero audio embedded by default).
  - `--mode embed`: Sandboxed inline-embed HTML with strict static compliance gates.
"""

from __future__ import annotations

import argparse
import base64
import html as _html
import json
import re
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
TEMPLATE_ROOT = SCRIPT_DIR.parent
FINISH_DIR = TEMPLATE_ROOT / "assets" / "finish"
PLAYER_DIR = TEMPLATE_ROOT / "assets" / "player"

if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from deck_common import (  # noqa: E402
    RECEIPT,
    EMBED_MAX_BYTES,
    DeckValidationError,
    load_and_validate_deck,
)


class ComplianceError(RuntimeError):
    """Raised when a generated embed HTML violates any static compliance gate."""


def safe_json_for_script(obj: Any) -> str:
    """Serialize JSON safely for inline <script> blocks (blocks </script> injection)."""
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    return (
        raw.replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def _load_finish_assets() -> tuple[str, str]:
    finish_css = (FINISH_DIR / "finish.css").read_text(encoding="utf-8")
    finish_js = (FINISH_DIR / "finish.js").read_text(encoding="utf-8")
    return finish_css, finish_js


def _collect_offline_audio(
    deck: dict[str, Any],
    deck_dir: Path,
    audio_dir: Path | None,
    ignore_missing: bool,
) -> dict[str, str]:
    """Encode local MP3 files referenced by cards[].audioFile (offline mode only)."""
    bank: dict[str, str] = {}
    base_dir = audio_dir.resolve() if audio_dir is not None else deck_dir.resolve()
    for card in deck["cards"]:
        rel = card.get("audioFile")
        if not rel:
            continue
        candidate = (base_dir / rel).resolve()
        try:
            candidate.relative_to(base_dir)
        except ValueError as exc:
            raise DeckValidationError(
                f"卡片 {card['id']} 的 audioFile 超出允许音频目录: {rel}"
            ) from exc
        if not candidate.is_file():
            if ignore_missing:
                continue
            raise DeckValidationError(
                f"卡片 {card['id']} 引用的本地音频文件不存在: {rel}"
            )
        raw = candidate.read_bytes()
        if not raw:
            raise DeckValidationError(f"卡片 {card['id']} 引用的本地音频文件为空: {rel}")
        bank[card["id"]] = base64.b64encode(raw).decode("ascii")
    return bank


def _render_static_fallback(deck: dict[str, Any]) -> str:
    """Render no-JS static checklist inside #cc-sheet."""
    fl = deck["fieldLabels"]
    en = deck["locale"] == "en"
    colon = ": " if en else "："
    checklist = "Static list" if en else "静态清单"
    shelves = deck["shelves"]
    cards_by_shelf: dict[str, list[dict[str, Any]]] = {s["id"]: [] for s in shelves}
    for card in deck["cards"]:
        cards_by_shelf[card["shelf"]].append(card)

    parts = [
        '    <div class="cc-static-fallback">',
        '     <div class="cc-noscript-tip" role="note">',
        "      <strong>Scripts are off. Swipe and button controls are unavailable.</strong>" if en else
        "      <strong>当前预览环境未启用脚本，四向滑动与交互按钮暂不生效</strong>",
        (
            f"      <p>{_html.escape(deck['title'])} · {len(deck['cards'])} cards. "
            f"Open in a browser with scripts enabled to review and copy a receipt "
            f"for {_html.escape(deck['appLabel'])}.</p>" if en else
            f"      <p>以下为「{_html.escape(deck['title'])}」静态清单（共 {len(deck['cards'])} 张）。"
            f"请在启用脚本的浏览器中打开、筛选并复制完整回执，交给"
            f"「{_html.escape(deck['appLabel'])}」核账。</p>"
        ),
        "     </div>",
    ]
    for sh in shelves:
        items = cards_by_shelf[sh["id"]]
        if not items:
            continue
        parts.append(
            f'     <details class="cc-static-group" data-tone="{sh["tone"]}" open>'
        )
        parts.append(
            f'      <summary><span class="cc-static-gname">{_html.escape(sh["label"])} · '
            f'{len(items)}{"" if en else " 张"}</span><span class="cc-static-gsub">{checklist}</span></summary>'
        )
        parts.append('      <div class="cc-static-list">')
        for card in items:
            badge_html = (
                f'<span class="cc-static-badge">{_html.escape(card["badge"])}</span>'
                if card.get("badge")
                else ""
            )
            parts.append(
                f'       <div class="cc-static-item" data-static-id="{_html.escape(card["id"])}">'
            )
            parts.append(
                f'        <div class="cc-static-head"><h4>[{_html.escape(card["id"])}] '
                f'{_html.escape(card["title"])}</h4>{badge_html}</div>'
            )
            if card.get("subtitle"):
                parts.append(f'        <p>{_html.escape(card["subtitle"])}</p>')
            if card.get("summary"):
                parts.append(
                    f'        <p class="cc-static-val"><b>{_html.escape(fl["summary"])}{colon}</b>'
                    f'{_html.escape(card["summary"])}</p>'
                )
            parts.append(
                f'        <p class="cc-static-pre"><b>{_html.escape(fl["premise"])}{colon}</b>'
                f'{_html.escape(card["premise"])}</p>'
            )
            parts.append(
                f'        <p class="cc-static-adv"><b>{_html.escape(fl["advice"])}{colon}</b>'
                f'{_html.escape(card["advice"])}</p>'
            )
            chips: list[str] = []
            for sid in card.get("sourceIds") or []:
                chips.append(f'<span class="cc-id-chip">{_html.escape(sid)}</span>')
            for tag in card.get("tags") or []:
                chips.append(f'<span class="cc-tag-chip">#{_html.escape(tag)}</span>')
            if chips:
                parts.append(f'        <div class="cc-ids">{"".join(chips)}</div>')
            parts.append("       </div>")
        parts.append("      </div>")
        parts.append("     </details>")
    parts.append("    </div>")
    return "\n".join(parts)


def _render_shelf_pills(deck: dict[str, Any]) -> str:
    counts: dict[str, int] = {s["id"]: 0 for s in deck["shelves"]}
    for card in deck["cards"]:
        counts[card["shelf"]] += 1
    pills = [
        f'   <button type="button" class="cc-pill" data-shelf="all" data-tone="all" aria-pressed="true">'
        f'{"All" if deck["locale"] == "en" else "全部"} ({len(deck["cards"])})</button>'
    ]
    for sh in deck["shelves"]:
        pills.append(
            f'   <button type="button" class="cc-pill" data-shelf="{_html.escape(sh["id"])}" '
            f'data-tone="{sh["tone"]}" aria-pressed="false">'
            f'{_html.escape(sh["label"])} ({counts[sh["id"]]})</button>'
        )
    return "\n".join(pills)


BASE_CSS = r"""
html{
 color-scheme:light dark;
 margin:0;
 padding:0;
 width:100%;
 overflow-x:clip;
 -webkit-text-size-adjust:100%;
}
body{
 box-sizing:border-box;
 min-height:0;
 width:100%;
 margin:0;
 padding:0;
 overflow-x:clip;
 background:var(--background,light-dark(#ffffff,#141615));
 color:var(--foreground,light-dark(#1f2926,#edf1ee));
}
body[data-mode="offline"]{
 background:var(--background,light-dark(#f4f6f3,#121514));
}
#cc-lab{
 box-sizing:border-box;
 width:100%;
 max-width:720px;
 margin:0 auto;
 padding:6px 10px 14px;
 container:wallet/inline-size;
}
body[data-mode="offline"] #cc-lab{
 max-width:560px;
 padding:14px 12px 28px;
}
#cc-app{
 --desk:var(--background,light-dark(#ffffff,#141615));
 --sheet:var(--card,light-dark(#fffefa,#242826));
 --sheet-fg:var(--card-foreground,var(--foreground,light-dark(#1f2926,#edf1ee)));
 --panel:var(--muted,light-dark(#ecefe9,#1e2220));
 --pen:var(--foreground,light-dark(#1f2926,#edf1ee));
 --soft:var(--muted-foreground,light-dark(#5b6661,#adb8b2));
 --edge:var(--border,light-dark(#d8ddd7,#39423d));
 --lift:light-dark(#24392e14,#0005);
 --jade:light-dark(#215f4c,#9ed4b8);
 --fill:light-dark(#245e4d,#a7dbc4);
 --on:light-dark(#ffffff,#132c23);
 --gold:light-dark(#935722,#ebbc78);
 --ice:light-dark(#375d82,#98c2e6);
 --rust:light-dark(#7c4b3c,#d89d88);
 --hover:var(--secondary,light-dark(#e8ece7,#272d2a));
 --hover-bg:var(--accent,light-dark(#dfe6df,#2d3531));
 --hover-fg:var(--accent-foreground,var(--pen));
 --cream:light-dark(#ffffff,#f5faf7);
 --shade:light-dark(#0c1a2130,#0006);
 --round:var(--radius,18px);
 --gap:46px;
 --cursor-interaction:pointer;
 font:400 14px/1.5 var(--font-sans,-apple-system,BlinkMacSystemFont,"PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif);
 letter-spacing:0;
 color:var(--pen);
 background:transparent;
 border:0;
 border-radius:0;
 overflow-x:clip;
 padding:0;
 margin:0;
 width:100%;
}
#cc-app,#cc-app *{box-sizing:border-box}
#cc-app :where(h1,h2,h3,h4,p,ul,li,article){margin:0}
#cc-app :where(button,input,textarea,select){color:inherit;font:inherit}
#cc-app button{
 border:0;
 border-radius:11px;
 background:transparent;
 display:inline-flex;
 align-items:center;
 justify-content:center;
 line-height:1.28;
 font-weight:520;
 gap:5px;
 padding:7px 10px;
 min-height:36px;
 cursor:var(--cursor-interaction,pointer);
 transition:background .18s,transform .15s,border-color .18s,color .18s;
 touch-action:manipulation;
}
#cc-app :is(button,select,input,summary,.cc-titlebar):focus-visible{
 outline:2px solid var(--jade);
 outline-offset:-2px;
}
#cc-app .cc-cover button:focus-visible{outline-color:var(--cream)}
#cc-app button:disabled{opacity:.38;cursor:default}
#cc-app button:active:not(:disabled){transform:scale(.97)}
@media(hover:hover){
 #cc-app button:not(.cc-main):not(.cc-danger):not(.cc-row):not([aria-pressed="true"]):not([data-has-done="true"]):hover:not(:disabled){background:var(--hover-bg);color:var(--hover-fg)}
}
#cc-app i[data-ic]{display:inline-flex;flex:none}
#cc-app i[data-ic] svg{width:16px;height:16px}
#cc-app [hidden]{display:none!important}
#cc-app .cc-space{flex:1;min-width:4px}

/* Header */
#cc-app .cc-head{
 display:flex;
 align-items:center;
 gap:7px;
 padding:4px 0 6px;
 min-width:0;
}
#cc-app #cc-locale{
 font-size:12px;gap:4px;white-space:nowrap;flex:none;
 padding:5px;color:var(--soft);border-radius:8px
}
html[lang="en"] #cc-locale [lang="en"],html[lang="zh-CN"] #cc-locale [lang="zh"]{
 color:var(--jade);font-weight:700
}
#cc-app .cc-tabs b{font-weight:inherit}
#cc-app .cc-logo{width:22px;height:22px;color:var(--jade);flex:none}
#cc-app h1{
 font-size:16.5px;
 font-weight:640;
 letter-spacing:.01em;
 overflow-wrap:anywhere;
 min-width:0;
}
#cc-app .cc-progress{
 font-size:11px;
 font-weight:560;
 color:var(--jade);
 background:color-mix(in srgb,var(--jade),transparent 88%);
 padding:3px 8px;
 border-radius:999px;
 font-variant-numeric:tabular-nums;
 white-space:nowrap;
 flex:none;
}
#cc-app #cc-copy-btn{
 background:var(--sheet);
 border:1px solid var(--edge);
 padding:6px 11px;
 border-radius:999px;
 font-size:12px;
 font-weight:580;
 box-shadow:0 1px 2px var(--lift);
 white-space:nowrap;
 flex:none;
}
#cc-app #cc-copy-btn[data-has-done="true"]{
 background:var(--fill);
 color:var(--on);
 border-color:transparent;
}
#cc-app #cc-copy-btn[data-has-done="true"]:hover:not(:disabled){
 background:color-mix(in srgb,var(--fill),var(--on) 10%);
}
#cc-app .cc-subtitle{
 font-size:12px;
 color:var(--soft);
 margin:-2px 0 7px;
 line-height:1.45;
 overflow-wrap:anywhere;
}

/* Shelf filter capsules */
#cc-app .cc-shelves{
 display:flex;
 flex-wrap:wrap;
 gap:6px;
 padding:2px 0 8px;
}
#cc-app .cc-pill{
 flex:1 1 auto;
 min-width:0;
 padding:6px 9px;
 min-height:34px;
 border-radius:999px;
 font-size:12px;
 font-weight:540;
 color:var(--soft);
 background:var(--panel);
 border:1px solid transparent;
 white-space:normal;
 overflow-wrap:anywhere;
 font-variant-numeric:tabular-nums;
}
#cc-app .cc-pill[aria-pressed="true"]{
 color:var(--cream);
 border-color:transparent;
 box-shadow:0 1px 4px var(--lift);
}
#cc-app .cc-pill[data-tone="all"][aria-pressed="true"]{background:light-dark(#2b4c42,#356657)}
#cc-app .cc-pill[data-tone="0"][aria-pressed="true"]{background:light-dark(#246b57,#28725d)}
#cc-app .cc-pill[data-tone="1"][aria-pressed="true"]{background:light-dark(#32567c,#39628b)}
#cc-app .cc-pill[data-tone="2"][aria-pressed="true"]{background:light-dark(#8b5234,#945838)}
#cc-app .cc-pill[data-tone="3"][aria-pressed="true"]{background:light-dark(#644174,#734b85)}
#cc-app .cc-pill[data-tone="4"][aria-pressed="true"]{background:light-dark(#4e6632,#5a753a)}
#cc-app .cc-pill[data-tone="5"][aria-pressed="true"]{background:light-dark(#415268,#4d617a)}

/* View Tabs */
#cc-app .cc-tabs{
 position:relative;
 display:flex;
 align-items:center;
 gap:12px;
 border-bottom:1px solid color-mix(in srgb,var(--edge),transparent 40%);
 padding-bottom:2px;
}
#cc-app .cc-tabs button{
 padding:0 2px;
 min-height:34px;
 font-size:13px;
 border-radius:0;
 color:var(--soft);
 white-space:nowrap;
}
#cc-app .cc-tabs button[aria-pressed="true"]{
 color:var(--pen);
 box-shadow:inset 0 -2px var(--jade);
 font-weight:600;
}
#cc-app .cc-tabs span{font-variant-numeric:tabular-nums}
#cc-app #cc-spread{
 font-size:12px;
 color:var(--soft);
 border-radius:8px;
 padding:4px 8px;
}

/* Desk & Wallet palette (6 low-saturation shelf tones) */
#cc-app .cc-desk{
 position:relative;
 isolation:isolate;
 margin:11px 0 6px;
 perspective:1160px;
}
#cc-app .cc-wallet[data-kind="0"]{--base:light-dark(#1f6450,#1a5443);--light:light-dark(#327c66,#2c6d5a)}
#cc-app .cc-wallet[data-kind="1"]{--base:light-dark(#2e5176,#274463);--light:light-dark(#456a92,#3a5d82)}
#cc-app .cc-wallet[data-kind="2"]{--base:light-dark(#834b30,#724129);--light:light-dark(#a16242,#8f5638)}
#cc-app .cc-wallet[data-kind="3"]{--base:light-dark(#5b3a6b,#4d305c);--light:light-dark(#764f8a,#664378)}
#cc-app .cc-wallet[data-kind="4"]{--base:light-dark(#465c2d,#3a4d24);--light:light-dark(#5d783d,#4f6733)}
#cc-app .cc-wallet[data-kind="5"]{--base:light-dark(#3a4b61,#303f52);--light:light-dark(#506580,#43566e)}

#cc-app [data-wf-surface][data-kind="0"]{--wf-hue:#126d59;--wf-deep:#062522;--wf-accent:#4ef0c9}
#cc-app [data-wf-surface][data-kind="1"]{--wf-hue:#28538c;--wf-deep:#091528;--wf-accent:#7aaeff}
#cc-app [data-wf-surface][data-kind="2"]{--wf-hue:#995534;--wf-deep:#321711;--wf-accent:#ffc187}
#cc-app [data-wf-surface][data-kind="3"]{--wf-hue:#6e3f85;--wf-deep:#21112b;--wf-accent:#d9a6ff}
#cc-app [data-wf-surface][data-kind="4"]{--wf-hue:#536e2f;--wf-deep:#1a260d;--wf-accent:#b8eb7a}
#cc-app [data-wf-surface][data-kind="5"]{--wf-hue:#3e5875;--wf-deep:#121b26;--wf-accent:#9ec8f5}

/* Stacked card heads */
#cc-app #cc-list{position:relative}
#cc-app #cc-list[data-wf-field]{--wf-overlap:-8px}
#cc-app .cc-row{
 display:flex;
 isolation:isolate;
 align-items:center;
 position:relative;
 justify-content:flex-start;
 width:calc(100% - 2 * var(--inset,0%));
 margin-inline:auto;
 gap:8px;
 padding:0 15px;
 height:var(--gap);
 font-size:13.5px;
 text-align:left;
 font-weight:550;
 color:var(--cream);
 border-radius:var(--round) var(--round) 0 0;
}
#cc-app .cc-row:before,#cc-app .cc-cover{
 background:linear-gradient(112deg,var(--light),var(--base));
 box-shadow:0 -2px 12px var(--shade),inset 0 1px color-mix(in srgb,var(--cream),transparent 80%);
 border-radius:var(--round);
}
#cc-app .cc-row:before{
 content:"";
 position:absolute;
 z-index:-1;
 inset:0 0 -34px;
}
#cc-app #cc-list[data-wf-field] .cc-row:before{
 background:
  linear-gradient(116deg,transparent calc(var(--wf-at) - 22%),#ffffff0b calc(var(--wf-at) - 9%),
    #ffeef433 calc(var(--wf-at) - 3%),#bfffe42e var(--wf-at),#97d6ff21 calc(var(--wf-at) + 5%),transparent calc(var(--wf-at) + 17%)),
  radial-gradient(ellipse 36% 54px at var(--wf-at) 12px,#f5fffe29,transparent 96%),
  linear-gradient(112deg,color-mix(in srgb,var(--light),#061626 28%),color-mix(in srgb,var(--base),#061222 49%));
}
#cc-app #cc-list .cc-row:last-child:before{bottom:-148px}
#cc-app #cc-list[data-open="true"] .cc-row:last-child:before{bottom:-8px}
#cc-app #cc-list[data-open="true"] .cc-row:last-child:after{border-radius:var(--round)}
#cc-app #cc-list[data-open="true"]{padding-bottom:10px}
#cc-app .cc-row:hover:before{filter:brightness(1.07)}
#cc-app .cc-row:hover:not(:disabled){background:none}
#cc-app .cc-row:active:not(:disabled){transform:translateY(-2px)}
#cc-app .cc-row:focus-visible{z-index:3;outline:2px solid var(--cream);outline-offset:-3px}
#cc-app .cc-emblem{
 display:inline-grid;
 place-items:center;
 width:26px;
 height:26px;
 flex:none;
 background:color-mix(in srgb,var(--cream),transparent 84%);
 border-radius:50%;
}
#cc-app .cc-emblem i svg{width:14px;height:14px}
#cc-app .cc-row-shelf{
 font-size:11.5px;
 font-weight:560;
 padding:1px 6px;
 border-radius:999px;
 background:color-mix(in srgb,var(--cream),transparent 84%);
 white-space:nowrap;
 flex:none;
}
#cc-app .cc-row-title{
 overflow:hidden;
 white-space:nowrap;
 text-overflow:ellipsis;
 min-width:0;
 flex:1;
}
#cc-app #cc-list[data-wf-field] .cc-row-title{text-shadow:0 1px 3px #09183077}
#cc-app .cc-row-type{
 white-space:nowrap;
 font-size:11px;
 font-weight:480;
 opacity:1;
 flex:none;
 padding:2px 6px;
 border-radius:6px;
 background:#07162566;
}
#cc-app .cc-row .cc-arrow{opacity:.78;flex:none}

/* Front Sheet */
#cc-app .cc-sheet{
 isolation:isolate;
 position:relative;
 min-height:300px;
 padding:18px 16px;
 display:flex;
 flex-direction:column;
 overflow:hidden;
 border-radius:var(--round);
 background:var(--sheet);
 color:var(--sheet-fg);
 box-shadow:0 1px 3px var(--lift),0 9px 21px var(--lift);
 border:1px solid var(--edge);
 overflow-wrap:anywhere;
 transform-origin:50% 100%;
}
#cc-app .cc-sheet.cc-front{
 display:block;
 min-height:0;
 padding:0;
 border:0;
 box-shadow:0 -3px 16px var(--shade),0 8px 16px var(--lift);
}
#cc-app .cc-sheet.cc-front[data-wf-surface]{
 box-shadow:0 -3px 12px #02081029,0 1px 3px #07101921,
   var(--wf-shadow-x) var(--wf-shadow-y) var(--wf-blur) color-mix(in srgb,var(--wf-deep) 24%,transparent);
}
#cc-app .cc-sheet[data-drag] .cc-cover{
 user-select:none;
 -webkit-user-select:none;
 cursor:grab;
}
#cc-app .cc-sheet[data-drag] .cc-cover:active{cursor:grabbing}
#cc-app .cc-sheet[data-drag] .cc-cover:before,#cc-app .cc-sheet[data-drag] .cc-cover:after{content:none}
#cc-app .cc-sheet[data-stamp]:after{
 content:attr(data-stamp);
 position:absolute;
 left:50%;
 top:24%;
 transform:translate(-50%,-50%) rotate(-5deg);
 color:var(--stamp-color,var(--jade));
 border:3px solid currentColor;
 padding:5px 16px;
 border-radius:11px;
 font-size:18px;
 font-weight:700;
 max-width:90%;
 width:max-content;
 overflow-wrap:anywhere;
 background:var(--sheet);
 box-shadow:0 4px 24px var(--lift);
 pointer-events:none;
 z-index:5;
}

/* Front Cover (Draggable optical surface) */
#cc-app .cc-cover{
 position:relative;
 isolation:isolate;
 color:var(--cream);
 box-shadow:none;
 overflow:hidden;
 touch-action:none;
 padding:16px 18px 18px;
 border-radius:var(--round) var(--round) 0 0;
}
#cc-app [data-wf-surface] .cc-cover{
 background:var(--wf-deep);
 color:var(--wf-ink);
}
#cc-app .cc-grip{
 width:34px;
 height:4px;
 position:absolute;
 top:8px;
 left:calc(50% - 17px);
 opacity:.44;
 background:var(--cream);
 border-radius:6px;
}
#cc-app .cc-face{
 display:flex;
 align-items:center;
 gap:7px;
 font-size:12.5px;
 font-weight:540;
 margin-top:4px;
}
#cc-app .cc-face-shelf{font-weight:600;white-space:nowrap}
#cc-app .cc-face-badge{
 font-size:11.5px;
 font-weight:500;
 padding:2px 8px;
 border-radius:999px;
 background:color-mix(in srgb,var(--cream),transparent 82%);
 white-space:nowrap;
}
#cc-app [data-wf-cover] .cc-face-badge{
 background:#0b152455;
 box-shadow:inset 0 1px 0 #f3ffff36;
}
#cc-app .cc-face-pos{
 margin-left:auto;
 font-size:11.5px;
 opacity:.96;
 font-variant-numeric:tabular-nums;
 white-space:nowrap;
}
#cc-app button.cc-question{
 position:relative;
 z-index:3;
 flex:none;
 width:32px;
 height:32px;
 min-width:32px;
 min-height:32px;
 padding:0;
 border-radius:50%;
 color:inherit;
 background:#0b152445;
}
#cc-app .cc-focus{
 display:flex;
 align-items:center;
 justify-content:space-between;
 gap:10px;
 margin-top:12px;
}
#cc-app .cc-focus>div{min-width:0;flex:1}
#cc-app .cc-cover h2{
 font-size:19.5px;
 line-height:1.34;
 font-weight:640;
 color:inherit;
 text-wrap:pretty;
}
#cc-app .cc-peek{
 position:absolute;inset:0;width:100%;height:100%;background:transparent!important;
 border-radius:inherit;cursor:inherit;touch-action:none;z-index:2;transform:none!important
}
#cc-app .cc-peek:focus-visible{outline:2px solid var(--cream);outline-offset:-5px}
#cc-app .cc-linkline{font-size:12.5px;font-weight:440;line-height:1.45;opacity:.91;margin-top:6px;letter-spacing:.02em}

/* Card Details (Non-draggable safe input area) */
#cc-app .cc-details{
 padding:16px;
 cursor:default;
}
#cc-app .cc-field{margin-bottom:10px}
#cc-app .cc-label{
 font-size:11.5px;
 font-weight:600;
 color:var(--soft);
 letter-spacing:.02em;
 margin-bottom:3px;
}
#cc-app .cc-value{
 font-size:14px;
 line-height:1.58;
 color:var(--pen);
}
#cc-app .cc-premise{
 font-size:13.5px;
 line-height:1.56;
 color:var(--soft);
}
#cc-app .cc-advice{
 margin:9px 0 11px;
 padding:9px 11px;
 border-radius:11px;
 border-left:3.5px solid var(--jade);
 background:color-mix(in srgb,var(--jade),transparent 91%);
 box-shadow:inset 0 0 0 1px color-mix(in srgb,var(--jade),transparent 80%);
}
#cc-app .cc-advice .cc-advice-label{
 font-size:11.5px;
 font-weight:650;
 color:var(--jade);
 letter-spacing:.02em;
 margin-bottom:3px;
}
#cc-app .cc-advice .cc-advice-text{
 font-size:13.5px;
 font-weight:530;
 line-height:1.52;
 color:var(--pen);
}
#cc-app .cc-static-adv{
 font-size:12.5px;
 line-height:1.52;
 color:var(--pen);
 padding:6px 8px;
 border-radius:8px;
 border-left:3px solid var(--jade);
 background:color-mix(in srgb,var(--jade),transparent 91%);
}
#cc-app .cc-static-adv b{font-weight:640;color:var(--jade)}
@container wallet (width < 390px){
 #cc-app .cc-advice{padding:8px 10px;margin:8px 0 9px}
 #cc-app .cc-advice .cc-advice-text{font-size:13px}
 #cc-app .cc-details .cc-value{font-size:13.5px}
 #cc-app .cc-details .cc-premise{font-size:12px}
}
#cc-app .cc-note{
 display:block;
 resize:none;
 min-height:48px;
 max-height:134px;
 width:100%;
 font-size:16px;
 line-height:1.48;
 margin-top:10px;
 padding:9px 11px;
 border-radius:12px;
 border:1px solid var(--edge);
 background:var(--desk);
 color:var(--pen);
 user-select:text;
 -webkit-user-select:text;
 cursor:text;
}
#cc-app .cc-note:focus{
 outline:2px solid color-mix(in srgb,var(--ring,var(--jade)),transparent 45%);
 outline-offset:-1px;
 border-color:var(--jade);
}
#cc-app .cc-note::placeholder{color:var(--soft);font-size:12.5px}

/* Mobile IME writing bar */
#cc-app .cc-writing-head{
 display:none;
 align-items:center;
 justify-content:space-between;
 gap:8px;
 margin-top:8px;
 padding:6px 10px;
 border-radius:10px;
 background:var(--panel);
 font-size:12px;
}
#cc-app .cc-note{scroll-margin-block:54px 18px}
#cc-app[data-writing] :is(.cc-head,.cc-subtitle,#cc-disk,.cc-shelves,.cc-tabs,.cc-foot,footer,#cc-status,.cc-cover,.cc-field,.cc-titlebar,.cc-subhead,.cc-blurb,.cc-ids,.cc-choices,.cc-form label){display:none}
#cc-app[data-writing] #cc-list{display:none}
#cc-app[data-writing] .cc-desk{margin:0;min-height:var(--writing-room,330px)}
#cc-app[data-writing] .cc-sheet{padding:4px 10px 12px;min-height:0;overflow:visible}
#cc-app[data-writing] .cc-details{padding:0}
#cc-app[data-writing] .cc-writing-head{display:flex;align-items:center;gap:8px;font-size:13px}
#cc-app .cc-writing-head strong{flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0}
#cc-app .cc-writing-head button{min-height:44px;flex-shrink:0;font-size:14px;color:var(--jade);font-weight:600}
#cc-app[data-writing] .cc-note{
 margin:0;font-size:16px;resize:none;height:var(--note-height,106px);min-height:50px;
 overflow-y:auto;overscroll-behavior:contain;touch-action:pan-y;line-height:1.45;
}
#cc-app[data-writing] :is(.cc-form,.cc-actions,.cc-moves){margin:8px 0 0;padding-block:0;border:0}
#cc-app[data-writing] .cc-form{gap:0}
#cc-app[data-writing] .cc-moves{display:none}
#cc-app[data-writing] .cc-actions{display:none}
#cc-app[data-writing] .cc-writing-head:not([data-current]),#cc-app[data-writing] .cc-done-wrap section:not(:has(.cc-editing)),#cc-app[data-writing] .cc-done-item:not(.cc-editing),#cc-app[data-writing] :is(.cc-done-meta,.cc-done-top,.cc-group-head){display:none}
#cc-app[data-writing] .cc-editing{padding:0;background:none;border:0}

/* 4-way Action Buttons */
#cc-app .cc-moves{
 display:grid;
 grid-template-columns:repeat(4,minmax(0,1fr));
 gap:6px;
 margin-top:12px;
}
#cc-app .cc-moves button{
 min-width:0;
 gap:3px;
 font-size:12.5px;
 padding:7px 4px;
 min-height:44px;
 white-space:nowrap;
 overflow:hidden;
 text-overflow:ellipsis;
}
#cc-app .cc-moves button:not(.cc-main){background:var(--hover)}
#cc-app .cc-moves button:not(.cc-main):hover:not(:disabled){background:var(--edge)}
#cc-app .cc-main{background:var(--fill);color:var(--on);font-weight:600}
#cc-app .cc-main:hover:not(:disabled){background:color-mix(in srgb,var(--fill),var(--on) 10%)}
#cc-app .cc-alt{background:var(--hover)}
#cc-app .cc-danger{
 background:light-dark(#9a3e2c,#c96957);
 color:#fff;
 font-weight:600;
}
#cc-app .cc-danger:hover:not(:disabled){filter:brightness(1.08)}

/* Sub-views (Confirm, Pause, Summary, Reset) */
#cc-app .cc-titlebar{
 display:flex;
 align-items:center;
 justify-content:space-between;
 gap:8px;
 margin-bottom:10px;
}
#cc-app .cc-titlebar h3{font-size:17px;font-weight:640}
#cc-app .cc-titlebar button{margin-right:-6px}
#cc-app .cc-subhead{
 font-size:14px;
 font-weight:600;
 color:var(--pen);
 margin-bottom:4px;
}
#cc-app .cc-blurb{
 font-size:13px;
 line-height:1.55;
 color:var(--soft);
 margin-bottom:12px;
 white-space:pre-wrap;
}
#cc-app .cc-choices{
 display:grid;
 grid-template-columns:repeat(2,minmax(0,1fr));
 gap:7px;
 margin-bottom:12px;
}
#cc-app .cc-choices button{
 justify-content:space-between;
 padding:9px 11px;
 min-height:42px;
 background:var(--hover);
 border:1px solid transparent;
 font-size:13px;
}
#cc-app .cc-choices button[aria-pressed="true"]{
 border-color:var(--jade);
 background:color-mix(in srgb,var(--jade),transparent 88%);
 color:var(--jade);
}
#cc-app .cc-choices button small{color:var(--soft);font-size:11.5px;font-variant-numeric:tabular-nums}
#cc-app .cc-form{
 display:grid;
 gap:10px;
 margin-bottom:12px;
}
#cc-app .cc-form label{
 font-size:12px;
 color:var(--soft);
 display:grid;
 gap:5px;
}
#cc-app .cc-form input[type="date"]{
 padding:8px 10px;
 border:1px solid var(--edge);
 border-radius:10px;
 width:100%;
 min-width:0;
 background:var(--desk);
 color:var(--pen);
 font-size:14px;
}
#cc-app .cc-actions{
 display:flex;
 align-items:center;
 gap:8px;
 border-top:1px dashed var(--edge);
 margin-top:auto;
 padding-top:12px;
 flex-wrap:wrap;
}
#cc-app .cc-actions button{flex:1 1 auto;min-height:40px;font-size:13.5px}

/* Summary & Pause Preview Panel */
#cc-app .cc-summary-area{
 width:100%;
 min-height:190px;
 max-height:340px;
 resize:vertical;
 padding:11px 12px;
 border-radius:12px;
 border:1px solid var(--edge);
 background:var(--desk);
 color:var(--pen);
 font-family:var(--font-mono,ui-monospace,SFMono-Regular,Menlo,Monaco,Consolas,"PingFang SC",monospace);
 font-size:12.5px;
 line-height:1.58;
 user-select:text;
 -webkit-user-select:text;
}
#cc-app .cc-summary-area.cc-compact-area{
 min-height:92px;
 max-height:180px;
}
#cc-app .cc-summary-area[data-fallback="true"]{
 border-color:var(--gold);
 box-shadow:0 0 0 2px color-mix(in srgb,var(--gold),transparent 72%);
}
#cc-app .cc-fallback-tip{
 font-size:12.5px;
 color:var(--gold);
 background:color-mix(in srgb,var(--gold),transparent 88%);
 padding:8px 10px;
 border-radius:10px;
 margin-bottom:8px;
 line-height:1.45;
}
#cc-app .cc-summary-stats{
 display:grid;
 grid-template-columns:repeat(4,minmax(0,1fr));
 gap:6px;
 margin-bottom:10px;
}
#cc-app .cc-stat-box{
 background:var(--panel);
 border-radius:10px;
 padding:6px 4px;
 text-align:center;
 min-width:0;
}
#cc-app .cc-stat-box b{display:block;font-size:16px;font-variant-numeric:tabular-nums}
#cc-app .cc-stat-box span{
 display:block;
 font-size:11px;
 color:var(--soft);
 overflow-wrap:anywhere;
}
#cc-app .cc-pause-divider{
 margin:14px 0 10px;
 padding-top:12px;
 border-top:1px dashed var(--edge);
}

/* Processed List View */
#cc-app .cc-done-wrap{display:grid;gap:14px}
#cc-app .cc-group-head{
 display:flex;
 align-items:center;
 justify-content:space-between;
 font-size:12.5px;
 font-weight:640;
 color:var(--pen);
 margin-bottom:6px;
 padding-bottom:4px;
 border-bottom:1px solid color-mix(in srgb,var(--edge),transparent 35%);
}
#cc-app .cc-group-count{
 flex:none;
 font-size:11.5px;
 font-weight:520;
 color:var(--soft);
 font-variant-numeric:tabular-nums;
}
#cc-app .cc-done-list{display:grid;gap:8px}
#cc-app .cc-done-item{
 background:var(--desk);
 border:1px solid var(--edge);
 border-radius:13px;
 padding:10px 12px;
 display:grid;
 gap:6px;
}
#cc-app .cc-done-top{
 display:flex;
 align-items:flex-start;
 justify-content:space-between;
 gap:8px;
}
#cc-app .cc-done-title{
 font-size:14px;
 font-weight:600;
 line-height:1.35;
 color:var(--pen);
}
#cc-app .cc-done-meta{
 display:flex;
 flex-wrap:wrap;
 align-items:center;
 gap:5px;
 font-size:11.5px;
 color:var(--soft);
}
#cc-app .cc-tag{
 display:inline-flex;
 align-items:center;
 padding:1px 7px;
 border-radius:999px;
 font-size:11px;
 font-weight:560;
 background:var(--panel);
 color:var(--pen);
}
#cc-app .cc-tag[data-tone="0"]{background:color-mix(in srgb,#246b57,transparent 84%);color:light-dark(#1d5c4a,#9ad4be)}
#cc-app .cc-tag[data-tone="1"]{background:color-mix(in srgb,#32567c,transparent 84%);color:light-dark(#2a4e73,#a3c7ea)}
#cc-app .cc-tag[data-tone="2"]{background:color-mix(in srgb,#8b5234,transparent 84%);color:light-dark(#7c462b,#e3b095)}
#cc-app .cc-tag[data-tone="3"]{background:color-mix(in srgb,#644174,transparent 84%);color:light-dark(#5a3969,#d8b3eb)}
#cc-app .cc-tag[data-tone="4"]{background:color-mix(in srgb,#4e6632,transparent 84%);color:light-dark(#425729,#b9d993)}
#cc-app .cc-tag[data-tone="5"]{background:color-mix(in srgb,#415268,transparent 84%);color:light-dark(#37475b,#adc5e0)}
#cc-app .cc-restore-btn{
 flex:none;
 font-size:12px;
 padding:4px 9px;
 min-height:30px;
 border-radius:8px;
 background:var(--sheet);
 border:1px solid var(--edge);
 color:var(--jade);
}

#cc-app .cc-done-title{flex:1;min-width:0;align-self:center;overflow-wrap:anywhere}
#cc-app .cc-done-top{align-items:center;gap:5px}
#cc-app .cc-done-top button{flex:none;min-height:40px;padding:4px 9px}
#cc-app .cc-done-item .cc-status-select,#cc-app .cc-done-item .cc-review-date{padding:3px 5px;min-height:38px;color:var(--pen);border:1px solid var(--edge);border-radius:8px;background:var(--sheet);max-width:100%;font-size:16px}
#cc-lab,#cc-app .cc-desk{overflow-anchor:none}
#cc-app #cc-list[data-open=true]{padding-inline:5px}
#cc-app .cc-foot button,#cc-app .cc-done-top button{min-height:44px}
#cc-app button.cc-edge{
 position:absolute;z-index:4;right:0;top:42px;display:flex;align-items:center;justify-content:flex-end;
 width:44px;height:78px;gap:0;padding:0;overflow:visible;background:transparent!important;touch-action:pan-y;
 transform:none!important;user-select:none;-webkit-user-select:none;cursor:grab
}
#cc-app .cc-edge-grip{
 position:absolute;right:0;width:21px;height:70px;display:flex;align-items:center;gap:6px;padding-left:4px;
 color:var(--cream);background:linear-gradient(125deg,var(--light),var(--base));overflow:hidden;white-space:nowrap;
 border-radius:13px 0 0 13px;box-shadow:-4px 2px 9px #081e243d,inset 1px 1px 0 #ffffff4a,inset 0 -1px 0 #0002;
 font-size:12px;pointer-events:none;
}
#cc-app .cc-edge-grip i svg{height:14px;width:14px}
#cc-app .cc-edge-grip span{overflow:hidden;text-overflow:ellipsis;padding-right:6px;opacity:0}
#cc-app .cc-edge-grip[data-open=true] span{opacity:1}
#cc-app .cc-sheet:has(.cc-edge) .cc-focus{padding-right:16px}
#cc-app .cc-face:has(.cc-question){padding-right:4px}
#cc-app[data-writing] .cc-edge{display:none}
#cc-app button.cc-question{
 position:relative;z-index:3;flex:none;width:44px;min-width:44px;height:44px;min-height:44px;
 margin:-10px 0 -10px -3px;padding:0;color:inherit;border-radius:50%;touch-action:manipulation
}
#cc-app .cc-done-top button.cc-question{margin:-4px;font-weight:500;color:var(--soft)}
#cc-app button.cc-question i svg{width:21px;height:21px}
#cc-app button.cc-question[aria-expanded=true] i{border-radius:50%;background:var(--cream);color:var(--base,var(--jade))}
#cc-app .cc-context{margin:0 0 11px;overflow-wrap:anywhere;scroll-margin-top:10px}
#cc-app .cc-context-title{display:flex;justify-content:space-between;align-items:center}
#cc-app .cc-context-title button{flex:none;color:var(--jade);font-size:13px}
#cc-app .cc-context-part{padding:9px 0;border-top:1px solid var(--edge)}
#cc-app .cc-context-part small{display:block;font-size:12px;line-height:1.6;color:var(--soft);font-weight:550}
#cc-app .cc-context-part p{margin-top:2px;line-height:1.55;font-size:14px}
#cc-app .cc-context-part:last-of-type p{color:var(--jade);font-weight:550}
#cc-app .cc-context-source{font-size:11px;line-height:1.55;color:var(--soft)}
#cc-app[data-writing] .cc-context{display:none}

#cc-app #cc-list[data-open=true]{max-height:var(--tray-limit,449px);overflow:auto;overscroll-behavior:contain}
#cc-app :is(.cc-face-shelf,.cc-face-badge,.cc-row-shelf,.cc-row-type){max-width:28%;overflow:hidden;text-overflow:ellipsis}
#cc-app .cc-done-item{min-width:0;grid-template-columns:minmax(0,1fr)}
#cc-app .cc-done-item .cc-inline-note{margin:0}
#cc-app .cc-done-top .cc-question{background:var(--panel);color:var(--pen)}
#cc-app .cc-context-source{display:block;white-space:pre-wrap}
#cc-app .cc-context-part p{white-space:pre-wrap}
#cc-app .cc-cover h2{font-size:clamp(19px,5.5cqw,23px)}
#cc-app .cc-cover{padding:14px 16px 16px}
#cc-app .cc-focus{margin-top:9px}
#cc-app .cc-details{padding:14px 15px 13px}
#cc-app .cc-moves button span{white-space:normal;overflow-wrap:anywhere}
#cc-app[data-writing] .cc-note:focus{height:var(--note-height,106px)!important}
#cc-app[data-writing] .cc-writing-head{margin:0 0 6px;padding:0 6px}
#cc-app[data-writing] .cc-done-wrap{gap:0}
#cc-app .cc-sheet:has(.cc-edge) .cc-calm{padding-right:28px}

/* Empty / Calm State */
#cc-app .cc-calm{
 margin:auto;
 padding:18px 8px;
 text-align:center;
 display:grid;
 justify-items:center;
 gap:12px;
}
#cc-app .cc-calm h3{font-size:18px;font-weight:630}
#cc-app .cc-calm p{font-size:13px;color:var(--soft);max-width:26em;line-height:1.55}
#cc-app .cc-calm-btns{display:flex;flex-wrap:wrap;justify-content:center;gap:8px}

/* Bottom Controls & Footer */
#cc-app .cc-foot{
 display:flex;
 align-items:center;
 flex-wrap:wrap;
 gap:2px;
 color:var(--soft);
 font-size:12px;
 padding:2px 0 0;
 font-variant-numeric:tabular-nums;
}
#cc-app #cc-index{min-width:44px;text-align:center}
#cc-app .cc-foot button{min-width:34px;font-size:12.5px;padding:6px 7px}
#cc-app #cc-status{
 overflow-wrap:anywhere;
 color:var(--jade);
 font-size:12.5px;
 min-height:0;
}
#cc-app #cc-status:not(:empty){margin:4px 2px 4px}
#cc-app #cc-disk{
 font-size:11.5px;
 color:var(--soft);
 line-height:1.45;
 overflow-wrap:anywhere;
 margin:2px 2px 0;
}
#cc-app #cc-disk[data-error="true"]{
 color:light-dark(#9a3e2c,#e59889);
}

/* Tilt control & toast */
#cc-app button#cc-tilt{
 padding-inline:6px;gap:4px;min-height:34px;color:var(--soft);
 border-radius:10px;font-weight:530;min-width:50px;font-size:12px;
}
#cc-app #cc-tilt svg{flex:none;width:16px;height:16px}
#cc-app #cc-tilt[aria-pressed="true"]{
 color:var(--jade);box-shadow:none;background:color-mix(in srgb,var(--jade) 10%,transparent);
}
#cc-app #cc-tilt[data-sensor="wait"],#cc-app #cc-tilt[data-sensor="ask"]{color:var(--jade)}
#cc-app .cc-tabs:has(#cc-tilt:not([hidden])){gap:clamp(5px,2.1cqw,11px)}
#cc-app #cc-tilt-tip{
 position:absolute;z-index:12;right:0;top:calc(100% + 2px);
 max-width:100%;padding:8px 13px;background:var(--pen);color:var(--sheet);
 box-shadow:0 4px 18px #0915252e;border-radius:12px;font-size:12px;line-height:1.45;
 overflow-wrap:anywhere;pointer-events:none;
}
#cc-app #cc-tilt-tip:empty{display:none}

/* No-JS Static Fallback */
#cc-app .cc-ids{display:flex;gap:6px;flex-wrap:wrap;color:var(--soft);font-size:12px}
#cc-app .cc-static-item{overflow-wrap:anywhere;min-width:0}
#cc-app .cc-static-fallback{display:grid;gap:12px}
#cc-app .cc-noscript-tip{
 padding:10px 12px;
 border-radius:12px;
 background:var(--panel);
 border:1px solid var(--edge);
 font-size:12.5px;
 line-height:1.5;
}
#cc-app .cc-noscript-tip strong{display:block;margin-bottom:4px;color:var(--pen)}
#cc-app .cc-noscript-tip p{color:var(--soft)}
#cc-app .cc-static-group{
 border:1px solid var(--edge);
 border-radius:13px;
 padding:10px 12px;
 background:var(--desk);
}
#cc-app .cc-static-group summary{
 display:flex;
 align-items:center;
 justify-content:space-between;
 cursor:pointer;
 font-weight:600;
 font-size:13.5px;
}
#cc-app .cc-static-gsub{font-size:11.5px;color:var(--soft);font-weight:450}
#cc-app .cc-static-list{display:grid;gap:10px;margin-top:10px}
#cc-app .cc-static-item{
 padding:10px;
 border-radius:10px;
 background:var(--sheet);
 border:1px solid var(--edge);
 display:grid;
 gap:5px;
 font-size:13px;
 line-height:1.5;
}
#cc-app .cc-static-head{display:flex;align-items:center;justify-content:space-between;gap:8px}
#cc-app .cc-static-head h4{font-size:14px;font-weight:620}
#cc-app .cc-static-badge{
 font-size:11px;
 padding:2px 7px;
 border-radius:999px;
 background:var(--panel);
 color:var(--soft);
 max-width:42%;
 overflow-wrap:anywhere;
}
#cc-app .cc-error-fallback{display:grid;gap:10px;padding:6px 2px}
#cc-app .cc-error-fallback pre{
 margin:0;
 padding:10px;
 border-radius:10px;
 background:var(--panel);
 overflow-x:auto;
 font-size:12px;
}

@container wallet (width < 395px){
 #cc-app .cc-head{gap:5px;flex-wrap:wrap}
 #cc-app .cc-head .cc-space,#cc-app #cc-copy-btn i{display:none}
 #cc-app .cc-head h1{font-size:15px;flex:1 1 94px}
 #cc-app #cc-copy-btn{margin-left:auto;padding-inline:9px}
 #cc-app .wf-mark{width:70px;height:60px}
 #cc-app #cc-spread{padding-inline:4px}
 #cc-app .cc-focus{margin-top:10px}
 #cc-app .cc-tabs{gap:6px;flex-wrap:wrap}
 #cc-app .cc-moves button{font-size:12px;padding:7px 2px}
 #cc-app{--gap:42px}
}
@container wallet (width < 330px){
 #cc-app .cc-logo{display:none}
 #cc-app .wf-mark{width:56px;height:52px}
 #cc-app button#cc-tilt{padding-inline:2px;gap:3px;min-width:42px}
 #cc-app .cc-tabs:has(#cc-tilt:not([hidden])){gap:4px}
 #cc-app .cc-tabs button{padding-inline:1px}
 #cc-app #cc-spread{padding-inline:2px}
}
@container wallet (width < 292px){
 #cc-app #cc-tilt span{display:none}
}
@media (prefers-reduced-motion:reduce){
 #cc-app .cc-sheet[data-wf-surface]{rotate:none}
}
"""

APP_JS = r"""
(() => {
const DECK = __DECK_JSON__;
const STORAGE_KEY = DECK.storageKey;
const CARDS = Object.freeze(DECK.cards);
const SHELVES = Object.freeze(DECK.shelves);
const ACTIONS = Object.freeze(DECK.actions);
const DIRECTIONS = Object.freeze(["right", "left", "up", "down"]);
const RECEIPT = __RECEIPT_JSON__;
const VALID_ACTIONS = new Set(DIRECTIONS);
const CARD_MAP = new Map(CARDS.map(c => [c.id, c]));
const SHELF_MAP = new Map(SHELVES.map(s => [s.id, s]));
const FINISH_OPTIONS = Object.freeze(DECK.finish);

const q = sel => document.querySelector(sel);
const app = q("#cc-app");
const listEl = q("#cc-list");
const sheet = q("#cc-sheet");
const diskEl = q("#cc-disk");

// Bind only UI copy. Never replace editable controls or write the language to progress.
let locale = DECK.locale;
const bindings = new WeakMap();
const t = (zh, en) => () => locale === "en" ? en : zh;
const read = value => typeof value === "function" ? value() : value;
const labels = () => DECK.translations[locale];
const field = key => () => labels().fields[key];
const direction = dir => RECEIPT[locale].directions[dir];
const countLabel = (count, unit, noun) =>
  t(`${count} ${unit}`, `${count} ${noun}${count === 1 ? "" : "s"}`);

function bindCopy(el, value, prop = "textContent"){
  let entries = bindings.get(el);
  if(typeof value === "function"){
    if(!entries) bindings.set(el, entries = new Map());
    entries.set(prop, value);
  }else{
    entries?.delete(prop);
  }
  if(prop === "aria-label") el.setAttribute(prop, read(value));
  else el[prop] = read(value);
}
function ariaLabel(el, value){ bindCopy(el, value, "aria-label"); }

const toggleLocale = q("#cc-locale");
function switchLocale(){
  locale = locale === "en" ? "zh" : "en";
  document.documentElement.lang = locale === "en" ? "en" : "zh-CN";
  app.querySelectorAll("*").forEach(el => {
    bindings.get(el)?.forEach((value, prop) => bindCopy(el, value, prop));
  });
}
toggleLocale.addEventListener("click", switchLocale);
ariaLabel(toggleLocale, t("切换到英文 / Switch to English", "Switch to Chinese / 切换到中文"));
ariaLabel(q(".cc-shelves"), t("货架筛选", "Filter by shelf"));
ariaLabel(q(".cc-tabs"), t("视图切换", "Switch view"));
bindCopy(q("#cc-tab-pending b"), t("待筛选", "Pending"));
bindCopy(q("#cc-tab-done b"), t("已处理", "Done"));
ariaLabel(q("#cc-prev"), t("上一张", "Previous card"));
ariaLabel(q("#cc-next"), t("下一张", "Next card"));
bindCopy(q("#cc-pause"), t("进度备份", "Backup"));
ariaLabel(q("#cc-pause"), t("进度备份，导出或粘贴恢复", "Back up or restore progress"));
bindCopy(q("#cc-undo"), t("撤销", "Undo"));
ariaLabel(q("#cc-undo"), t("撤销上一步", "Undo last change"));
bindCopy(q("#cc-reset"), t("重置", "Reset"));
ariaLabel(q("#cc-reset"), t("重置本批次进度", "Reset this batch"));

const ICON_PATHS = {
  copy: "M9 9h10v11H9zM5 15H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v1",
  right: "M9 6l6 6-6 6",
  left: "M15 6l-6 6 6 6",
  check: "M5 13l4 4L19 7",
  clock: "M12 6v6l4 2M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20Z",
  chat: "M4 6a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H9l-5 3V6Z",
  archive: "M3 6h18v4H3V6Zm2 4h14v9a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1v-9Zm5 4h4",
  undo: "M9 14L4 9l5-5M4 9h10.5a5.5 5.5 0 0 1 0 11H11",
  reset: "M4 12a8 8 0 1 0 2.3-5.6L4 8.7M4 4v4.7h4.7",
  x: "M6 6l12 12M18 6L6 18",
  grid: "M4 4h7v7H4V4Zm9 0h7v7h-7V4ZM4 13h7v7H4v-7Zm9 0h7v7h-7v-7Z",
  layers: "M12 3l9 5-9 5-9-5 9-5Zm-9 9l9 5 9-5M3 16l9 5 9-5",
  tag: "M12 3H5v7l9 9 7-7-9-9ZM8.5 8.5h.01",
  help: "M9.5 9a2.5 2.5 0 1 1 4.1 1.9c-.8.6-1.6 1.2-1.6 2.3M12 17.5h.01",
  tilt: "M9 3.5l7.5 2a2 2 0 0 1 1.4 2.45l-3.15 11.7a2 2 0 0 1-2.45 1.4l-7.5-2a2 2 0 0 1-1.4-2.45L6.55 4.9A2 2 0 0 1 9 3.5ZM8 16.7l2.5.66M17.3 1.6a8 8 0 0 1 4.4 4.7M22 3.2l-.2 3.5-3.4-.7"__EXTRA_ICONS__
};

function glyph(name){
  const wrap = document.createElement("i");
  wrap.dataset.ic = name;
  const icon = q("#cc-glyph").content.cloneNode(true);
  icon.querySelector("path").setAttribute("d", ICON_PATHS[name] || ICON_PATHS.tag);
  wrap.append(icon);
  return wrap;
}

function node(tag, cls = "", txt = ""){
  const el = document.createElement(tag);
  if(cls) el.className = cls;
  if(txt !== "") bindCopy(el, txt);
  return el;
}

function btn(label, fn, cls = "", pic = "", aria = ""){
  const b = node("button", cls);
  b.type = "button";
  if(pic) b.append(glyph(pic));
  if(label) b.append(node("span", "", label));
  if(aria) ariaLabel(b, aria);
  if(fn) b.addEventListener("click", fn);
  return b;
}

function dayOffset(days){
  const d = new Date();
  d.setDate(d.getDate() + days);
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const dd = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${dd}`;
}

function isRealDay(d){
  if(typeof d !== "string" || d.startsWith("0000") || !/^\d{4}-\d{2}-\d{2}$/.test(d)) return false;
  const parsed = new Date(d + "T00:00:00Z");
  return Number.isFinite(parsed.getTime()) && parsed.toISOString().slice(0, 10) === d;
}

function initialState(){
  return {
    v: "deck-state-1",
    version: DECK.version,
    shelf: "all",
    tab: "pending",
    selected: CARDS[0].id,
    decisions: {},
    notes: {}
  };
}

const dup = o => JSON.parse(JSON.stringify(o));

function isValidState(s){
  if(!s || s.v !== "deck-state-1") return false;
  if(s.shelf !== "all" && !SHELF_MAP.has(s.shelf)) return false;
  if(s.tab !== "pending" && s.tab !== "done") return false;
  if(!CARD_MAP.has(s.selected)) return false;
  if(s.version !== undefined && s.version !== DECK.version) return false;
  if(!s.decisions || typeof s.decisions !== "object" || Array.isArray(s.decisions)) return false;
  if(!s.notes || typeof s.notes !== "object" || Array.isArray(s.notes)) return false;
  for(const [id, rec] of Object.entries(s.decisions)){
    if(!CARD_MAP.has(id) || !rec || typeof rec !== "object") return false;
    if(!VALID_ACTIONS.has(rec.action)) return false;
    if(rec.reviewDate !== undefined && rec.reviewDate !== "" && !isRealDay(rec.reviewDate)) return false;
    if(!Number.isSafeInteger(rec.decidedAt) || rec.decidedAt < 0 ||
       rec.decidedAt > Number.MAX_SAFE_INTEGER - CARDS.length) return false;
  }
  for(const [id, txt] of Object.entries(s.notes)){
    if(!CARD_MAP.has(id) || typeof txt !== "string" || txt.length > 500) return false;
  }
  return true;
}

let savedRaw = null;
let lockedStore = false;

function getStorage(){
  try{
    return window.localStorage || null;
  }catch{
    return null;
  }
}

const MEMORY_CALM_TIP = t("当前容器已禁用本地存储，已自动切换至内存模式（关闭前请复制进度或回执）", "Storage is unavailable. Copy your progress or receipt before closing.");

function calmDisk(msg){
  delete diskEl.dataset.error;
  bindCopy(diskEl, msg);
}

function warnDisk(msg){
  diskEl.dataset.error = "true";
  bindCopy(diskEl, msg);
}

function loadState(){
  const st = getStorage();
  if(!st){
    lockedStore = true;
    calmDisk(MEMORY_CALM_TIP);
    return initialState();
  }
  try{
    savedRaw = st.getItem(STORAGE_KEY);
  }catch{
    lockedStore = true;
    calmDisk(MEMORY_CALM_TIP);
    return initialState();
  }
  if(savedRaw === null){
    calmDisk(t(`独立存储键：${STORAGE_KEY}`, `Storage key: ${STORAGE_KEY}`));
    return initialState();
  }
  try{
    const parsed = JSON.parse(savedRaw);
    if(!isValidState(parsed)) throw new Error("invalid");
    parsed.version = DECK.version;
    calmDisk(t(`已恢复本机进度（${STORAGE_KEY}）`, `Restored from this device (${STORAGE_KEY})`));
    return parsed;
  }catch{
    lockedStore = true;
    warnDisk(t("本地进度格式或版本不匹配，已保留原数据。本页进度请手动备份", "Saved progress has a different format or version. It was kept intact. Back up this session manually."));
    return initialState();
  }
}

let S = loadState();
let undoStack = [];
let mode = "card"; // card | action-right | action-left | action-up | action-down | summary | pause | reset
let busy = false;
let drag = null;
let spread = false;
let drafting = false;
let lastRenderedCardId = null;

function prefersReducedMotion(){
  try{
    return Boolean(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  }catch{
    return false;
  }
}

function setStatus(msg = ""){
  bindCopy(q("#cc-status"), msg);
}

function persist(){
  if(lockedStore) return;
  const st = getStorage();
  if(!st){
    lockedStore = true;
    calmDisk(MEMORY_CALM_TIP);
    return;
  }
  try{
    const currentRaw = st.getItem(STORAGE_KEY);
    if(currentRaw !== savedRaw){
      lockedStore = true;
      warnDisk(t("其他标签页已更新该批次进度，本页暂停覆盖；请先复制进度或回执", "Another tab updated this batch. Saving is paused. Copy your progress or receipt."));
      return;
    }
    const next = JSON.stringify(S);
    st.setItem(STORAGE_KEY, next);
    if(st.getItem(STORAGE_KEY) !== next) throw new Error("verify-failed");
    savedRaw = next;
    calmDisk(t(`已自动保存至本机（${STORAGE_KEY}）`, `Saved on this device (${STORAGE_KEY})`));
  }catch(err){
    if(err && (err.name === "SecurityError" || err.name === "NotAllowedError" || !getStorage())){
      lockedStore = true;
      calmDisk(MEMORY_CALM_TIP);
    }else{
      warnDisk(t("本地存储写入受限，已保留当前界面状态；请及时复制进度或回执", "Could not save changes. Copy your progress or receipt before closing."));
    }
  }
}

function matchesShelf(card, shelf = S.shelf){
  return shelf === "all" || card.shelf === shelf;
}
function isProcessed(id){
  return Object.prototype.hasOwnProperty.call(S.decisions, id);
}
function pendingCards(shelf = S.shelf){
  return CARDS.filter(c => matchesShelf(c, shelf) && !isProcessed(c.id));
}
function processedCards(shelf = S.shelf){
  return CARDS.filter(c => matchesShelf(c, shelf) && isProcessed(c.id));
}
function totalProcessedCount(){
  return Object.keys(S.decisions).length;
}
function currentCard(){
  const list = pendingCards();
  if(!list.length) return null;
  return list.find(c => c.id === S.selected) || list[0];
}

// Integrate reusable stacked optical finish component (整叠光影)
__FINISH_JS__

const finishView = (() => {
  const tilt = node("button", "cursor-interaction");
  tilt.id = "cc-tilt";
  tilt.type = "button";
  tilt.hidden = true;
  const icon = glyph("tilt");
  const label = node("span", "", t("倾斜", "Tilt"));
  const tip = node("div");
  tip.id = "cc-tilt-tip";
  tip.setAttribute("role", "status");
  tip.setAttribute("aria-live", "polite");
  tilt.append(icon, label);
  q("#cc-spread").before(tilt);
  q(".cc-tabs").append(tip);
  let timer = 0;
  function announce(msg){
    clearTimeout(timer);
    bindCopy(tip, msg);
    if(msg) timer = setTimeout(() => { bindCopy(tip, ""); }, 3000);
  }
  const fx = createWalletFinish({
    card: sheet,
    button: tilt,
    label,
    announce, t, bindCopy, ariaLabel,
    ignore: target => !!target.closest("button:not(.cc-peek),input,select,textarea,a"),
    quiet: prefersReducedMotion,
    blocked: () => !!writing || drafting || mode !== "card" || busy,
    options: FINISH_OPTIONS
  });
  sheet.addEventListener("lostpointercapture", e => {
    if(drag && e.pointerId === drag.id) cancelDragOnBlur();
  });
  sheet.addEventListener("focusin", e => {
    if(e.target.matches("input,textarea,select")) fx.reset();
  });
  document.addEventListener("visibilitychange", () => {
    if(document.hidden && drag) cancelDragOnBlur();
  });
  return { ...fx, announce };
})();

__OFFLINE_AUDIO_BLOCK__

listEl.addEventListener("click",e=>{if(spread&&e.target===listEl)toggleOverview()});
let landing=null;
function arrange(before,wasOpen,locked,keyboard){
  const changed=spread!==wasOpen;
  let active;
  if(spread){
    // A fixed upper bound avoids a host iframe resizing to the height of the full deck.
    const vv=window.visualViewport;
    const room=window.self===window.top ? Math.min(570,Math.max(212,(vv?.height||innerHeight)-235)) : 449;
    listEl.style.setProperty("--tray-limit",room+"px");
    active=listEl.querySelector('[aria-current="true"]');
    if(active)listEl.scrollTop=Math.max(0,active.offsetTop-(listEl.clientHeight-active.offsetHeight)/2);
  }else{
    listEl.scrollTop=0;
    active=q(".cc-peek");
  }
  if(keyboard && active && (changed || document.activeElement === document.body)) active.focus({preventScroll:true});
  if(changed){
    const anchor=spread?q(".cc-tabs"):q(".cc-cover");
    if(anchor&&anchor.getBoundingClientRect().top<0)anchor.scrollIntoView({block:"start",behavior:"instant"});
  }
  if(prefersReducedMotion()||!sheet.animate)return;
  if(landing){landing.cancel();landing=null}
  const rootRect=listEl.getBoundingClientRect();
  const items=Array.from(app.querySelectorAll("[data-id]")).map(el=>[el,el.getBoundingClientRect()]);
  const ease="cubic-bezier(.21,.8,.19,1)";
  for(const [el,r] of items){
    if(!r.width||spread&&(r.bottom<rootRect.top||r.top>rootRect.bottom))continue;
    if(el===sheet&&arrivingFromEdge){
      landing=sheet.animate([{transform:"translateX(45px) scale(.976)",opacity:.78},{offset:.68,transform:"translateX(-3px)"},{transform:"none",opacity:1}],{duration:310,easing:ease});
      continue;
    }
    // A single damped landing. The edge returns to its measured position.
    if(el===sheet&&!locked&&!spread&&before.previousCard&&before.previousCard!==el.dataset.id){
      landing=sheet.animate([
        {offset:0,transform:"translateY(-24px) scale(.979,.995)",opacity:.87,easing:"cubic-bezier(.24,.58,.42,1)"},
        {offset:.46,transform:"translateY(4px) scale(1.008,.99)",opacity:1,easing:"cubic-bezier(.27,0,.35,1)"},
        {offset:.75,transform:"translateY(-1.35px) scale(.998,1.003)",easing:"ease-out"},
        {offset:1,transform:"none"}
      ],{duration:370});
      continue;
    }
    const prev=before.rects.get(el.dataset.id);
    const isMain=el===sheet||el===active;
    if(prev&&prev.width&&Math.abs(prev.top-r.top)<720){
      const dx=prev.left-r.left, dy=prev.top-r.top;
      if(Math.abs(dx)+Math.abs(dy)<1&&!changed)continue;
      const from="translate("+dx+"px,"+dy+"px) scaleX("+prev.width/r.width+")";
      el.animate([{transformOrigin:"0 0",transform:from,opacity:isMain ? .96 : .8},{transformOrigin:"0 0",transform:"none",opacity:1}],{duration:changed?345:260,easing:ease});
    }else if(changed||(isMain&&before.rects.size)){
      el.animate([{opacity:0,transform:"translateY(14px) scale(.96)"},{opacity:1,transform:"none"}],{duration:265,delay:spread?Math.min(85,items.findIndex(a=>a[0]===el)*12):0,fill:"backwards",easing:ease});
    }
  }
  if(locked)sheet.animate([{opacity:.7,transform:"translateY(8px)"},{opacity:1,transform:"none"}],{duration:160,easing:"ease-out"});
}

// Maintain a single, stable textarea for IME composition in Safari and nested webviews.
let writing=null, settleTimer=0;
function endWriting(){
  if(!writing)return;
  clearTimeout(settleTimer);
  app.querySelector(".cc-editing")?.classList.remove("cc-editing");
  app.querySelector(".cc-writing-head[data-current]")?.removeAttribute("data-current");
  writing=null;
  delete app.dataset.writing;
  app.style.removeProperty("--writing-room");
  app.style.removeProperty("--note-height");
}
function revealNote(){
  if(!writing||!writing.isConnected)return;
  const vv=window.visualViewport;
  const height=vv?.height||innerHeight||480;
  const margin=vv?.offsetTop||0;
  app.style.setProperty("--note-height",Math.round(Math.max(54,Math.min(132,height-116)))+"px");
  const r=writing.getBoundingClientRect();
  if(r.top<margin+36||r.bottom>margin+height-24||window.self!==window.top){
    writing.scrollIntoView({block:"start",inline:"nearest",behavior:"instant"});
  }
}
function installEditor(ta,card,label){
  const head=node("div","cc-writing-head");
  const finish=btn(t("完成输入", "Done"),()=>{ta.blur();endWriting();if(ta.isConnected)ta.scrollIntoView({block:"center",behavior:"instant"})});
  finish.addEventListener("pointerdown",e=>e.preventDefault());
  head.append(node("strong","",() => card.title+" · "+read(label)),finish);

  ta.addEventListener("focus",()=>{
    if(!window.matchMedia?.("(pointer:coarse)")?.matches&&window.innerWidth>540&&window.self===window.top)return;
    landing?.cancel();
    writing=ta;
    ta.closest(".cc-done-item")?.classList.add("cc-editing");
    head.dataset.current="true";
    app.style.setProperty("--writing-room",Math.max(300,Math.min(800,app.offsetHeight-10))+"px");
    app.dataset.writing="true";
    requestAnimationFrame(revealNote);
    clearTimeout(settleTimer);
    settleTimer=setTimeout(revealNote,345);
  });
  ta.addEventListener("blur",()=>{
    if(writing===ta)endWriting();
  });
  return head;
}
window.visualViewport?.addEventListener("resize",revealNote);
window.addEventListener("resize",revealNote);

// Hold the undragged card edge, not the outgoing transform or the default page top.
let readingPoint=null;
function rememberPosition(){
  if(!sheet.dataset.drag||spread||mode!=="card"||busy)return;
  const top=listEl.getBoundingClientRect().bottom;
  readingPoint={top,height:app.offsetHeight,width:app.clientWidth};
  app.style.minHeight=readingPoint.height+"px";
}
function restorePosition(){
  if(!readingPoint)return;
  const p=readingPoint;readingPoint=null;
  if(!sheet.dataset.drag||p.width!==app.clientWidth){app.style.minHeight="";return}
  // Shorter cards must not shrink the scroll range or move the host's scroll anchor.
  const move=listEl.getBoundingClientRect().bottom-p.top;
  if(Math.abs(move)>.5 && window.scrollY>0)window.scrollBy({top:move,behavior:"instant"});
  const gap=p.top-listEl.getBoundingClientRect().bottom;
  if(gap>.5)listEl.style.paddingTop=Math.min(gap,3*parseFloat(getComputedStyle(app).getPropertyValue("--gap")))+"px";
}

function latestDecision(){
  return processedCards().sort((a,b) => S.decisions[b.id].decidedAt - S.decisions[a.id].decidedAt)[0];
}

// A separate pull tab, outside the swipe surface. Restore one item, never a whole snapshot.
let arrivingFromEdge=false;
function attachEdge(){
  if(mode!=="card"||S.tab!=="pending"||spread)return;
  const previous=latestDecision();
  if(!previous)return;
  const tab=btn("",null,"cc-edge cc-wallet","",t("取回上一张 · "+previous.title, "Bring back · "+previous.title));
  tab.dataset.kind=String(SHELF_MAP.get(previous.shelf).tone);
  bindCopy(tab, t("取回「"+previous.title+"」", "Bring back "+previous.title), "title");
  const grip=node("span","cc-edge-grip");
  grip.append(glyph("undo"),node("span","",previous.title));
  tab.append(grip);
  let touch=null,blockClick=false;
  function takeBack(){
    if(!tab.isConnected||writing||busy||drag||drafting||latestDecision()?.id!==previous.id||spread||S.tab!=="pending"||mode!=="card")return;
    rememberPosition();
    arrivingFromEdge=true;
    restoreCard(previous);
    arrivingFromEdge=false;
  }
  tab.onclick=e=>{if(!blockClick||e.detail===0)takeBack()};
  tab.onpointerdown=e=>{
    if(!e.isPrimary||e.button!==0||drag||busy||drafting)return;
    e.stopPropagation();
    blockClick=false;
    touch={id:e.pointerId,x:e.clientX,y:e.clientY};
    try{tab.setPointerCapture(e.pointerId)}catch{}
  };
  tab.onpointermove=e=>{
    if(!touch||touch.id!==e.pointerId)return;
    const dx=touch.x-e.clientX,dy=Math.abs(e.clientY-touch.y);
    if(Math.abs(dx)>8||dy>8)blockClick=true;
    const pull=dx>dy?Math.max(0,Math.min(dx*.82,146)):0;
    grip.style.width=(21+pull)+"px";
    grip.dataset.open=String(pull>45);
  };
  function release(e){
    if(!touch||touch.id!==e.pointerId)return;
    const dx=touch.x-e.clientX,dy=Math.abs(e.clientY-touch.y);
    touch=null;grip.style.width="";delete grip.dataset.open;
    if(e.type!=="pointerup"){blockClick=true;return;}
    if(dx>=44&&dx>dy*1.5){blockClick=true;takeBack()}
  }
  tab.onpointerup=tab.onpointercancel=tab.onlostpointercapture=release;
  sheet.append(tab);
}

function commit(mutator, message, animAxis = ""){
  if(busy) return;__AUDIO_STOP__
  const returnFocus = sheet.contains(document.activeElement) && document.activeElement.matches(":focus-visible");
  // Save before the exit animation so a hidden webview cannot lose the swipe.
  const animateExit = animAxis && mode === "card" && sheet.animate && !prefersReducedMotion();
  undoStack.push(dup(S));
  if(undoStack.length > 40) undoStack.shift();
  mutator();
  mode = "card";
  spread = false;
  persist();
  const finish = () => {
    busy = false;
    sheet.inert = false;
    render();
    if(returnFocus && document.activeElement === document.body){
      (sheet.querySelector(".cc-peek,button") || q("#cc-copy-btn")).focus();
    }
    if(message) setStatus(message);
  };
  if(!animateExit){ finish(); return; }
  busy = true;
  sheet.inert = true;
  const target = {
    right: "translateX(44%) rotate(8deg)",
    left: "translateX(-44%) rotate(-8deg)",
    up: "translateY(-36%) scale(.96)",
    down: "translateY(36%) scale(.96)"
  }[animAxis];
  try{
    const anim = sheet.animate([
      { transform: sheet.style.transform || "none", opacity: 1 },
      { transform: target, opacity: 0, boxShadow: "0 17px 38px #030c2242" }
    ], { duration: 175, easing: "ease-in" });
    anim.onfinish = anim.oncancel = finish;
  }catch{
    finish();
  }
}

function selectCard(id){
  if(busy || mode !== "card" || drafting || !CARD_MAP.has(id)) return;
  S.selected = id;
  spread = false;
  setStatus("");
  render();
  persist();
}

function turnCard(delta){
  const list = pendingCards();
  if(busy || mode !== "card" || spread || S.tab !== "pending" || list.length < 2) return;
  const cur = currentCard();
  const idx = cur ? list.indexOf(cur) : 0;
  rememberPosition();
  const next = list[(idx + delta + list.length) % list.length];
  S.selected = next.id;
  setStatus("");
  render();
  persist();
}

let panelOpener = null;
function openMode(nextMode){
  if(busy) return;__AUDIO_STOP__
  if(mode === "card") panelOpener = document.activeElement;
  mode = nextMode;
  spread = false;
  render();
  sheet.querySelector(".cc-titlebar")?.focus();
}

function backToCard(){
  if(busy) return;
  mode = "card";
  render();
  const target = panelOpener?.isConnected && panelOpener !== document.body
    ? panelOpener : sheet.querySelector(".cc-peek") || q("#cc-copy-btn");
  panelOpener = null;
  target.focus();
}

function markDecision(card, actionKey, extra = {}, animAxis = ""){
  const act = ACTIONS[actionKey];
  const pendingBefore = pendingCards();
  const idx = pendingBefore.findIndex(c => c.id === card.id);
  const nextPending = pendingBefore.filter(c => c.id !== card.id);
  const nextSelected = nextPending[idx] || nextPending[idx - 1] || nextPending[0] || null;
  commit(() => {
    S.decisions[card.id] = {
      action: actionKey,
      reviewDate: extra.reviewDate || "",
      decidedAt: Math.max(Date.now(), ...Object.values(S.decisions).map(r => r.decidedAt + 1))
    };
    if(nextSelected) S.selected = nextSelected.id;
  }, t(`已归入「${act.groupTitle}」：${card.title}`, `Moved to ${act.groupTitle}: ${card.title}`), animAxis);
}

function restoreCard(card){
  commit(() => {
    delete S.decisions[card.id];
    S.selected = card.id;
    S.tab = "pending";
  }, t(`已恢复待筛选：${card.title}`, `Back in pending: ${card.title}`));
}

function resetAllCards(){
  commit(() => {
    S = initialState();
  }, t("已重置本批次筛选进度", "Batch progress reset"));
}

function triggerAxis(card, axis){
  if(!card || busy || writing || mode !== "card" || spread || drafting || S.tab !== "pending") return;
  const act = ACTIONS[axis];
  if(!act) return;
  if(act.confirm || act.askDate){
    openMode("action-" + axis);
  }else{
    rememberPosition();
    markDecision(card, axis, {}, axis);
  }
}

// IDs such as "constructor" are valid card names, never inherited notes.
function noteFor(id){
  return Object.prototype.hasOwnProperty.call(S.notes, id) ? S.notes[id] : "";
}

function buildReceiptText(){
  const r = RECEIPT[locale];
  const doneCount = totalProcessedCount();
  const today = dayOffset(0);
  const lines = [
    `【${r.header}｜${r.app}${DECK.app}｜${r.batch}${DECK.batch}｜${r.version}${DECK.version}】`,
    `${r.summary}${DECK.title}｜${r.recipient}${DECK.appLabel}｜${r.date}${today}｜${r.done}${doneCount} / ${CARDS.length}`,
    ""
  ];
  for(const dir of DIRECTIONS){
    const act = ACTIONS[dir];
    lines.push(`【${direction(dir)}｜${act.groupTitle}】`);
    const items = CARDS.filter(c => S.decisions[c.id]?.action === dir);
    if(!items.length){
      lines.push(r.empty);
    }else{
      items.forEach((c, idx) => {
        const rec = S.decisions[c.id];
        const shelfLabel = SHELF_MAP.get(c.shelf)?.label || c.shelf;
        let head = `${idx + 1}. [${c.id}] ${c.title}｜${r.shelf}${shelfLabel}`;
        if(rec.reviewDate){
          head += `｜${r.review}${rec.reviewDate}`;
        }
        if(c.sourceIds && c.sourceIds.length){
          head += `｜${r.sources}${c.sourceIds.join("、")}`;
        }
        lines.push(head);
        const note = noteFor(c.id).trim();
        if(note){
          lines.push(`   ${labels().notes[dir]}：${note.replace(/\s*[\r\n\u0085\u2028\u2029]\s*/g, " / ")}`);
        }
      });
    }
    lines.push("");
  }
  lines.push(r.footer + labels().footer);
  return lines.join("\n");
}

function packProgress(){
  return JSON.stringify({
    format: "deck-progress/1",
    storageKey: STORAGE_KEY,
    app: DECK.app,
    batch: DECK.batch,
    version: DECK.version,
    cardIds: CARDS.map(c => c.id),
    state: S
  });
}

class ProgressError extends Error {
  constructor(copy){ super(read(copy)); this.copy = copy; }
}
function unpackProgress(text){
  if(!text || text.length > 200000) throw new ProgressError(t("进度文本为空或过长", "Progress is empty or too long."));
  let parsed;
  try{
    parsed = JSON.parse(text.trim());
  }catch{
    throw new ProgressError(t("进度文本不是合法 JSON", "Progress is not valid JSON."));
  }
  if(!parsed || parsed.format !== "deck-progress/1"){
    throw new ProgressError(t("不支持的进度格式", "Unsupported progress format."));
  }
  if(
    parsed.storageKey !== STORAGE_KEY ||
    parsed.app !== DECK.app ||
    parsed.batch !== DECK.batch ||
    parsed.version !== DECK.version
  ){
    throw new ProgressError(t(`批次或应用标识不匹配（期望 ${DECK.app}/${DECK.batch}/${DECK.version}）`, `Expected ${DECK.app}/${DECK.batch}/${DECK.version}.`));
  }
  if(JSON.stringify(parsed.cardIds) !== JSON.stringify(CARDS.map(c => c.id))){
    throw new ProgressError(t("卡片清单与当前卡包不一致，已拒绝恢复", "The card list does not match this deck."));
  }
  if(!isValidState(parsed.state)){
    throw new ProgressError(t("进度状态字段校验失败", "Invalid progress data."));
  }
  return { ...parsed.state, version: DECK.version };
}

function createNoteInput(card, placeholderText, ariaText){
  const ta = node("textarea", "cc-note");
  const head = installEditor(ta, card, ariaText);
  ta.rows = 1;
  function resizeNote(){
    if(!ta.isConnected || writing === ta) return;
    ta.style.height = "auto";
    ta.style.height = Math.min(134, Math.max(48, ta.scrollHeight + 2)) + "px";
  }
  ta.addEventListener("input", resizeNote);
  ta.addEventListener("blur", resizeNote);
  requestAnimationFrame(resizeNote);
  ta.maxLength = 400;
  ta.value = noteFor(card.id);
  bindCopy(ta, placeholderText, "placeholder");
  ariaLabel(ta, () => card.title + " · " + read(ariaText));
  ta.addEventListener("compositionstart", () => { drafting = true; });
  ta.addEventListener("compositionend", () => {
    drafting = false;
    saveDraft();
  });
  let recorded = false;
  ta.addEventListener("focus", () => { recorded = false; });
  function saveDraft(){
    const value = ta.value.trim() ? ta.value : "";
    if(noteFor(card.id) === value) return;
    if(!recorded){
      undoStack.push(dup(S));
      if(undoStack.length > 40) undoStack.shift();
      recorded = true;
      q("#cc-undo").disabled = false;
    }
    if(ta.value.trim()) S.notes[card.id] = ta.value;
    else delete S.notes[card.id];
    q("#cc-reset").disabled = mode !== "card" || (!totalProcessedCount() && !Object.keys(S.notes).length);
    if(!drafting) persist();
  }
  ta.addEventListener("input", () => {
    if(drafting) return;
    saveDraft();
  });
  ta.addEventListener("blur", () => {
    drafting = false;
    saveDraft();
  });
  ta.addEventListener("keydown", e => {
    if(drafting || e.isComposing || e.keyCode === 229) return;
    if(e.key === "Escape"){
      e.stopPropagation();
      ta.blur();
    }
  });
  return { ta, head };
}

function titleBar(text){
  const bar = node("div", "cc-titlebar");
  bar.tabIndex = -1;
  bar.setAttribute("role", "group");
  ariaLabel(bar, text);
  bar.append(node("h3", "", text), btn("", backToCard, "", "x", t("关闭并返回", "Close and return")));
  sheet.append(bar);
}

function contextualHelp(card, host, body){
  const panel = node("section", "cc-context");
  panel.id = "cc-context-" + card.id;
  panel.hidden = true;
  const icon = btn("", toggle, "cc-question", "help", t("查看完整信息 · " + card.title, "Details · " + card.title));
  icon.setAttribute("aria-controls", panel.id);
  icon.setAttribute("aria-expanded", "false");
  const heading = node("div", "cc-context-title");
  heading.append(node("strong", "", card.title), btn(t("收起", "Close"), toggle, "", "x"));
  panel.append(heading);
  for(const key of ["summary", "premise", "advice"]){
    if(!card[key]) continue;
    const part = node("div", "cc-context-part");
    part.append(node("small", "", field(key)), node("p", "", card[key]));
    panel.append(part);
  }
  const source = node("small", "cc-context-source");
  bindCopy(source, () => [
    card.subtitle,
    [SHELF_MAP.get(card.shelf).label, card.badge, card.id].filter(Boolean).join(" · "),
    card.sourceIds?.length && RECEIPT[locale].sources + card.sourceIds.join(locale === "en" ? ", " : "、"),
    card.tags?.length && (locale === "en" ? "Tags: " : "标签：") + card.tags.join(locale === "en" ? ", " : "、"),
    RECEIPT[locale].app + DECK.appLabel + " (" + DECK.app + ") · " + RECEIPT[locale].batch + DECK.batch + " · " + DECK.version,
    locale === "en" ? "Review stays local. Send the receipt manually for verification." :
      "仅本地筛选。主动贴回回执后，由目标应用核账再处理。"
  ].filter(Boolean).join("\n"));
  panel.append(source);
  function toggle(){
    const open = panel.hidden;
    panel.hidden = !open;
    icon.setAttribute("aria-expanded", String(open));
    body.querySelectorAll(".cc-field").forEach(field => { field.hidden = open; });
    if(!open) icon.focus({preventScroll:true});
  }
  host.append(icon);
  body.append(panel);
}

function renderCardFront(card){
  if(!card){
    sheet.classList.remove("cc-front");
    delete sheet.dataset.drag;
    delete sheet.dataset.kind;
    const calm = node("div", "cc-calm");
    const allPending = pendingCards("all").length;
    if(allPending === 0){
      calm.append(
        node("h3", "", t(`全部 ${CARDS.length} 张卡片已筛完`, `Review complete (${CARDS.length}/${CARDS.length})`)),
        node("p", "", t(`点击下方「复制回执」生成标准回执文本，主动贴回给「${DECK.appLabel}」核账后再推进。`, `Copy the receipt and send it to ${DECK.appLabel} for verification.`))
      );
      const btns = node("div", "cc-calm-btns");
      btns.append(
        btn(t("复制回执", "Copy receipt"), () => openMode("summary"), "cc-main", "copy"),
        btn(t("查看已处理清单", "View decisions"), () => { S.tab = "done"; render(); persist(); }, "cc-alt")
      );
      calm.append(btns);
    }else{
      const shelfLabel = SHELF_MAP.get(S.shelf)?.label || S.shelf;
      calm.append(
        node("h3", "", t(`「${shelfLabel}」已全部筛完`, `${shelfLabel} is complete`)),
        node("p", "", t(`其余货架还有 ${allPending} 张待筛选卡片，可切换「全部」继续筛选或先复制当前回执。`, `Pending on other shelves: ${allPending}. View all to continue or copy a partial receipt.`))
      );
      const btns = node("div", "cc-calm-btns");
      btns.append(
        btn(t(`查看全部待筛 (${allPending})`, `View all pending (${allPending})`), () => { S.shelf = "all"; S.tab = "pending"; render(); persist(); }, "cc-main"),
        btn(t("复制回执", "Copy receipt"), () => openMode("summary"), "cc-alt", "copy")
      );
      calm.append(btns);
    }
    sheet.append(calm);
    return;
  }

  const shelf = SHELF_MAP.get(card.shelf) || { label: card.shelf, tone: 0 };
  const list = pendingCards();
  const pos = list.indexOf(card) + 1;

  sheet.classList.add("cc-front");
  sheet.dataset.drag = "true";
  sheet.dataset.id = card.id;
  sheet.dataset.kind = String(shelf.tone);

  const cover = node("div", "cc-cover");
  cover.append(node("div", "cc-grip"));

  const face = node("div", "cc-face");
  const emb = node("span", "cc-emblem");
  emb.append(glyph("tag"));
  face.append(emb, node("span", "cc-face-shelf", shelf.label));
  if(card.badge){
    face.append(node("span", "cc-face-badge", card.badge));
  }

  face.append(node("span", "cc-face-pos", `${pos} / ${list.length}`));
  const details = node("div", "cc-details");
  contextualHelp(card, face, details);__AUDIO_BIND__

  const focus = node("div", "cc-focus");
  const leftCol = node("div");
  leftCol.append(node("h2", "", card.title));
  const link = card.subtitle || [shelf.label, card.badge].filter(Boolean).join(" · ");
  leftCol.append(node("p", "cc-linkline", link));
  const mark = node("span", "wf-mark");
  mark.setAttribute("aria-hidden", "true");
  mark.append(node("i"));
  focus.append(leftCol, mark);

  const peek = btn("", e => {
    if(e.detail === 0) toggleOverview();
  }, "cc-peek", "", t("展开卡片总览", "Open card overview"));
  peek.setAttribute("aria-controls", "cc-list");
  cover.append(face, focus, peek);

  if(card.summary){
    const fSum = node("div", "cc-field");
    fSum.append(
      node("div", "cc-label", field("summary")),
      node("p", "cc-value", card.summary)
    );
    details.append(fSum);
  }

  const fPrem = node("div", "cc-field");
  fPrem.append(
    node("div", "cc-label", field("premise")),
    node("p", "cc-premise", card.premise)
  );
  details.append(fPrem);

  const fAdv = node("div", "cc-field cc-advice");
  fAdv.append(
    node("div", "cc-advice-label", field("advice")),
    node("p", "cc-advice-text", card.advice)
  );
  details.append(fAdv);

  const { ta, head } = createNoteInput(card, field("notePlaceholder"), t("卡片备注", "Card note"));
  details.append(head, ta);

  const moves = node("div", "cc-moves");
  const iconByDir = { right: "check", left: "clock", up: "chat", down: "archive" };
  for(const dir of ["left", "up", "down", "right"]){
    const act = ACTIONS[dir];
    const b = btn(
      act.label,
      () => triggerAxis(card, dir),
      dir === "right" ? "cc-main" : "",
      iconByDir[dir],
      () => direction(dir) + (locale === "en" ? ": " : "：") + act.label
    );
    b.dataset.action = dir;
    moves.append(b);
  }
  details.append(moves);

  sheet.append(cover, details);
}

function renderActionConfirm(card, dir){
  if(!card){ backToCard(); return; }
  const act = ACTIONS[dir];
  sheet.classList.remove("cc-front");
  delete sheet.dataset.drag;
  delete sheet.dataset.kind;

  titleBar(() => `${direction(dir)} · ${act.label}`);
  sheet.append(
    node("p", "cc-subhead", `[${card.id}] ${card.title}`),
    node("p", "cc-blurb", act.description)
  );

  let selectedDate = S.decisions[card.id]?.reviewDate || "";
  let dateInput = null;

  if(act.askDate){
    const presets = [
      { label: t("3 天后", "In 3 days"), value: dayOffset(3) },
      { label: t("1 周后", "In 1 week"), value: dayOffset(7) },
      { label: t("2 周后", "In 2 weeks"), value: dayOffset(14) },
      { label: t("暂不设日期", "No date"), value: "" }
    ];
    const choices = node("div", "cc-choices");
    const syncQuick = () => {
      choices.querySelectorAll("button").forEach(b => {
        b.setAttribute("aria-pressed", String(b.dataset.date === selectedDate));
      });
    };
    presets.forEach(p => {
      const b = node("button");
      b.type = "button";
      b.dataset.date = p.value;
      b.append(node("span", "", p.label), node("small", "", p.value || t("空", "None")));
      b.addEventListener("click", () => {
        selectedDate = p.value;
        if(dateInput) dateInput.value = selectedDate;
        syncQuick();
      });
      choices.append(b);
    });
    sheet.append(choices);

    const form = node("div", "cc-form");
    const lbl = node("label");
    lbl.append(node("span", "", t("可选复看日期（YYYY-MM-DD）", "Optional review date (YYYY-MM-DD)")));
    dateInput = document.createElement("input");
    dateInput.type = "date";
    dateInput.max = "9999-12-31";
    dateInput.value = selectedDate;
    dateInput.addEventListener("change", () => {
      selectedDate = dateInput.value;
      syncQuick();
    });
    lbl.append(dateInput);
    form.append(lbl);
    sheet.append(form);
    syncQuick();
  }

  const { ta, head } = createNoteInput(
    card,
    () => (locale === "en" ? "Optional: " : "选填：") + labels().notes[dir] + "…",
    () => labels().notes[dir]
  );
  sheet.append(head, ta);

  const actions = node("div", "cc-actions");
  actions.append(
    btn(t("返回卡面", "Back"), backToCard, "cc-alt"),
    btn(
      t(`确认${act.label}`, `Confirm: ${act.label}`),
      () => {
        if(dateInput && !dateInput.reportValidity()) return;
        const cleanDate = dateInput?.value || "";
        markDecision(card, dir, { reviewDate: cleanDate }, dir);
      },
      dir === "down" ? "cc-danger" : "cc-main"
    )
  );
  sheet.append(actions);
}

function inlineDecision(row, meta, card, rec){
  row.dataset.doneId = card.id;
  const select = node("select", "cc-status-select");
  ariaLabel(select, t(card.title + " · 处理决定", card.title + " · Decision"));
  for(const key of DIRECTIONS){
    const option = node("option", "", ACTIONS[key].label);
    option.value = key;
    select.append(option);
  }
  select.value = rec.action;
  meta.append(select);
  const date = node("input", "cc-review-date");
  date.type = "date";
  date.max = "9999-12-31";
  ariaLabel(date, t(card.title + " · 复看日期", card.title + " · Review date"));
  date.value = rec.reviewDate || "";
  const act = ACTIONS[rec.action];
  if(act.askDate || rec.reviewDate) meta.append(date);
  function update(e){
    if(!date.reportValidity() || (date.value && !isRealDay(date.value))) return;
    const action = select.value;
    const reviewDate = date.value;
    if(action === rec.action && reviewDate === (rec.reviewDate || "")) return;
    // Preserve the original swipe order for the pull tab, even after edits.
    commit(() => {
      S.decisions[card.id] = { ...rec, action, reviewDate };
    }, t("已更新本地决定：" + card.title, "Decision updated: " + card.title));
    const target = Array.from(sheet.querySelectorAll("[data-done-id]"))
      .find(el => el.dataset.doneId === card.id);
    target?.querySelector("." + e.target.className)?.focus({preventScroll:true});
    target?.scrollIntoView({block:"nearest", behavior:"instant"});
  }
  select.addEventListener("change", update);
  date.addEventListener("change", update);
  const { ta, head } = createNoteInput(card, () => labels().notes[rec.action] +
    (locale === "en" ? " · Add a note" : " · 轻点补充"), () => labels().notes[rec.action]);
  ta.classList.add("cc-inline-note");
  row.append(head, ta);
}

function renderDoneList(){
  sheet.classList.remove("cc-front");
  delete sheet.dataset.drag;
  delete sheet.dataset.kind;

  const doneInShelf = processedCards();
  if(!doneInShelf.length){
    const calm = node("div", "cc-calm");
    calm.append(
      node("h3", "", t("当前货架暂无已处理卡片", "No decisions on this shelf yet")),
      node("p", "", t("回到「待筛选」滑动卡头或点击下方四向按钮，即可把卡片分流归档。", "Go to Pending and swipe a card header or choose one of the four actions.")),
      btn(t("返回待筛选", "Back to pending"), () => { S.tab = "pending"; render(); persist(); }, "cc-main")
    );
    sheet.append(calm);
    return;
  }

  const wrap = node("div", "cc-done-wrap");
  for(const dir of DIRECTIONS){
    const act = ACTIONS[dir];
    const items = doneInShelf.filter(c => S.decisions[c.id]?.action === dir);
    if(!items.length) continue;

    const section = node("section");
    const head = node("div", "cc-group-head");
    head.append(
      node("span", "", () => `${direction(dir)} · ${act.groupTitle}`),
      node("span", "cc-group-count", countLabel(items.length, "项", "item"))
    );
    const list = node("div", "cc-done-list");

    items.forEach(c => {
      const rec = S.decisions[c.id];
      const sh = SHELF_MAP.get(c.shelf) || { label: c.shelf, tone: 0 };
      const row = node("div", "cc-done-item");
      const top = node("div", "cc-done-top");
      top.append(
        node("div", "cc-done-title", `[${c.id}] ${c.title}`),
        btn(t("恢复待筛", "Restore"), () => restoreCard(c), "cc-restore-btn")
      );
      const meta = node("div", "cc-done-meta");
      const tag = node("span", "cc-tag", sh.label);
      tag.dataset.tone = String(sh.tone);
      meta.append(tag);
      row.append(top, meta);
      contextualHelp(c, top, row);
      inlineDecision(row, meta, c, rec);
      list.append(row);
    });

    section.append(head, list);
    wrap.append(section);
  }
  sheet.append(wrap);
}

function renderSummary(){
  sheet.classList.remove("cc-front");
  delete sheet.dataset.drag;
  delete sheet.dataset.kind;

  titleBar(t("生成与复制回执", "Receipt preview"));

  const stats = node("div", "cc-summary-stats");
  for(const dir of DIRECTIONS){
    const act = ACTIONS[dir];
    const count = CARDS.filter(c => S.decisions[c.id]?.action === dir).length;
    const box = node("div", "cc-stat-box");
    box.append(node("b", "", String(count)), node("span", "", act.label));
    stats.append(box);
  }
  sheet.append(stats);

  const tip = node("div", "cc-fallback-tip");
  tip.setAttribute("role", "status");
  tip.hidden = true;
  sheet.append(tip);

  const area = node("textarea", "cc-summary-area");
  area.id = "cc-receipt-text";
  area.readOnly = true;
  bindCopy(area, buildReceiptText, "value");
  ariaLabel(area, t("标准回执文本", "Receipt text"));
  sheet.append(area);

  function selectAllFallback(showTip = true){
    area.dataset.fallback = "true";
    area.focus();
    area.select();
    try{ area.setSelectionRange(0, area.value.length); }catch{}
    if(showTip){
      tip.hidden = false;
      bindCopy(tip, t(`当前容器未开放剪贴板写入，已为你全选下方回执，直接复制贴回给「${DECK.appLabel}」即可。`, `Clipboard access is unavailable. Copy the selected receipt and send it to ${DECK.appLabel}.`));
    }
  }

  async function doCopy(){
    tip.hidden = true;
    delete area.dataset.fallback;
    try{
      if(navigator.clipboard && typeof navigator.clipboard.writeText === "function"){
        await navigator.clipboard.writeText(area.value);
        setStatus(t(`已复制回执，可贴回给「${DECK.appLabel}」核账`, `Receipt copied. Send it to ${DECK.appLabel} for verification.`));
        return;
      }
    }catch{}
    try{
      area.focus();
      area.select();
      if(document.execCommand && document.execCommand("copy")){
        setStatus(t(`已复制回执，可贴回给「${DECK.appLabel}」核账`, `Receipt copied. Send it to ${DECK.appLabel} for verification.`));
        return;
      }
    }catch{}
    selectAllFallback(true);
  }

  const actions = node("div", "cc-actions");
  actions.append(
    btn(t("返回", "Back"), backToCard, "cc-alt"),
    btn(t("全选回执", "Select all"), () => selectAllFallback(false), "cc-alt"),
    btn(t("一键复制回执", "Copy receipt"), doCopy, "cc-main", "copy")
  );
  sheet.append(actions);
}

function renderPause(){
  sheet.classList.remove("cc-front");
  delete sheet.dataset.drag;
  delete sheet.dataset.kind;

  titleBar(t("导出进度 / 粘贴恢复", "Back up or restore progress"));
  sheet.append(
    node("p", "cc-blurb", t(`导出文本与当前批次（${DECK.app} / ${DECK.batch} / ${DECK.version}）绑定，可跨设备或重启窗口后无损续筛，不会触发任何外部写入。`, `Save this text to resume on another device or later. It only works with this batch (${DECK.app} / ${DECK.batch} / ${DECK.version}). Nothing is sent automatically.`))
  );

  const exportArea = node("textarea", "cc-summary-area cc-compact-area");
  exportArea.id = "cc-progress-export";
  exportArea.readOnly = true;
  exportArea.value = packProgress();
  ariaLabel(exportArea, t("导出的进度数据", "Exported progress"));
  sheet.append(exportArea);

  const exportBtns = node("div", "cc-actions");
  exportBtns.style.borderTop = "0";
  exportBtns.style.paddingTop = "8px";
  exportBtns.append(
    btn(t("全选进度", "Select all"), () => {
      exportArea.focus();
      exportArea.select();
    }, "cc-alt"),
    btn(t("复制进度", "Copy progress"), async () => {
      try{
        if(navigator.clipboard && navigator.clipboard.writeText){
          await navigator.clipboard.writeText(exportArea.value);
          setStatus(t("已复制本批次进度", "Progress copied"));
          return;
        }
      }catch{}
      exportArea.focus();
      exportArea.select();
      try{ document.execCommand("copy"); }catch{}
      setStatus(t("已全选进度文本，请手动复制保存", "Progress selected. Copy and save it manually."));
    }, "cc-main", "copy")
  );
  sheet.append(exportBtns);

  const divider = node("div", "cc-pause-divider");
  divider.append(node("p", "cc-subhead", t("粘贴恢复进度", "Restore from backup")));
  const importArea = node("textarea", "cc-note");
  importArea.id = "cc-progress-import";
  bindCopy(importArea, t("在此粘贴同批次导出的 JSON 进度文本…", "Paste the progress JSON for this batch…"), "placeholder");
  ariaLabel(importArea, t("粘贴待恢复的进度文本", "Paste saved progress"));
  const msgEl = node("div", "cc-fallback-tip");
  msgEl.setAttribute("role", "alert");
  msgEl.hidden = true;
  divider.append(importArea, msgEl);
  sheet.append(divider);

  const actions = node("div", "cc-actions");
  actions.append(
    btn(t("返回", "Back"), backToCard, "cc-alt"),
    btn(t("确认恢复进度", "Restore progress"), () => {
      msgEl.hidden = true;
      try{
        const restored = unpackProgress(importArea.value);
        commit(() => { S = restored; }, t("已恢复粘贴的筛选进度", "Progress restored"));
      }catch(err){
        msgEl.hidden = false;
        bindCopy(msgEl, err.copy || t("进度校验失败", "Invalid progress"));
      }
    }, "cc-main")
  );
  sheet.append(actions);
}

function renderReset(){
  sheet.classList.remove("cc-front");
  delete sheet.dataset.drag;
  delete sheet.dataset.kind;

  titleBar(t("重置本批次筛选进度", "Reset batch progress"));
  sheet.append(
    node("p", "cc-blurb", t(`确定清空本批次（${DECK.batch}）已做的 ${totalProcessedCount()} 项决策与全部备注吗？清空前建议先复制进度或回执留底。`, `Clear all decisions (${totalProcessedCount()}) and notes for ${DECK.batch}? Copy your progress or receipt first.`))
  );
  const actions = node("div", "cc-actions");
  actions.append(
    btn(t("取消", "Cancel"), backToCard, "cc-alt"),
    btn(t("确认重置", "Reset batch"), resetAllCards, "cc-danger", "reset")
  );
  sheet.append(actions);
}

function toggleOverview(){
  if(busy || drafting || writing || mode !== "card" || S.tab !== "pending" || !pendingCards().length) return;
  spread = !spread;
  render();
}

function render(){__AUDIO_STOP__
  const wasOpen = listEl.dataset.open === "true";
  const keyboard = app.contains(document.activeElement) && document.activeElement.matches(":focus-visible");
  const before = { rects: new Map(), previousCard: sheet.dataset.id };
  if(!prefersReducedMotion()){
    app.querySelectorAll("[data-id]").forEach(el => before.rects.set(el.dataset.id, el.getBoundingClientRect()));
  }
  if(drag) cancelDragOnBlur();
  finishView.unmount(true);
  endWriting();
  sheet.style.transform = "";
  delete sheet.dataset.id;
  delete sheet.dataset.drag;
  sheet.classList.remove("cc-front");
  listEl.style.paddingTop = "";
  if(!readingPoint) app.style.minHeight = "";

  const locked = mode !== "card";
  const pendingInShelf = pendingCards();
  const doneInShelf = processedCards();
  const doneTotal = totalProcessedCount();
  const cur = currentCard();
  if(cur && S.selected !== cur.id) S.selected = cur.id;

  // Header
  bindCopy(q("#cc-progress"), t(`已处理 ${doneTotal}/${CARDS.length}`, `Done ${doneTotal}/${CARDS.length}`));
  const copyBtn = q("#cc-copy-btn");
  copyBtn.dataset.hasDone = String(doneTotal > 0);
  bindCopy(copyBtn.querySelector("span"), mode === "summary" ? t("返回卡面", "Back") : t("复制回执", "Copy receipt"));

  // Shelf pills
  app.querySelectorAll(".cc-pill").forEach(pill => {
    const sh = pill.dataset.shelf;
    pill.setAttribute("aria-pressed", String(S.shelf === sh));
    pill.disabled = locked;
    const count = sh === "all"
      ? pendingCards("all").length
      : pendingCards(sh).length;
    const name = SHELF_MAP.get(sh)?.label || sh;
    bindCopy(pill, sh === "all" ? t(`全部 (${count})`, `All (${count})`) : `${name} (${count})`);
  });

  // View tabs
  const tabPending = q("#cc-tab-pending");
  const tabDone = q("#cc-tab-done");
  tabPending.setAttribute("aria-pressed", String(S.tab === "pending"));
  tabDone.setAttribute("aria-pressed", String(S.tab === "done"));
  tabPending.querySelector("span").textContent = String(pendingInShelf.length);
  tabDone.querySelector("span").textContent = String(doneInShelf.length);
  tabPending.disabled = locked;
  tabDone.disabled = locked;

  const canSpread = !locked && S.tab === "pending" && pendingInShelf.length > 0;
  if(!canSpread) spread = false;
  const spreadBtn = q("#cc-spread");
  spreadBtn.disabled = !canSpread;
  spreadBtn.hidden = S.tab === "done" || locked;
  spreadBtn.replaceChildren(glyph(spread ? "layers" : "grid"), node("span", "", spread ? t("收起", "Close") : t("总览", "Overview")));
  spreadBtn.setAttribute("aria-controls", "cc-list");
  spreadBtn.setAttribute("aria-expanded", String(spread));
  ariaLabel(spreadBtn, spread ? t("收起总览，返回当前卡", "Close overview and return to card") : t("展开卡片总览", "Open card overview"));

  // Footer
  q("#cc-pause").hidden = locked;
  q("#cc-pause").disabled = busy;
  q("#cc-undo").disabled = locked || !undoStack.length;
  q("#cc-reset").disabled = locked || (doneTotal === 0 && Object.keys(S.notes).length === 0);
  const canTurn = !locked && S.tab === "pending" && !spread && pendingInShelf.length > 1;
  q("#cc-prev").disabled = !canTurn;
  q("#cc-next").disabled = !canTurn;
  if(S.tab === "done"){
    bindCopy(q("#cc-index"), countLabel(doneInShelf.length, "项", "item"));
  }else if(spread){
    bindCopy(q("#cc-index"), countLabel(pendingInShelf.length, "张", "card"));
  }else{
    bindCopy(q("#cc-index"), `${cur ? pendingInShelf.indexOf(cur) + 1 : 0} / ${pendingInShelf.length}`);
  }

  // Stacked card headers (shared optical light source)
  listEl.replaceChildren();
  listEl.dataset.open = String(spread);
  ariaLabel(listEl, spread ? t("卡片总览", "Card overview") : t("堆叠卡头", "Stacked cards"));
  if(!locked && S.tab === "pending" && pendingInShelf.length){
    const curIdx = cur ? pendingInShelf.indexOf(cur) : -1;
    const orderedOthers = curIdx >= 0
      ? [...pendingInShelf.slice(curIdx + 1), ...pendingInShelf.slice(0, curIdx)]
      : pendingInShelf;
    const stack = spread ? pendingInShelf : orderedOthers.slice(0, 3).reverse();
    stack.forEach((row, i) => {
      const sh = SHELF_MAP.get(row.shelf) || { label: row.shelf, tone: 0 };
      const b = node("button", "cc-row cc-wallet");
      b.type = "button";
      b.dataset.id = row.id;
      b.dataset.kind = String(sh.tone);
      if(spread) b.setAttribute("aria-current", String(row.id === cur?.id));
      b.style.setProperty("--inset", (spread ? 0 : (stack.length - i) * 1.6) + "%");
      b.title = `${sh.label} · ${row.title}`;
      b.addEventListener("click", () => selectCard(row.id));

      const emb = node("span", "cc-emblem");
      emb.append(glyph("tag"));
      const arrow = glyph("right");
      arrow.className = "cc-arrow";
      b.append(
        emb,
        node("span", "cc-row-shelf", sh.label),
        node("span", "cc-row-title", row.title)
      );
      if(row.badge){
        b.append(node("span", "cc-row-type", row.badge));
      }
      b.append(arrow);
      listEl.append(b);
    });
  }

  // Main sheet body
  sheet.replaceChildren();
  sheet.hidden = spread;

  if(mode === "pause") renderPause();
  else if(mode.startsWith("action-")) renderActionConfirm(cur, mode.slice(7));
  else if(mode === "summary") renderSummary();
  else if(mode === "reset") renderReset();
  else if(S.tab === "done") renderDoneList();
  else if(!spread){ renderCardFront(cur); attachEdge(); }

  const arriving = Boolean(cur && lastRenderedCardId && lastRenderedCardId !== cur.id);
  lastRenderedCardId = cur ? cur.id : null;
  finishView.mount(
    sheet.querySelector(".cc-cover"),
    arriving,
    listEl.childElementCount ? listEl : null
  );
  restorePosition();
  arrange(before, wasOpen, locked, keyboard);
}

// Event bindings
app.querySelectorAll(".cc-pill").forEach(pill => {
  pill.addEventListener("click", () => {
    if(busy || mode !== "card") return;
    const shelf = pill.dataset.shelf;
    if(S.shelf === shelf) return;
    S.shelf = shelf;
    const first = pendingCards(shelf)[0];
    if(first) S.selected = first.id;
    setStatus("");
    render();
    persist();
  });
});

q("#cc-tab-pending").addEventListener("click", () => {
  if(busy || mode !== "card" || S.tab === "pending") return;
  S.tab = "pending";
  spread = false;
  setStatus("");
  render();
  persist();
});

q("#cc-tab-done").addEventListener("click", () => {
  if(busy || mode !== "card" || S.tab === "done") return;
  S.tab = "done";
  spread = false;
  setStatus("");
  render();
  persist();
});

q("#cc-spread").addEventListener("click", toggleOverview);
q("#cc-pause").addEventListener("click", () => openMode("pause"));

q("#cc-copy-btn").addEventListener("click", () => {
  if(busy) return;
  if(mode === "summary") backToCard();
  else openMode("summary");
});

q("#cc-prev").addEventListener("click", () => turnCard(-1));
q("#cc-next").addEventListener("click", () => turnCard(1));

q("#cc-undo").addEventListener("click", () => {
  if(busy || mode !== "card" || !undoStack.length) return;
  S = undoStack.pop();
  spread = false;
  persist();
  render();
  setStatus(t("已撤销上一步操作", "Last change undone"));
});

q("#cc-reset").addEventListener("click", () => {
  if(busy || mode !== "card") return;
  openMode("reset");
});

// Keyboard shortcuts (strictly guarded against IME & text inputs)
document.addEventListener("keydown", e => {
  if(e.isComposing || drafting || e.keyCode === 229 || e.defaultPrevented) return;
  const activeEl = document.activeElement;
  if(activeEl?.closest("textarea,input,select") && !(e.key === "Escape" && activeEl.readOnly)) return;
  if(e.key === "Escape"){__AUDIO_ESC__
    const help = sheet.querySelector('.cc-question[aria-expanded="true"]');
    if(help){ e.preventDefault(); help.click(); help.focus({preventScroll:true}); return; }
    if(mode !== "card"){ e.preventDefault(); backToCard(); }
    else if(spread){ e.preventDefault(); spread = false; render(); }
    return;
  }
  if(mode === "card" && S.tab === "pending" && !spread && !e.altKey && !e.ctrlKey && !e.metaKey){
    if(e.key === "ArrowLeft"){ e.preventDefault(); turnCard(-1); }
    else if(e.key === "ArrowRight"){ e.preventDefault(); turnCard(1); }
  }
});

// Four-way swipe gesture ONLY on .cc-cover (never fires on details/inputs/buttons)
const STAMP_COLORS = {
  right: "var(--jade)",
  left: "var(--ice)",
  up: "var(--gold)",
  down: "var(--rust)"
};

function onDragMove(e){
  if(!drag || drag.id !== e.pointerId) return;
  const dx = e.clientX - drag.x;
  const dy = e.clientY - drag.y;
  const ax = Math.abs(dx), ay = Math.abs(dy);
  if(Math.hypot(dx, dy) > 8) drag.moved = true;
  finishView.move(e);
  if(!drag.axis){
    if(Math.max(ax, ay) < 9 || Math.min(ax, ay) > Math.max(ax, ay) * 0.83) return;
    drag.axis = ax > ay ? "x" : "y";
  }
  const horizontal = drag.axis === "x";
  const m = horizontal ? dx : dy;
  const n = horizontal ? dy : dx;
  const move = Math.sign(m) * Math.min(115, Math.abs(m) * 0.76);
  sheet.style.transform = horizontal
    ? `translateX(${move}px) rotate(${move * 0.035}deg)`
    : `translateY(${move}px) scale(.986)`;
  const threshold = horizontal ? drag.minX : drag.minY;
  drag.dir = Math.abs(m) >= threshold && Math.abs(m) > Math.abs(n) * 1.15
    ? (horizontal ? (dx < 0 ? "left" : "right") : (dy < 0 ? "up" : "down"))
    : "";
  if(drag.dir){
    sheet.dataset.stamp = ACTIONS[drag.dir].stamp;
    sheet.style.setProperty("--stamp-color", STAMP_COLORS[drag.dir]);
  }else{
    delete sheet.dataset.stamp;
    sheet.style.removeProperty("--stamp-color");
  }
}

function detachDragListeners(){
  finishView.release();
  window.removeEventListener("pointermove", onDragMove);
  window.removeEventListener("pointerup", releaseDrag);
  window.removeEventListener("pointercancel", releaseDrag);
  window.removeEventListener("blur", cancelDragOnBlur);
}

function cancelDragOnBlur(){
  finishView.reset();
  if(!drag) return;
  const d = drag;
  drag = null;
  detachDragListeners();
  try{
    if(sheet.hasPointerCapture && sheet.hasPointerCapture(d.id)){
      sheet.releasePointerCapture(d.id);
    }
  }catch{}
  delete sheet.dataset.stamp;
  sheet.style.removeProperty("--stamp-color");
  sheet.style.transform = "";
}

function releaseDrag(e){
  if(!drag || drag.id !== e.pointerId) return;
  const d = drag;
  drag = null;
  detachDragListeners();
  try{
    if(sheet.hasPointerCapture && sheet.hasPointerCapture(d.id)){
      sheet.releasePointerCapture(d.id);
    }
  }catch{}
  delete sheet.dataset.stamp;
  sheet.style.removeProperty("--stamp-color");

  if(e.type === "pointerup" && !d.moved && Math.hypot(e.clientX - d.x, e.clientY - d.y) <= 8 && performance.now() - d.start < 480){
    sheet.style.transform = "";
    toggleOverview();
    return;
  }
  if(e.type === "pointerup" && d.dir){
    const dx = e.clientX - d.x, dy = e.clientY - d.y;
    const horizontal = d.axis === "x", v = horizontal ? dx : dy, cross = horizontal ? dy : dx;
    const threshold = horizontal ? d.minX : d.minY;
    const sign = d.dir === "left" || d.dir === "up" ? -1 : 1;
    if(v * sign < threshold || Math.abs(v) <= Math.abs(cross) * 1.15) d.dir = "";
  }
  if(e.type === "pointercancel") finishView.reset();
  if(e.type === "pointerup" && d.dir){
    triggerAxis(currentCard(), d.dir);
    return;
  }
  const before = sheet.style.transform;
  sheet.style.transform = "";
  if(before && !prefersReducedMotion() && sheet.animate){
    try{
      sheet.animate([{ transform: before }, { transform: "none" }], { duration: 180, easing: "ease-out" });
    }catch{}
  }
}

sheet.addEventListener("pointerdown", e => {
  if(writing || !sheet.dataset.drag || busy || drafting || !e.isPrimary || e.button !== 0) return;
  if(e.target.closest("button:not(.cc-peek),input,textarea,label,select,.cc-details")) return;
  if(!e.target.closest(".cc-cover")) return;
  if(drag) cancelDragOnBlur();
  landing?.cancel();
  try{
    sheet.setPointerCapture(e.pointerId);
  }catch{}
  drag = {
    id: e.pointerId,
    moved: false,
    start: performance.now(),
    x: e.clientX,
    y: e.clientY,
    axis: "",
    dir: "",
    minX: Math.max(48, Math.min(76, (sheet.clientWidth || 320) * 0.18)),
    minY: 50
  };
  finishView.press(e);
  window.addEventListener("pointermove", onDragMove);
  window.addEventListener("pointerup", releaseDrag);
  window.addEventListener("pointercancel", releaseDrag);
  window.addEventListener("blur", cancelDragOnBlur);
});

function renderFatalError(err){
  try{
    if(!sheet) return;
    sheet.hidden = false;
    sheet.classList.remove("cc-front");
    const box = document.createElement("div");
    box.className = "cc-error-fallback";
    const h = document.createElement("h3");
    bindCopy(h, t("卡包界面渲染遇到异常", "Unable to display the deck"));
    const p = document.createElement("p");
    bindCopy(p, t(`当前环境未能完成动态卡片渲染，请使用浏览器打开离线版或直接反馈给「${DECK.appLabel}」。`, `Open the offline file in a browser or contact ${DECK.appLabel}.`));
    const pre = document.createElement("pre");
    pre.textContent = err && err.message ? String(err.message) : String(err);
    box.append(h, p, pre);
    sheet.replaceChildren(box);
  }catch{}
}

try{
  render();
}catch(err){
  renderFatalError(err);
}
})();
"""


def verify_embed_compliance(html_text: str, storage_key: str) -> None:
    """Strictly enforce all sandboxed inline-embed HTML static compliance gates."""
    byte_size = len(html_text.encode("utf-8"))
    if byte_size >= EMBED_MAX_BYTES:
        raise ComplianceError(
            f"Embed 产物体积超限：{byte_size} bytes >= {EMBED_MAX_BYTES} bytes (512 KB)"
        )

    forbidden_patterns: list[tuple[str, str]] = [
        (r"\.(?:innerHTML|outerHTML)\s*=|\.insertAdjacentHTML\s*\(|document\.write(?:ln)?\s*\(", "禁止动态 HTML"),
        (r"<(?:foreignObject|use|image|animate|set)\b|<svg\b[^>]*\s(?:on\w+|href|xmlns)\s*=", "禁止外部或可执行 SVG"),
        (r"content-security-policy", "禁止包含 CSP <meta>"),
        (r"100d?vh", "禁止使用 100vh 或 100dvh"),
        (r":root\b", "禁止使用 :root 选择器"),
        (r"https?://", "禁止包含任何外链或 http(s) URL"),
        (r"\b(?:fetch\s*\(|(?:XMLHttpRequest|WebSocket|sendBeacon)\b)", "禁止包含外网请求 API"),
        (r"<audio\b", "禁止包含 <audio> 标签"),
        (r"new\s+Audio\s*\(", "禁止包含 Audio 构造函数"),
        (r"createElement\(\s*['\"]audio['\"]\s*\)", "禁止动态创建 audio 元素"),
        (r"data:audio/", "禁止嵌入任何 data:audio 数据"),
        (r"cardNarrator|cc-speaker|cc-capsule|OFFLINE_RECORDINGS", "禁止残留音频播放器代码"),
    ]
    for pattern, reason in forbidden_patterns:
        if re.search(pattern, html_text, flags=re.IGNORECASE):
            raise ComplianceError(f"Embed 静态门禁拦截：{reason} (命中规则 {pattern})")

    required_tokens = [
        (storage_key, f"缺少独立存储键 {storage_key}"),
        ("cc-static-fallback", "缺少禁 JS 静态兜底卡单"),
        ("SecurityError", "缺少 localStorage SecurityError 静默降级逻辑"),
        ("createWalletFinish", "缺少整叠光影组件"),
        ("--background", "缺少宿主主题变量 --background 适配"),
        ("--foreground", "缺少宿主主题变量 --foreground 适配"),
    ]
    for token, reason in required_tokens:
        if token not in html_text:
            raise ComplianceError(f"Embed 静态门禁拦截：{reason}")


def build_html(
    deck: dict[str, Any],
    *,
    mode: str,
    deck_dir: Path | None = None,
    audio_dir: Path | None = None,
    ignore_missing_audio: bool = False,
) -> str:
    """Build complete HTML for the given validated deck in `offline` or `embed` mode."""
    if mode not in ("offline", "embed"):
        raise ValueError(f"不支持的构建模式: {mode!r}（仅支持 offline / embed）")

    finish_css, finish_js = _load_finish_assets()

    audio_bank: dict[str, str] = {}
    if mode == "offline" and deck_dir is not None:
        audio_bank = _collect_offline_audio(deck, deck_dir, audio_dir, ignore_missing_audio)

    has_audio = bool(audio_bank)
    # Strip audioFile field from runtime client payload in embed mode so zero audio references remain
    client_deck = json.loads(json.dumps(deck))
    if mode == "embed":
        for c in client_deck["cards"]:
            c.pop("audioFile", None)

    style_blocks = [BASE_CSS.strip(), finish_css.strip()]
    if has_audio:
        style_blocks.append((PLAYER_DIR / "player.css").read_text(encoding="utf-8").strip())
    full_css = "\n".join(style_blocks)

    extra_icons = ""
    audio_block = ""
    audio_stop = ""
    audio_bind = ""
    audio_esc = ""
    if has_audio:
        extra_icons = (
            ',\n  speak: "M11 4L5.8 8H3v8h2.8l5.2 4zM15 8a5.8 5.8 0 0 1 0 8m3.2-11a10 10 0 0 1 0 14",'
            '\n  stopVoice: "M7 7h10v10H7Z"'
        )
        audio_block = (
            f"const OFFLINE_RECORDINGS = Object.freeze({safe_json_for_script(audio_bank)});\n"
            + (PLAYER_DIR / "player.js").read_text(encoding="utf-8").strip()
        )
        audio_stop = "\n  cardNarrator.stop();"
        audio_bind = "\n  cardNarrator.bind(card, face);"
        audio_esc = (
            '\n    const spk = q(\'.cc-speaker[aria-pressed="true"]\');'
            "\n    if(spk){ e.preventDefault(); spk.click(); return; }"
        )

    full_js = (
        APP_JS
        .replace("__RECEIPT_JSON__", safe_json_for_script(RECEIPT))
        .replace("__EXTRA_ICONS__", extra_icons)
        .replace("__FINISH_JS__", finish_js.strip())
        .replace("__OFFLINE_AUDIO_BLOCK__", audio_block)
        .replace("__AUDIO_STOP__", audio_stop)
        .replace("__AUDIO_BIND__", audio_bind)
        .replace("__AUDIO_ESC__", audio_esc)
        .replace("__DECK_JSON__", safe_json_for_script(client_deck))
    )

    subtitle_html = (
        f'  <p class="cc-subtitle">{_html.escape(deck["subtitle"])}</p>\n'
        if deck.get("subtitle")
        else ""
    )

    en = deck["locale"] == "en"
    html_doc = f"""<!doctype html>
<html lang="{"en" if en else "zh-CN"}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{_html.escape(deck["title"])}</title>
<style>
{full_css}
</style>
</head>
<body data-mode="{mode}">
<main id="cc-lab">
 <section id="cc-app" aria-label="{_html.escape(deck["title"])}">
  <noscript><style>
   #cc-app :is(#cc-locale,#cc-copy-btn,#cc-progress,.cc-shelves,.cc-tabs,.cc-foot){{display:none}}
  </style></noscript>
  <header class="cc-head">
   <svg aria-hidden="true" class="cc-logo" viewBox="0 0 40 40" fill="none">
    <defs>
     <linearGradient id="cc-navy" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#597ca8"/><stop offset="1" stop-color="#152e51"/></linearGradient>
     <linearGradient id="cc-flap" x1="0" y1="0" x2=".9" y2="1"><stop stop-color="#87a6c5"/><stop offset=".5" stop-color="#395b88"/><stop offset="1" stop-color="#203c60"/></linearGradient>
    </defs>
    <path fill="url(#cc-navy)" d="M2 13Q2 8 8 8h24q6 0 6 6v16q0 6-6 6H8q-6 0-6-6z"/>
    <rect x="6" y="7" width="25" height="18" rx="3" transform="rotate(-10 6 7)" fill="#feedd2"/>
    <rect x="9" y="9" width="26" height="19" rx="3" fill="#afc9e9"/>
    <rect x="6" y="13" width="28" height="15" rx="2" fill="#fffaf1"/>
    <path d="M2 15Q20 23 38 15v15q0 6-6 6H8q-6 0-6-6z" fill="url(#cc-flap)" stroke="#294766" stroke-width=".6"/>
    <circle cx="20" cy="25" r="2.5" fill="#eeddbd"/>
   </svg>
   <h1>{_html.escape(deck["title"])}</h1>
   <button type="button" id="cc-locale"><span lang="zh">中</span> / <span lang="en">EN</span></button>
   <span id="cc-progress" class="cc-progress" role="status">{"Done" if en else "已处理"} 0/{len(deck["cards"])}</span>
   <span class="cc-space"></span>
   <button type="button" id="cc-copy-btn"><i data-ic="copy"><svg viewBox="0 0 24 24" stroke="currentColor" fill="none" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 9h10v11H9zM5 15H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v1"/></svg></i><span>{"Copy receipt" if en else "复制回执"}</span></button>
  </header>
{subtitle_html}  <div class="cc-shelves" role="group" aria-label="{"Filter by shelf" if en else "货架筛选"}">
{_render_shelf_pills(deck)}
  </div>

  <div class="cc-tabs" role="group" aria-label="{"Switch view" if en else "视图切换"}">
   <button type="button" id="cc-tab-pending" aria-pressed="true"><b>{"Pending" if en else "待筛选"}</b> <span>{len(deck["cards"])}</span></button>
   <button type="button" id="cc-tab-done" aria-pressed="false"><b>{"Done" if en else "已处理"}</b> <span>0</span></button>
   <span class="cc-space"></span>
   <button type="button" id="cc-spread" aria-expanded="false">{"Overview" if en else "总览"}</button>
  </div>

  <div class="cc-desk">
   <div id="cc-list" role="group" aria-label="{"Stacked cards" if en else "堆叠卡头"}"></div>
   <article class="cc-sheet cc-wallet" id="cc-sheet">
{_render_static_fallback(deck)}
   </article>
  </div>

  <footer class="cc-foot">
   <button type="button" id="cc-prev" aria-label="{"Previous card" if en else "上一张"}"><i data-ic="left"><svg viewBox="0 0 24 24" stroke="currentColor" fill="none" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M15 6l-6 6 6 6"/></svg></i></button>
   <span id="cc-index">1 / {len(deck["cards"])}</span>
   <button type="button" id="cc-next" aria-label="{"Next card" if en else "下一张"}"><i data-ic="right"><svg viewBox="0 0 24 24" stroke="currentColor" fill="none" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 6l6 6-6 6"/></svg></i></button>
   <span class="cc-space"></span>
   <button type="button" id="cc-pause" aria-label="{"Back up or restore progress" if en else "进度备份，导出或粘贴恢复"}">{"Backup" if en else "进度备份"}</button>
   <button type="button" id="cc-undo" aria-label="{"Undo last change" if en else "撤销上一步"}" disabled>{"Undo" if en else "撤销"}</button>
   <button type="button" id="cc-reset" aria-label="{"Reset this batch" if en else "重置本批次进度"}" disabled>{"Reset" if en else "重置"}</button>
  </footer>
  <div id="cc-status" role="status" aria-live="polite"></div>
  <div id="cc-disk" aria-live="polite"></div>
  <template id="cc-glyph"><svg viewBox="0 0 24 24" stroke="currentColor" fill="none" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path/></svg></template>
 </section>
</main>
<script>
{full_js}
</script>
</body>
</html>
"""

    if mode == "embed":
        verify_embed_compliance(html_doc, deck["storageKey"])
    return html_doc


def build_arg_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="构建通用筛选卡包。 Build a self-contained offline or embed deck."
    )
    ap.add_argument(
        "--input",
        "-i",
        required=True,
        type=Path,
        help="输入卡包。 Input JSON matching deck.schema.json.",
    )
    ap.add_argument(
        "--mode",
        "-m",
        required=True,
        choices=("offline", "embed"),
        help="构建模式。 Choose standalone offline or sandboxed embed HTML.",
    )
    ap.add_argument(
        "--output",
        "-o",
        required=True,
        type=Path,
        help="输出 HTML 文件路径。 Output HTML path.",
    )
    ap.add_argument(
        "--audio-dir",
        type=Path,
        default=None,
        help="可选本地 MP3 根目录。 Optional root for offline MP3 files.",
    )
    ap.add_argument(
        "--ignore-missing-audio",
        action="store_true",
        help="跳过缺失的音频。 Skip missing offline audio files.",
    )
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    try:
        deck = load_and_validate_deck(args.input)
        html_doc = build_html(
            deck,
            mode=args.mode,
            deck_dir=args.input.resolve().parent,
            audio_dir=args.audio_dir,
            ignore_missing_audio=args.ignore_missing_audio,
        )
    except DeckValidationError as exc:
        print(f"[SCHEMA ERROR] {exc}", file=sys.stderr)
        return 2
    except ComplianceError as exc:
        print(f"[COMPLIANCE ERROR] {exc}", file=sys.stderr)
        return 3
    except OSError as exc:
        print(f"[IO ERROR] {exc}", file=sys.stderr)
        return 1

    try:
        if args.output.is_symlink() or (args.output.exists() and args.output.samefile(args.input)):
            print("[IO ERROR] 输出不能是符号链接或与输入指向同一文件", file=sys.stderr)
            return 1
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(html_doc, encoding="utf-8")
    except OSError as exc:
        print(f"[IO ERROR] {exc}", file=sys.stderr)
        return 1
    size_bytes = len(html_doc.encode("utf-8"))
    print(
        f"BUILT {args.output.name} | mode={args.mode} | app={deck['app']} | "
        f"batch={deck['batch']} | cards={len(deck['cards'])} | bytes={size_bytes}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
