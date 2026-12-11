# Stage 2b: Direct Interactive Courseware Embedding

Interactive HTML courseware (dynamic geometry, physics simulations, interactive quizzes) **must never be converted into static PPT slides**. Embed it directly inside the Stage 2 HTML deck.

## Minimal Slide Authoring Syntax

Write a `<section>` with `data-courseware="<relative-or-absolute-path.html>"`:

```html
<section class="slide courseware-embed" data-slide-id="cw-midsegment" data-courseware="./courseware/triangle-midsegment.html">
  <h2>三角形中位线定理 · 动态探究课件</h2>
</section>
```

`scripts/build_deck.mjs` automatically expands this into:
1. A compact `.cw-bar` header (courseware badge, title, `防误触: 已锁翻页` toggle, `全屏互动` button, and `新窗口` fallback link).
2. A sandboxed responsive `<iframe class="cw-iframe">` filling the remaining viewport.
3. Automatic event isolation: wheel scrolling and touch swiping inside the courseware iframe (or while locked) will **not** accidentally flip slides.

## Two Delivery Modes

| Mode | Flag | When to Use |
|---|---|---|
| **Relative directory bundle** (default) | *(none)* | Courseware loads external local scripts/images or stays modular under `dist/courseware/`. |
| **Single-file portable HTML** | `--inline-courseware` | Courseware HTML is self-contained; `build_deck.mjs` injects it via `srcdoc` so one `.html` file runs completely offline. |
