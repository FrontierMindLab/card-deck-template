<p align="center"><strong>简体中文</strong> · <a href="README.en.md">English</a></p>

<h1 align="center">拍板卡 · Card Deck Template</h1>

<p align="center">
  <strong>AI 提了十条建议，怎么只同意其中一条？</strong><br>
  把长清单变成一叠离线卡片。你逐张拍板，Agent 拿回执逐项核对。
</p>

<p align="center">
  <a href="#try"><strong>30 秒试玩</strong></a>　·　<a href="#agent">复制给 Agent</a>　·　<a href="#receipt">看核账结果</a>　·　<a href="docs/MANUAL_GUIDE.md">进阶指南</a>
</p>

<p align="center">
  <img src="docs/demo-interaction.gif" width="396" alt="在第一张卡点优先推进，切换到英文并打开回执预览，已处理仍为 1/4"><br>
  <sub>点一次「优先推进」，切到英文再打开回执。四张卡里，只选了这一张。</sub>
</p>

> [!IMPORTANT]
> **右滑只记下选择。** 滑卡、写备注和保存进度都在本地完成。只有你主动复制并贴回回执，Agent 才会在对话里收到这份结果。

<a id="try"></a>

## 01　用 30 秒，给第一张卡留个条件

**本地双击**　从 [GitHub 仓库](https://github.com/FrontierMindLab/card-deck-template) 选择 **Code → Download ZIP**，解压后双击 `index.html`。断网也能玩，无需安装 Python。

**在线试玩**　[打开四张示例卡 ↗](https://frontiermindlab.github.io/card-deck-template/)（仓库公开并启用 GitHub Pages 后可用）。

第一张建议梳理快速上手页。写下 **「只出草稿，先别改文件」**，点 **优先推进**。先别管后面三张，直接点右上角 **复制回执**，看看这句备注跟着哪张卡走了。

| 你的想法 | 滑动卡头或点按钮 |
| :--- | :--- |
| 「就从这件开始，按备注来。」 | **→ 优先推进** |
| 「等下个版本再看。」 | **← 改期再看** |
| 「先说说要花多少时间？」 | **↑ 先深聊** |
| 「这轮用不上，留个记录。」 | **↓ 暂归档** |

选快了？从右边缘拉回上一张，或在 **已处理** 里改选、补备注。点 **中 / EN** 可以切换界面和回执语言，卡片原文和你的决定都会保留。

<details>
<summary>展开看桌面全貌和中英文手机界面</summary>

<p align="center">
  <img src="docs/preview-zh-desktop.png" width="720" alt="桌面端展示四张叠放的卡，当前卡含背景、建议、备注框和四个动作"><br>
  <img src="docs/preview-mobile-bilingual.png" width="590" alt="中文和英文手机示例并排展示，四个动作都在卡片底部">
</p>

</details>

<a id="agent"></a>

## 02　换成你的清单，只发一句话

让能读写项目文件、运行 **Python 3.10+** 的 Agent 打开仓库。工具只用标准库，零第三方依赖。复制下面这句话，把最后一行换成你的清单。

```text
请按 README.md 的「Agent 操作约定」把清单做成离线卡包，
等我贴回回执后只核账、不执行：
改写快速上手页、检查深色模式对比度、评估离线音频、整理常见问题。
```

收到 **`deck.html`** 后双击打开。筛到想停的地方，点 **复制回执 → 一键复制回执**，把全文贴回同一对话。剪贴板受限时可以全选手动复制。

<details>
<summary><strong>Agent 操作约定</strong> · 展开查看制卡与核账命令</summary>

1. 从仓库根目录读取 [卡包规范](schema/deck.schema.json) 和 [中文样例](examples/blank-demo.json)。每项一卡，沿用示例的四向动作。每轮使用新的 `batch`，省略 `storageKey`。保存为 `deck.json`。若下列文件名已占用，整轮改用新文件名，保留旧文件。
2. 构建离线页面，交付 `deck.html` 后停下。保留本轮原始 JSON，等待用户贴回完整回执。

   ```sh
   python3 -B tools/build_deck.py --input deck.json --mode offline --output deck.html
   ```

3. 将回执原样保存为 UTF-8 文本 `receipt.txt`，用生成这份 HTML 的 JSON 核账。

   ```sh
   python3 -B tools/parse_receipt.py --deck deck.json --file receipt.txt
   ```

4. 仅当退出码为 `0` 且 `reconciled` 为 `true` 时，按卡片编号汇总决定、备注与待筛项。失败就停下，指出不匹配之处。未选的卡保持待筛，执行任何方案前另等用户明确确认。

</details>

<a id="receipt"></a>

## 03　四张只选一张，另外三张怎么算？

**仍然待筛。** 回执只列已处理项，核账脚本用原卡包找出其余编号。回到开头的全新示例，只处理第一张，结果里会有这三个字段。

| 核账结果 | 你能确认什么 |
| :--- | :--- |
| `reconciled: true` | 回执与这批卡对得上 |
| `summary.decidedCount: 1` | 只记录了一项决定 |
| `summary.undecidedCount: 3` | 还有三项没表态，编号见 `undecidedCardIds` |

这就是**确定性核账**。脚本按规则检查应用、批次、版本、卡片编号和数量。贴错批次、重复记了一张或数量对不上，都会报错。省略 `--deck` 只能检查格式。

<details>
<summary>用第一步的中文示例亲自核一次</summary>

把完整回执存为项目根目录下的 UTF-8 文本 `receipt.txt`，在该目录运行以下命令。即使中途切换了界面语言，也要用最初打开的示例对应的 JSON。

```sh
python3 -B tools/parse_receipt.py --deck examples/blank-demo.json --file receipt.txt
```

</details>

> [!NOTE]
> 核账成功无法证明是谁做的选择，也不授予执行权限。卡包和回执都是明文，分享前请检查卡片内容和备注。

---

**继续探索**　[手动配置、内嵌模式与测试](docs/MANUAL_GUIDE.md) · [贡献指南](CONTRIBUTING.md) · [MIT 许可证](LICENSE)

**致谢**　感谢 JSON Schema Draft 2020-12、Python 标准库与开放 Web 平台的维护者，让制卡、浏览和核账都能在本地完成。
