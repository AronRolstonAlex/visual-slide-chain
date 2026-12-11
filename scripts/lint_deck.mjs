#!/usr/bin/env node
/**
 * Quality & Anti-Bloat Gate (visual-slide-chain v1.1.0):
 * Enforces "prefer frameworks/diagrams over dense small text" STRICTLY by default:
 *   - Non-visual slides with > 180 body chars -> ERROR (draw a diagram/table or split)
 *   - Even visual slides with > 260 non-diagram chars -> ERROR (move prose to SPEAKER_NOTES)
 *   - > 5 list items on one slide -> ERROR
 *   - Non-SVG body inline font-size < 14px -> ERROR (no tiny explanatory text)
 *   - Courseware slides must carry valid <iframe> without broken src
 * Pass --no-strict to downgrade density errors to warnings.
 */
import { existsSync, readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { find, hasClass, parseHtml, textOf, words } from "../assets/kit/html.mjs";

const SMALL_FONT_RE = /font-size\s*:\s*(\d+(?:\.\d+)?)\s*px/gi;

function countCharsNoSpace(s) {
  return s.replace(/\s+/g, "").length;
}

function nonDiagramText(slideNode) {
  // Sum text outside <svg> and <figcaption> so rich diagram labels aren't penalized as prose bloat
  const skip = new Set(["svg", "style", "script"]);
  let acc = "";
  function walk(n) {
    if (!n) return;
    if (typeof n.text === "string") {
      acc += n.text + " ";
      return;
    }
    if (skip.has(n.name)) return;
    if (Array.isArray(n.children)) {
      for (const ch of n.children) walk(ch);
    }
  }
  walk(slideNode);
  return acc;
}

export function lintDeckHtml(html, { baseDir = process.cwd(), strict = true } = {}) {
  const doc = parseHtml(html);
  const slides = find(doc, (n) => n.name === "section" && hasClass(n, "slide"));
  const warnings = [];
  const errors = [];
  const pushViolation = (msg) => (strict ? errors.push(msg) : warnings.push(msg));

  if (!slides.length) {
    errors.push("No <section class=\"slide\"> elements found.");
    return { ok: false, slides: 0, errors, warnings, stats: [] };
  }

  const stats = [];
  for (let i = 0; i < slides.length; i++) {
    const s = slides[i];
    const sid = s.attrs["data-slide-id"] || `slide-${i + 1}`;
    const isCourseware = "data-courseware" in s.attrs || hasClass(s, "courseware-embed");
    const isCoverOrDivider = hasClass(s, "hero") || hasClass(s, "quote") || hasClass(s, "divider");
    const hasVisual =
      find(s, (n) => ["svg", "img", "table", "iframe", "pre", "canvas"].includes(n.name)).length > 0 ||
      isCoverOrDivider;

    const proseOnly = nonDiagramText(s);
    const wordCount = words(proseOnly);
    const charCount = countCharsNoSpace(proseOnly);
    const listItems = find(s, (n) => n.name === "li").length;

    // Tiny inline font sizes (< 14px) on body content (exclude SVG, chrome-min, cw-bar, t-meta)
    const smallInline = [];
    for (const n of find(s, (n) => typeof n.attrs?.style === "string" && n.name !== "svg")) {
      if (hasClass(n, "t-meta") || hasClass(n, "chrome-min") || hasClass(n, "cw-btn") || hasClass(n, "cw-badge")) continue;
      let m;
      SMALL_FONT_RE.lastIndex = 0;
      while ((m = SMALL_FONT_RE.exec(n.attrs.style))) {
        if (parseFloat(m[1]) < 14) smallInline.push(`${n.name}:${m[1]}px`);
      }
    }
    if (smallInline.length) {
      pushViolation(`[${sid}] Tiny inline text (<14px): ${smallInline.join(", ")} — enlarge text or encode inside a diagram.`);
    }

    if (isCourseware) {
      const iframes = find(s, (n) => n.name === "iframe");
      if (!iframes.length) {
        errors.push(`[${sid}] Courseware slide missing <iframe>.`);
      } else {
        const src = iframes[0].attrs.src;
        const hasSrcdoc = "srcdoc" in iframes[0].attrs && iframes[0].attrs.srcdoc.length > 20;
        if (!hasSrcdoc && (!src || (!src.startsWith("http") && !existsSync(resolve(baseDir, src))))) {
          errors.push(`[${sid}] Embedded courseware src not found: ${src || "(empty)"}`);
        }
      }
    } else {
      if (!hasVisual && charCount > 180) {
        pushViolation(
          `[${sid}] Anti-bloat block: non-visual slide has ${charCount} chars (>180). Replace prose with an SVG diagram, table, or split slides.`
        );
      } else if (!isCoverOrDivider && charCount > 260) {
        pushViolation(
          `[${sid}] Anti-bloat block: slide prose exceeds 260 chars (${charCount} chars outside SVG). Move spoken details into SPEAKER_NOTES.`
        );
      }

      if (listItems > 5) {
        pushViolation(`[${sid}] Anti-bloat block: ${listItems} bullet items (>5). Convert to a diagram or split slides.`);
      }

      for (const svg of find(s, (n) => n.name === "svg")) {
        if (svg.attrs["aria-hidden"] !== "true" && !svg.attrs["aria-label"] && !svg.attrs["aria-labelledby"]) {
          warnings.push(`[${sid}] Inline <svg> missing aria-label.`);
        }
      }
    }

    stats.push({ index: i + 1, id: sid, isCourseware, hasVisual, chars: charCount, words: wordCount, listItems });
  }

  const notesMatch = html.match(/const\s+SPEAKER_NOTES\s*=\s*(\[[\s\S]*?\]);/);
  if (notesMatch && !notesMatch[1].includes("/*")) {
    for (const s of slides) {
      const sid = s.attrs["data-slide-id"];
      if (sid && !notesMatch[1].includes(sid)) {
        warnings.push(`[${sid}] Slide id missing from SPEAKER_NOTES.`);
      }
    }
  }

  return { ok: errors.length === 0, slides: slides.length, errors, warnings, stats };
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const input = process.argv[2];
  const strict = !process.argv.includes("--no-strict");
  if (!input) {
    console.error("Usage: node lint_deck.mjs <deck.html> [--no-strict]");
    process.exit(2);
  }
  const abs = resolve(input);
  const res = lintDeckHtml(readFileSync(abs, "utf8"), { baseDir: dirname(abs), strict });
  console.log(`Deck Lint (${strict ? "strict" : "relaxed"}): ${res.slides} slides | ${res.errors.length} error(s) | ${res.warnings.length} warning(s)`);
  for (const st of res.stats) {
    console.log(`  #${st.index} [${st.id}] chars=${st.chars} bullets=${st.listItems} visual=${st.hasVisual} cw=${st.isCourseware}`);
  }
  for (const w of res.warnings) console.warn(`  ⚠ ${w}`);
  for (const e of res.errors) console.error(`  ✗ ${e}`);
  if (!res.ok) process.exit(1);
}
