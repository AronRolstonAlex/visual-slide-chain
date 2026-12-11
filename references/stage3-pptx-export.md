# Stage 3: Native Editable `.pptx` Export (`ppt-master` Layer)

When a companion PowerPoint/WPS/Seewo `.pptx` file is needed alongside the HTML deck, run:

```bash
python3 "${SKILL_DIR}/scripts/export_pptx.py" dist/index.html dist/deck.pptx
```

## Conversion Mapping

| HTML Slide Content | PPTX Output |
|---|---|
| `<h1>` / `<h2>`, `<p>`, `<ul>/<li>` | Native editable PowerPoint text boxes (themed colors) |
| `<table>` | Native PowerPoint `Table` shape |
| Inline `<svg>` (`rect`, `circle`, `ellipse`, `line`, `polyline`, `polygon`, `text`) | Native DrawingML shapes + editable text boxes (`var(--...)` tokens resolved) |
| `data-courseware` interactive slide | **Courseware Launch Card** with clickable hyperlink to `./courseware/<file>.html` (never flattens interactive courseware) |
| `SPEAKER_NOTES` | Slide speaker notes (`notes_slide`) |

## Optional Handoff to Full `ppt-master`

If your workflow requires complex DrawingML boolean shape merges, custom OOXML animations, or `edge-tts` audio narration, install an unmodified copy of `hugohe3/ppt-master` separately and pass extracted SVG assets to its `scripts/svg_to_pptx.py` workflow.
