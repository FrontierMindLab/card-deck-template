**简体中文** · [English](MANUAL_GUIDE.en.md) · [返回首页](../README.md)

# 手动配置与开发指南

从项目根目录运行下方命令。只想试用时，下载并解压项目，双击根目录的 `index.html` 即可。它和 `demos/blank-demo-offline.html` 内容相同。

## 快速上手

**只想试用**时，双击本地的[中文空白示例](../demos/blank-demo-offline.html)，在现代浏览器打开即可。断网可用，无需启动服务器、登录、安装依赖或配置密钥。自定义卡包、解析回执和运行测试只需 Python 3.10+ 标准库。

1. **第 1 分钟，筛一张卡。** 点「优先推进」，再点「已处理」查看结果。可改选决定、补备注或恢复待筛。键盘可用 Tab 移动焦点、Enter 激活按钮、左右方向键翻卡。点「复制回执」预览，再按「一键复制回执」。剪贴板受限时可全选并手动复制。
2. **第 2 分钟，核对回执。** 把完整回执保存为 UTF-8 纯文本 `receipt.txt`，用生成页面的那份 JSON 核对。如果从全新示例只处理了第一张，应看到 `"reconciled": true`、`"decidedCount": 1` 和 `"undecidedCount": 3`。

   ```sh
   python3 -B tools/parse_receipt.py --deck examples/blank-demo.json --file receipt.txt
   ```

3. **第 3 分钟，换成自己的卡。** 将下方完整示例保存为 `my-deck.json`，按需修改标题和卡片，执行以下命令。双击 `my-deck.html` 即可开始新一轮筛选。已有的输出文件会被覆盖，请使用新文件名。

   ```sh
   python3 -B tools/build_deck.py --input my-deck.json --mode offline --output my-deck.html
   python3 -B tools/build_deck.py --input my-deck.json --mode embed --output my-embed.html
   ```

## 单卡 JSON 示例

以下输入符合 [JSON Schema Draft 2020-12](../schema/deck.schema.json)。构建器在本地校验字段、唯一性、引用关系和批次键，无需在线获取 Schema。

```json
{
  "schemaVersion": "1.0",
  "app": "reading",
  "appLabel": "阅读清单",
  "batch": "round-01",
  "version": "v1",
  "title": "周末读什么",
  "shelves": [{"id": "books", "label": "图书"}],
  "actions": {
    "right": {"label": "开读", "description": "这周开始读", "groupTitle": "本周阅读"},
    "left": {"label": "稍后", "description": "可选下次复看日期", "groupTitle": "稍后再看", "askDate": true},
    "up": {"label": "讨论", "description": "带到读书会", "groupTitle": "一起讨论"},
    "down": {"label": "归档", "description": "从本轮移出", "groupTitle": "暂时归档"}
  },
  "cards": [
    {"id": "book-01", "shelf": "books", "title": "城市散步指南", "premise": "周末有一小时空闲", "advice": "先读第一章，选一条步行路线。"}
  ]
}
```

- 可设 1–6 个货架、1–100 张卡。各自的 `id` 须唯一，货架 ID 不能用 `all`。每张卡必填 `id`、`shelf`、`title`、`premise`、`advice`，其中 `shelf` 指向已有货架。四向动作均需定义。
- 卡包标题、接收方、卡片标题、货架标签和源号需写成单行，避开分隔符 `｜`。源号还需避开 `、`，分组名避开 `】`，备注标签避开 `：`。分组名、备注标签和回执尾注也需单行。多行说明可放在 `premise` 或 `advice`，多行备注在回执中用 ` / ` 连接。
- 每轮更换 `batch`，通常省略 `storageKey` 让构建器自动推导。复制示例时请同步更新或移除旧键。浏览器可能限制本地文件存储，关闭前可选「进度备份」导出 JSON，在同应用、批次、版本和卡片顺序的页面恢复。回执只含已处理项，不能代替进度备份。
- HTML 含全部卡片原文，进度和回执可能包含备注，均未加密。请保管好这些文件，共享设备上注意本地留存。核账只能核对结构与卡包标识，不能证明回执来源或操作者身份。
- 可选 MP3 仅用于离线模式。在卡片的 `audioFile` 填本地相对路径，默认以输入 JSON 所在目录为根，也可指定 `--audio-dir`。仅对可信卡包启用，并检查所有引用文件，音频内容会随 HTML 一并交付。缺失文件默认报错，可用 `--ignore-missing-audio` 跳过。内嵌模式不读取音频。

## 核心原则

- **手动交接**。滑卡、记笔记和自动保存都只在本地进行。由使用者主动复制、贴回完整回执并用原卡包核账，再决定下一步。核账工具只输出 JSON。
- **零依赖**。工具和测试使用 Python 标准库。页面只用原生 HTML、CSS 和 JavaScript，无远端字体、脚本或网络请求。
- **批次隔离**。存储键始终是 `deck.<app>.<batch>.v1`。应用或批次不同，进度彼此独立。

## 交互与手感特性

- 四向动作默认直接生效。按钮从左到右为左、上、下、右，右滑为主操作。每个方向可设 `confirm: true` 打开确认面板，或设 `askDate: true` 选填复看日期。两者默认都为 `false`。
- 卡头共享光影与阻尼动效。点按卡头或聚焦后按回车打开总览。支持减少动态效果，倾斜光影需手动开启。
- 点击或向左拉右缘卡耳，取回当前货架最近处理的卡片和备注。已处理清单支持改选、编辑备注、修改或清空已有日期，改选保留日期和原始拉回顺序。
- 建议独立高亮。点卡面或清单上的问号查看字段、来源与批次。窄屏输入时页面跟随可视区域调整，点「完成输入」退出。连续输入可一次撤销。
- 有本地 MP3 时，离线播放器支持暂停、收起、0.75×–2× 倍速及设备支持的音量调节。

## 目录结构

| 路径 | 用途 |
| --- | --- |
| `README.md`、`README.en.md`、`CONTRIBUTING.md`、`LICENSE` | 使用指南、贡献规范和 MIT 许可证 |
| `schema/deck.schema.json` | 输入规范 |
| `tools/deck_common.py`、`build_deck.py`、`parse_receipt.py` | 校验与格式化、双形态构建、解析与核账 |
| `assets/finish/`、`assets/player/` | 整叠光影、可选离线播放器 |
| `examples/blank-demo.json`、`blank-demo-en.json`、`starter-deck.json` | 中文空白、英文空白、中文入门卡包 |
| `demos/` | `blank-demo`、`blank-demo-en`、`starter` 各有 `-offline.html` 与 `-embed.html` |
| `index.html` | 根目录试玩入口，与中文离线样例逐字节相同 |
| `docs/` | 中英文手册、交互动图与双端实拍预览图 |
| `tests/test_deck_kit.py` | 单测与命令行集成测试 |

## 双形态说明

| 特性 | `--mode offline` | `--mode embed` |
| --- | --- | --- |
| 本地浏览器打开 | 支持 | 支持 |
| 本地 MP3 | 有文件时按需嵌入 | 剥离音频路径、播放器与数据 |
| UTF-8 体积小于 512 KiB | 建议 | 强制 |
| 无 CSP 元标签、`100vh`、`100dvh`、`:root`、外链和外网 API | 模板默认满足 | 静态门禁 |
| 宿主主题变量和 `light-dark()` 回退 | 支持 | 支持 |
| 存储受限时转内存、禁脚本时显示静态清单 | 支持 | 支持 |

## 标准回执格式

以下展示中文格式。切到英文后，核账使用[英文格式](MANUAL_GUIDE.en.md#standard-receipt-format)和同一份卡包。

```text
【卡包回执｜应用：<app>｜批次：<batch>｜版本：<version>】
摘要：<title>｜接收方：<appLabel>｜日期：YYYY-MM-DD｜已处理：<done> / <total>

【右滑｜<right.groupTitle>】
1. [<cardId>] <title>｜货架：<shelfLabel>｜源号：<id1>、<id2>
   <right.noteLabel>：<note>

【左滑｜<left.groupTitle>】
1. [<cardId>] <title>｜货架：<shelfLabel>｜复看日期：YYYY-MM-DD
   <left.noteLabel>：<note>

【上滑｜<up.groupTitle>】
无

【下滑｜<down.groupTitle>】
无

注：仅本地筛选生成文本；须由用户主动复制并贴回给目标应用，经 parse_receipt.py 核账后方可进入下一步，不会因滑卡或本地保存自动触发任何外部写入。
```

两种语言共用 `【】`、`｜`、源号分隔符 `、` 和备注标签后的 `：`。请保留摘要、按顺序排列的四个分区、空组标记和尾注。每组从 1 编号，复看日期、源号和缩进备注按需出现。只处理部分卡片也能核账。

`tools/parse_receipt.py` 可读 `--file` 或标准输入，`--compact` 输出单行 JSON。退出码 `0` 表示成功，省略 `--deck` 时只查格式且 `reconciled` 为 `false`。`1` 表示输入卡包或读写出错，`2` 表示结构、日期、重复编号或决定数量错误，`3` 表示应用、批次、版本、卡片、总数或其他卡包字段不符。

## 双语 locale 与中 / EN 实时切换

省略 `locale` 或填写 `"locale": "zh"` 时默认中文，填写 `"locale": "en"` 时默认英文。打开[英文示例](../demos/blank-demo-en-offline.html)，在页首点 **中 / EN** 即可切换。界面、默认标签和当前回执预览同步更新，作者提供的标题、卡片、货架、动作及自定义标签或尾注保持原文。

切换保留货架、选卡、决定、备注、待确认日期和撤销记录，存储键与备份格式不变。刷新时重新使用卡包指定语言。核账器从抬头识别语言，两个版本均用同一份原始 JSON 核账。不同样例批次各自独立。

## 运行本地自测

若要复用根目录入口，可在仓库公开并启用 GitHub Pages 后，选择 `main` 分支的根目录作为站点来源。站点只应包含公开样例。

修改源码或样例后，从项目根目录重建六份演示页，再运行测试。下列命令会更新 `demos/` 和根目录的 `index.html`。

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

## 已知未验证边界

手机真机的方向传感器权限弹窗、陀螺仪手感、内嵌 WebView 触摸帧率、滚动惯性与软键盘遮挡仍需逐设备验证。未获授权时保留触摸光影。部分移动浏览器只允许硬件按键调音量，播放器会隐藏不可用的滑块。
