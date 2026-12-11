# Visual Slide Chain (`visual-slide-chain`)

[![License: AGPL-3.0](https://img.shields.io/badge/License-AGPL--3.0-blue.svg)](./LICENSE)

一条将 **结构图解（Stage 1） → 高审美 HTML 演示与课件直嵌（Stage 2） → 原生可编辑 `.pptx` 导出（Stage 3）** 串联起来的开源 Agent Skill。

> 核心理念：**“能用整体框架和图解展示的，绝不用小字堆砌；已有互动课件无需转成 PPT，直接在幻灯片舞台内原生嵌入运行。”**

---

## 三阶段链式架构

```text
┌─────────────────────────────────────────────────────────────────────────┐
│ Stage 1 · visual-explainer（强制防罗嗦硬门禁 + 图解骨架）                  │
│   • 默认严格门禁（lint_deck.mjs）：无图超 180 字、有图旁白超 260 字、       │
│     列表 > 5 项或正文 < 14px 直接报错阻断，逼迫信息进入图框/表格          │
│   • 零依赖离线编译 Mermaid / <ve-flow> / <ve-bars> / SVG 框架图            │
└───────────────────────────────────┬─────────────────────────────────────┘
                                    ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ Stage 2 · guizang-ppt-skill（Magazine / Swiss 演示舞台 + 互动课件直嵌）    │
│   • 双视觉流派（瑞士国际主义 / 电子杂志），内置演讲者视图 P、激光笔 L、总览 ESC │
│   • data-courseware 专页直接以隔离 iframe 内嵌互动 HTML 课件，支持全屏与锁页  │
│   • 支持常规目录交付或 --inline-courseware 单文件离线打包                  │
└───────────────────────────────────┬─────────────────────────────────────┘
                                    ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ Stage 3 · ppt-master 引擎（高保真原生可编辑 .pptx 还原）                  │
│   • 自动桥接未修改原版 hugohe3/ppt-master（svg_quality_checker +         │
│     svg_to_pptx），输出原生 DrawingML 可编辑形状、转场与演讲备注           │
│   • 互动课件页不强行转码，自动生成带可点击超链接的「课件直连卡片页」        │
│   • 未安装 ppt-master 时自动优雅回退至内置 python-pptx 导出器              │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## 快速安装

### 1. 作为 Agent Skill 安装（DSH / Claude Code / Codex / Cursor）

```bash
npx skills add AronRolstonAlex/visual-slide-chain
```

或将仓库目录复制到技能根目录（例如 DSH 用户级目录 `~/.dsh/skills/visual-slide-chain`）。

### 2. 运行依赖

- **Stage 1 & Stage 2（HTML 图解 + 演示舞台 + 课件内嵌）**：仅需 **Node.js 20+**，**零 npm 外部依赖**。
- **Stage 3（可选 `.pptx` 导出）**：Python 3.10+ 搭配 `python-pptx`、`lxml`（可选 `Pillow`）：

```bash
pip install python-pptx lxml pillow
```

---

## 三步命令行实操

```bash
# Stage 1 + Stage 2：编译图解、内嵌课件、执行防冗余 Lint，生成演示 HTML
node scripts/build_deck.mjs \
  --style swiss \
  --theme ikb \
  --title "三角形中位线探究" \
  --slides examples/demo-courseware-deck/slides.html \
  --notes examples/demo-courseware-deck/notes.json \
  --out /tmp/demo-out/index.html

# 可选单文件模式（将自包含课件 HTML 直接 srcdoc 内嵌进 index.html）
node scripts/build_deck.mjs ... --inline-courseware

# Stage 3（可选）：同步导出原生可编辑 .pptx（课件页自动保留直连跳转卡片）
python3 scripts/export_pptx.py /tmp/demo-out/index.html /tmp/demo-out/deck.pptx

# 独立运行防小字/防臃肿质量检查
node scripts/lint_deck.mjs /tmp/demo-out/index.html --strict
```

---

## 内嵌互动课件用法（无需转成 PPT）

只需在片段中声明 `data-courseware`：

```html
<section class="slide courseware-embed" data-slide-id="courseware-demo" data-courseware="./courseware/triangle-midsegment.html">
  <h2>三角形中位线 · 交互探究课件</h2>
</section>
```

构建器会自动挂载：
- **事件隔离**：在课件 `<iframe>` 内拖拽图形、滚轮缩放或触控操作时，自动阻断外层 PPT 的滚轮/滑动翻页，避免课堂触控大屏误翻页；
- **课堂快捷栏**：支持 **防误触锁页**、**一键全屏互动** 与 **新窗口独立打开**；
- **Stage 3 `.pptx` 协同**：导出 `.pptx` 时不会破坏课件，而是生成一张美观的「互动课件直连卡片页」附带超链接。

---

## 目录结构

- `SKILL.md` — Agent Skill 主入口与三阶段工作流契约
- `scripts/` — `compile_diagrams.mjs`、`build_deck.mjs`、`lint_deck.mjs`、`export_pptx.py`、`preview_deck.sh`
- `assets/` — 双风格舞台模板（`template-swiss.html`、`template-magazine.html`）、本地 `motion.min.js` 与 `kit/`（含 Obsidian Pele 离线 Mermaid 渲染器）
- `references/` — 三阶段规范与课件内嵌细则
- `examples/demo-courseware-deck/` — 含 Mermaid 架构图、自定义 SVG 几何图与可交互几何课件的完整示例
- `LICENSE` & `THIRD_PARTY_NOTICES.md` — GNU AGPL-3.0 协议与完整上游归属声明

---

## 开源协议与致谢

本项目采用 **GNU Affero General Public License v3.0 (AGPL-3.0)** 开源发布（详见 [LICENSE](./LICENSE)），向以下开源项目及其作者致谢（完整版权与许可详情见 [THIRD_PARTY_NOTICES.md](./THIRD_PARTY_NOTICES.md)）：

- **[nicobailon/visual-explainer](https://github.com/nicobailon/visual-explainer)**（MIT License）— Stage 1 图解骨架、`kit/` 与“文字仅作题注”核心理念
- **[op7418/guizang-ppt-skill](https://github.com/op7418/guizang-ppt-skill)**（AGPL-3.0 License）— Stage 2 杂志风/瑞士风 HTML 舞台与演讲者同步运行时
- **[hugohe3/ppt-master](https://github.com/hugohe3/ppt-master)**（MIT License）— Stage 3 SVG→DrawingML 原生 `.pptx` 架构灵感与可选进阶工作流衔接
