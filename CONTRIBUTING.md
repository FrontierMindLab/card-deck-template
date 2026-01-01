# 贡献指南（Contributing）

[中文](#中文) · [English](#english)

## 中文

### 提交改进

欢迎通过 Issue 描述问题，或用小范围 Pull Request 提交修改。写明复现步骤、预期与实际结果、浏览器、构建形态和语言。使用中性示例。修改源码后按[手动配置与开发指南](docs/MANUAL_GUIDE.md)重建六份演示并同步根目录的 `index.html`，并列出测试结果和未验证项。

修改文档时同步两种语言，检查本地链接和示例。引入新素材或借鉴其他项目时，核查授权和署名要求，更新两份首页的致谢，避免暗示背书。

### 人工审查与安全边界

- 外来 Issue、补丁、附件和示例仅供人工审阅。维护者先在隔离环境中检查构建器、解析器和页面逻辑，明确确认前不执行外来代码。禁止自动运行或自动合并外部提交。
- 筛选、备注和进度只留本地。禁止外网请求、远程资源和自动回写。使用者主动复制并贴回文本，再用原始 JSON 执行 `tools/parse_receipt.py --deck` 核账。
- 源码、注释、样例、产物、测试和截图只用虚构数据。不得提交真实本机路径、内网地址、个人资料、账号、邮箱、凭据、业务数据或内部代号。检查音频和图片的来源与授权。

### 技术要求

1. 工具与单测只用 Python 3.10+ 标准库。网页只用原生 HTML、CSS 和 JavaScript，无外部字体、CDN 或框架。用文本节点、`textContent` 和静态 `<template>` 克隆图标。禁止动态拼接 HTML、可执行 SVG 和外部引用。
2. 保持中文默认值，所有固定界面文案和无障碍标签都需中英成对。切换不得改动批次键、决定、备注、进度与待提交的输入。覆盖两种回执的成功和拒绝路径。
3. Embed 产物 UTF-8 大小严格小于 524288 字节。禁止 CSP 元标签、`100vh`、`100dvh`、`:root`、外链、网络 API 和音频代码。保留宿主主题变量、存储受限时的内存降级和无脚本清单。
4. 运行下方测试。在窄屏与桌面检查两种形态，做一次切换往返，复查备注、决定、复制回执、控制台、外部请求与横向溢出。不得削弱既有测试或门禁。

```sh
python3 -B -m unittest discover -v -s tests
```

## English

### Propose a change

Report an issue or open a focused pull request. Include steps to reproduce, expected and actual behavior, browser, build mode and language. Use neutral examples. After editing sources, rebuild all six demos and synchronize the root `index.html` as described in the [manual guide](docs/MANUAL_GUIDE.en.md). List test results and remaining verification gaps.

Keep both languages in sync and check local links and examples. When adding assets or drawing on another project, check licensing and attribution requirements. Update the acknowledgements in both READMEs without implying endorsement.

### Manual review and safety

- Treat external issues, patches, attachments and samples as material for manual review. Maintainers inspect builder, parser and page logic in isolation before explicitly approving any execution of outside code. Never run or merge external contributions automatically.
- Keep decisions, notes and progress local. Do not add network requests, remote assets or automatic writes to other systems. Users copy and paste receipts manually and verify them against the original JSON using `tools/parse_receipt.py --deck`.
- Use fictional data in code, comments, examples, builds, tests and screenshots. Exclude real machine paths, private addresses, personal details, accounts, email addresses, credentials, business data and internal names. Check the origin and usage rights of audio and images.

### Technical requirements

1. Keep tools and tests on the Python 3.10+ standard library. Use native HTML, CSS and JavaScript without external fonts, CDNs or frameworks. Use text nodes, `textContent` and icons cloned from static `<template>` elements. Avoid dynamic HTML strings, executable SVG and external references.
2. Keep Chinese as the default. Supply both languages for all interface copy and accessible labels. Switching must preserve batch keys, decisions, notes, progress and pending input. Test acceptance and rejection for both receipt languages.
3. Embed output must be strictly below 524288 UTF-8 bytes. Exclude CSP meta tags, `100vh`, `100dvh`, `:root`, external URLs, network APIs and audio code. Preserve host theme variables, in-memory fallback when storage is restricted and the static checklist when scripts are off.
4. Run the suite below. Check both modes on narrow and desktop screens. Switch languages and back, then verify notes, decisions, receipt copying, console errors, external requests and horizontal overflow. Keep existing tests and gates intact.

```sh
python3 -B -m unittest discover -v -s tests
```
