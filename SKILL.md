---
name: visual-slide-chain
description: "Strict 3-stage chained PPT builder: (1) visual-explainer figure-first & hard anti-bloat lint gate (blocks verbose prose walls and tiny <14px labels), (2) guizang-ppt-skill Magazine/Swiss HTML stage with direct interactive HTML courseware iframe embedding without PPT conversion, (3) native editable .pptx export via unmodified ppt-master DrawingML engine. Triggers on chained PPT, 链式PPT, 内嵌课件PPT, 互动课件演示, visual-slide-chain."
license: AGPL-3.0
author: AronRolstonAlex
version: "1.1.0"
---

# Visual Slide Chain (v1.1.0)

Strict three-stage presentation workflow:

```text
Stage 1: visual-explainer + Hard Anti-Bloat Gate
  └─ Figures lead, words label; lint_deck.mjs blocks verbose walls & <14px body text by default
Stage 2: guizang-ppt-skill HTML Stage + Direct Courseware Embed
  └─ Magazine / Swiss deck with presenter view; interactive HTML courseware stays HTML via <iframe>
Stage 3: ppt-master Native .pptx Reconstruction
  └─ Invokes unmodified hugohe3/ppt-master (svg_quality_checker + svg_to_pptx) to emit editable DrawingML .pptx
```

## Hard Rules

1. **Strict anti-bloat enforcement (Stage 1):** `build_deck.mjs` enforces `lint_deck.mjs` in **strict mode by default**:
   - Non-visual slides > 180 chars → **blocked** (replace prose with an SVG diagram, `<ve-flow>`, or table).
   - Slides with a visual whose non-diagram text > 260 chars → **blocked** (move speaker details into `SPEAKER_NOTES`).
   - More than 5 bullets on a slide → **blocked**.
   - Body inline `font-size < 14px` → **blocked**.
2. **Never convert embedded interactive courseware to PPT (Stage 2):** Mount any interactive HTML courseware with `data-courseware="<path-to-courseware.html>"`. It renders live inside an isolated `<iframe>` (with swipe-lock and fullscreen controls) and exports as a clickable **Courseware Launch Card** in Stage 3.
3. **High-fidelity `.pptx` reconstruction via `ppt-master` (Stage 3):** `scripts/export_pptx.py` defaults to `--engine auto`, automatically locating unmodified `ppt-master` (e.g. `/root/.dsh/skill-registry/third-party/ppt-master`) to run `svg_quality_checker.py` + `svg_to_pptx.py` into native editable DrawingML `.pptx` (falling back to built-in `python-pptx` only when `ppt-master` is absent).

## Workflow

### Step 1 — Clarify Scope & Courseware Assets

Confirm only missing parameters:
- **Topic & audience** (teaching / tech sharing / product launch / review)
- **Visual style**: `swiss` (default) or `magazine`
- **Embedded courseware files**: exact paths to any interactive `.html` courseware
- **Deliverable mode**: HTML stage (`dist/index.html`), single-file offline HTML (`--inline-courseware`), and/or companion `.pptx`

### Step 2 — Stage 1: Author Visual-First Slides (`references/stage1-visual-skeleton.md`)

Draft `slides.html` (`<section class="slide ...">`) and `notes.json`:
- Encode relationships and comparisons inside `<pre class="mermaid" aria-label="...">`, `<ve-flow>`, `<ve-bars>`, `<ve-waffle>`, `<ve-stack>`, inline `<svg>`, or `<table>`, wrapped in `<figure class="vsc-figure">` with a one-sentence `<figcaption>`.

### Step 3 — Stage 2: Build HTML Stage & Run Anti-Bloat Gate (`references/stage2-web-stage.md`, `references/stage2-courseware-embed.md`)

```bash
node "${SKILL_DIR}/scripts/build_deck.mjs" \
  --style swiss \
  --theme ikb \
  --title "Deck Title" \
  --slides path/to/slides.html \
  --notes path/to/notes.json \
  --out dist/index.html
```

- Add `--inline-courseware` to bundle self-contained courseware HTML via `srcdoc` into one file.
- `build_deck.mjs` compiles all Stage 1 diagrams offline, mounts courseware iframes with touch/wheel isolation, and enforces `lint_deck.mjs` strictly.

### Step 4 — Stage 3: Reconstruct Native Editable `.pptx` via `ppt-master` (`references/stage3-pptx-export.md`)

```bash
python3 "${SKILL_DIR}/scripts/export_pptx.py" dist/index.html dist/deck.pptx
```

- Pass `--engine ppt-master` to require `ppt-master` explicitly, or `--ppt-master-dir <path>` if installed elsewhere.

### Step 5 — Visual QA

```bash
bash "${SKILL_DIR}/scripts/preview_deck.sh" dist/index.html /tmp/vsc-preview 4
```

Inspect rendered slide PNGs when a headless browser is present, plus LibreOffice PDF/PNG renders of `dist/deck.pptx` when Stage 3 is produced.
