# Stage 2: HTML Presentation Stage (`guizang-ppt-skill` Layer)

Stage 2 wraps compiled slides in a self-contained horizontal swipe deck with presenter tools.

## Styles & Themes

| `--style` | Template | Built-in `data-theme` Options |
|---|---|---|
| `swiss` (default) | `assets/template-swiss.html` | `ikb` (Klein Blue), `lemon`, `lime`, `orange`, `mono` |
| `magazine` | `assets/template-magazine.html` | `ink-classic`, `indigo-porcelain`, `forest-ink`, `terracotta-warm` |

## Keyboard & Presenter Controls

- `←` / `→` / `Space` / `PageDown`: Slide navigation (or pipeline step advance)
- `ESC`: Thumbnail overview grid
- `B`: Low-power static mode (disables WebGL background & motion for smooth projection)
- `P`: Presenter mode (dual-screen audience sync, current/next preview, timer, laser pointer `L`, circle ink `C`, black/white screen `B`/`W`, freeze `F`)

## `SPEAKER_NOTES` Format (`--notes notes.json`)

```json
[
  {
    "id": "cover",
    "title": "Cover",
    "section": "Intro",
    "minutes": 1,
    "purpose": "Frame the core question",
    "talk": ["Key spoken cue 1", "Transition to diagram"],
    "transition": "Next slide shows the architecture."
  }
]
```
