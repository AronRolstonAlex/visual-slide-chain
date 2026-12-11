# Stage 3: Native Editable `.pptx` Export (`ppt-master` Layer)

`scripts/export_pptx.py` reconstructs the built HTML presentation as a native editable `.pptx` deck.

```bash
python3 "${SKILL_DIR}/scripts/export_pptx.py" dist/index.html dist/deck.pptx
```

## Engine Resolution (`--engine auto|ppt-master|builtin`)

1. **`ppt-master` (preferred in `auto`)**: Searches `$PPT_MASTER_DIR`, `/root/.dsh/skill-registry/third-party/ppt-master`, `~/.dsh/skill-registry/third-party/ppt-master`, and `~/.dsh/skills/ppt-master`.
   - Converts each slide to a `1280×720` `svg_quality_checker`-compliant SVG (`lang="zh-CN"`, `data-pptx-page-role`, `data-pptx-role="background"`, explicit `#RRGGBB` theme colors) and exports `notes/*.md`.
   - Runs `svg_quality_checker.py --quick-generate --canonical-authoring --stage final --json`.
   - Runs `svg_to_pptx.py --quick-generate --primary-language zh-CN --with-notes` to emit native editable DrawingML shapes, text boxes, transitions, and speaker notes.
   - Attaches clickable PowerPoint hyperlinks on any **Courseware Launch Card** (`data-courseware`) without flattening interactive HTML courseware.
2. **`builtin` fallback**: Uses pure `python-pptx` + `lxml` if `ppt-master` is not installed on the host.
