# Third-Party Notices and Attribution

`visual-slide-chain` is distributed under the **GNU Affero General Public License v3.0 (AGPL-3.0)** (see [LICENSE](./LICENSE)), in full compliance with the copyleft terms of its included AGPL-3.0 components and the permissive licenses of its MIT components.

We gratefully acknowledge the authors and maintainers of the following open-source projects whose code, design systems, and architectural methodologies make this chained presentation workflow possible:

---

## 1. `visual-explainer` — Stage 1 Diagram & Figure-First Engine

- **Repository**: https://github.com/nicobailon/visual-explainer
- **Author / Copyright**: Copyright (c) 2025 Nico Bailon
- **License**: MIT License
- **Used Components**:
  - `assets/kit/` (`render.mjs`, `flow.mjs`, `tags.mjs`, `html.mjs`, `machine.mjs`, `mermaid.css`, `defs.svg`, `kit.css`, `kit.js`, `ask.*`, `reply.js`) and `assets/plan/render.mjs`
  - Core figure-first principles (*"text is caption, not content"*, per-slide density budgets, `<ve-flow>` / `<ve-bars>` / `<ve-waffle>` / `<ve-stack>` visual primitives)
- **Bundled Dependency inside `assets/kit/vendor/`**:
  - **Pele** (Obsidian Mermaid-to-SVG renderer): Copyright (c) Obsidian, MIT License — full license preserved at [`assets/kit/vendor/PELE-LICENSE`](./assets/kit/vendor/PELE-LICENSE).

---

## 2. `guizang-ppt-skill` — Stage 2 HTML Presentation Stage & Presenter Runtime

- **Repository**: https://github.com/op7418/guizang-ppt-skill
- **Author / Provenance**: Created and maintained by 歸藏 (`op7418`)
- **License**: GNU Affero General Public License v3.0 (AGPL-3.0)
- **Used & Adapted Components**:
  - `assets/template-magazine.html` (adapted from `assets/template.html`): Magazine × E-Ink design tokens, WebGL fluid/contour canvas, overview grid, low-power mode, presenter view & dual-window audience sync, laser pointer, and annotation runtime
  - `assets/template-swiss.html` (adapted from `assets/template-swiss.html`): Swiss International Style design tokens (IKB / Lemon / Lime / Safety Orange), grid/dot matrix canvas, and presenter runtime
  - `assets/motion.min.js`: Local Motion One (`motion@11.11.17`) runtime bundle
- **Extensions Added by `visual-slide-chain`**:
  - Visual-Explainer SVG/Mermaid theme-token CSS bridge (`.ve-mermaid`, `.ve-flow`, `.ve-chart`)
  - Native interactive courseware embedding (`data-layout="courseware-embed"` / `.courseware-stage` iframe event isolation, fullscreen toggle, page-lock switch, and offline `srcdoc` inlining)

---

## 3. `ppt-master` — Stage 3 Native `.pptx` Architectural Inspiration & Optional Bridge

- **Repository**: https://github.com/hugohe3/ppt-master
- **Author / Copyright**: Copyright (c) 2025-2026 Hugo He
- **License**: MIT License
- **Relationship & Attribution**:
  - `visual-slide-chain` credits `ppt-master` for pioneering the SVG-to-DrawingML native `.pptx` architecture, structured deck planning discipline, and slide-by-slide visual verification workflow.
  - Because `ppt-master` enforces an unmodified distribution check (`attribution_guard.py`) on its internal script tree, `visual-slide-chain` **does not** copy or alter `ppt-master`'s guarded scripts. Instead, `scripts/export_pptx.py` provides a clean, standalone `python-pptx` + `lxml` + `Pillow` SVG/HTML-to-DrawingML exporter, and documents optional handoff to an unmodified user-installed copy of `hugohe3/ppt-master` when advanced DrawingML boolean merges, animations, or TTS narration are needed.

---

## 4. Other Open-Source Runtime Libraries Referenced by HTML Templates

- **Motion One** (`motion.min.js`): MIT License (bundled locally under `assets/motion.min.js`, with jsDelivr CDN fallback).
- **Lucide Icons** (optional CDN script in HTML templates): ISC License (https://lucide.dev).
- **Google Fonts** (optional webfont stylesheet with local system-font fallback stacks): OFL / Apache-2.0.
