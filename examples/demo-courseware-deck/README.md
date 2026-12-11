# Demo: 三角形中位线交互课件联动演示

本示例展示 `visual-slide-chain` 的完整三阶段链路：

1. **Stage 1（`visual-explainer`）**：`slides.html` 第 2 页使用 `<pre class="mermaid">` 自动编译为高清响应式 SVG 流程图；第 4 页采用极简对比表替代长段落说明。
2. **Stage 2（`guizang` 舞台 + 互动课件直嵌）**：第 3 页通过 `data-courseware="./courseware/triangle-midsegment.html"` 直接嵌入原生 HTML5 Canvas 动态几何课件（支持拖拽顶点 A/B/C、防误触锁页、全屏互动）。
3. **Stage 3（原生 `.pptx` 导出）**：导出的 `.pptx` 中，常规页与流程图转为原生可编辑形状与文本框，第 3 页自动生成带相对超链接的「互动课件直连卡片页」。

```bash
# 目录版构建
node ../../scripts/build_deck.mjs \
  --style swiss --theme ikb --title "Visual Slide Chain 演示" \
  --slides slides.html --notes notes.json --out ./dist/index.html --strict

# 导出配套 .pptx
python3 ../../scripts/export_pptx.py ./dist/index.html ./dist/deck.pptx
```
