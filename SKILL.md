---
name: visual-slide-chain
description: "Chained presentation builder fusing visual-explainer (Stage 1 figure-first diagrams, zero small-text bloat), guizang-ppt-skill (Stage 2 Magazine/Swiss HTML stage with direct interactive HTML courseware iframe embedding without PPT conversion), and native editable .pptx export (Stage 3). Triggers on chained PPT, 链式PPT, 内嵌课件PPT, 互动课件演示, visual-slide-chain, or requests to turn topics/diagrams/courseware into a visual-first deck."
license: AGPL-3.0
metadata:
  author: AronRolstonAlex
  version: "1.0.0"
---

# Visual Slide Chain

Chained 3-stage presentation workflow that eliminates dense small-text walls, builds an interactive HTML stage (with direct courseware embedding), and optionally exports native editable `.pptx`.

## Core Pipeline

```text
Stage 1 (visual-explainer)       -> Stage 2 (guizang HTML stage + courseware) -> Stage 3 (native .pptx)
Skeleton, <ve-flow>/Mermaid/SVG     Magazine or Swiss HTML deck + presenter       Editable DrawingML shapes
"Text is caption, not content"      Courseware stays HTML via <iframe> embed      Courseware -> launch card
```

## Hard Rules

1. **Figures lead, words label (Stage 1):** Never fill slides with prose paragraphs or tiny `< 12px` decorative captions/eyebrows. Encode facts inside SVG diagrams, `<ve-flow>`, `<ve-bars>`, or compact comparison tables; keep body bullets ≤ 5 per slide and text concise.
2. **Never convert embedded interactive courseware to PPT:** Whenever a slide includes an interactive HTML courseware (e.g., GeoGebra/Canvas/math exploration HTML), mount it with `data-courseware="<path-to-courseware.html>"` in Stage 2. Do **not** flatten or rewrite it into PPT shapes.
3. **Verify before delivery:** Every deck must pass `scripts/lint_deck.mjs` (and headless preview via `scripts/preview_deck.sh` when a browser is present).

## Workflow

### Step 1 — Clarify Scope & Courseware Assets

Confirm only missing parameters:
- **Topic & audience** (teaching / tech sharing / product launch / review)
- **Visual style**: `swiss` (default, crisp grid + IKB/Lemon/Lime/Orange) or `magazine` (editorial serif + warm ink)
- **Embedded courseware files**: exact paths to any interactive `.html` courseware to embed directly
- **Deliverable mode**: HTML stage only, single-file offline HTML (`--inline-courseware`), or HTML + companion `.pptx`

### Step 2 — Stage 1: Visual-First Skeleton (`references/stage1-visual-skeleton.md`)

Draft `slides.html` as `<section class="slide ...">` blocks and optional `notes.json`:
- Replace multi-paragraph explanations with `<figure class="vsc-figure">` containing `<pre class="mermaid" aria-label="...">`, `<ve-flow>`, `<ve-bars>`, `<ve-waffle>`, `<ve-stack>`, or hand-authored SVG + a single-line `<figcaption>` takeaway.
- Keep `data-slide-id` unique per slide and synced with `SPEAKER_NOTES` in `notes.json`.

### Step 3 — Stage 2: Build HTML Stage & Embed Courseware (`references/stage2-web-stage.md`, `references/stage2-courseware-embed.md`)

Run from the skill base directory (`SKILL_DIR`):

```bash
node "${SKILL_DIR}/scripts/build_deck.mjs" \
  --style swiss \
  --theme ikb \
  --title "Deck Title" \
  --slides path/to/slides.html \
  --notes path/to/notes.json \
  --out dist/index.html
```

- Add `--inline-courseware` to inline courseware HTML via `srcdoc` into a single portable HTML file (omit to keep `./courseware/*.html` alongside `dist/index.html`).
- `build_deck.mjs` automatically compiles all Stage 1 diagrams offline via `scripts/compile_diagrams.mjs`, copies `assets/motion.min.js`, isolates iframe wheel/touch events on courseware slides, and runs `scripts/lint_deck.mjs`.

### Step 4 — Stage 3 (Optional): Export Companion Editable `.pptx` (`references/stage3-pptx-export.md`)

```bash
python3 "${SKILL_DIR}/scripts/export_pptx.py" dist/index.html dist/deck.pptx
```

- Regular slides and inline SVGs export as native editable PowerPoint text boxes, tables, and DrawingML shapes.
- Courseware slides (`data-courseware`) export as clickable **Courseware Launch Cards** linking to `./courseware/...` without destroying courseware interactivity.

### Step 5 — Visual QA

```bash
bash "${SKILL_DIR}/scripts/preview_deck.sh" dist/index.html /tmp/vsc-preview 4
```

Inspect rendered slide PNGs when a headless browser is available; otherwise verify `lint_deck.mjs` and `export_pptx.py` outputs and report visual check scope accurately.
