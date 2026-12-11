# Stage 1: Visual-First Skeleton (`visual-explainer` Layer)

Every slide begins as a visual claim, not a wall of prose.

## Core Principles

1. **Text is caption, not content.** Place system relationships, flows, comparisons, and numbers inside diagrams or compact data tags before writing prose sentences.
2. **One focal idea per slide.** A slide has one takeaway heading and one primary visual (or at most two balanced split panels).
3. **Minimum legibility floor.** Never emit tiny `< 12px` explanatory labels in HTML slides. Keep diagram node text ≥ 14–18px and body copy ≥ 18px.
4. **No decorative AI bloat.** Omit pointless eyebrow pills above headings, `01/02/03` badges on unordered items, and identical three-card prose walls.

## Supported Stage 1 Visual Primitives

`scripts/compile_diagrams.mjs` compiles all primitives offline with zero npm install:

| Primitive | Use Case | Example |
|---|---|---|
| `<pre class="mermaid" aria-label="...">` | Flowcharts, sequences, state machines | Compiled to responsive SVG via vendored Obsidian Pele |
| `<ve-flow>` | Architecture & process flows | `nodes` + directional `edges` |
| `<ve-bars>` | Ranked comparisons / bar metrics | Horizontal bar chart |
| `<ve-waffle>` | Proportions / percentages | 10×10 waffle grid |
| `<ve-stack>` | Part-to-whole stacked bars | Stacked horizontal breakdown |
| Inline `<svg viewBox="...">` | Custom math/concept schematics | Inherits `--paper`, `--ink`, `--accent` automatically |

Wrap any diagram inside `<figure class="vsc-figure"> ... <figcaption>One-sentence takeaway.</figcaption></figure>`.
