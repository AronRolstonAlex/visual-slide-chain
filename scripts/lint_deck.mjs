#!/usr/bin/env node
/**
 * Quality & Anti-Bloat Gate (visual-slide-chain):
 * Enforces "prefer frameworks/diagrams over dense small text" across every slide,
 * validates embedded courseware iframes, and checks speaker notes ID parity.
 */
import { existsSync, readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { find, hasClass, parseHtml, textOf, words } from "../assets/kit/html.mjs";

const SMALL_FONT_RE = /font-size\s*:\s*(\d+(?:\.\d+)?)\s*px/gi;

function countCharsNoSpace(s) {
  return s.replace(/\s+/g, "").length;
}

export function lintDeckHtml(html, { baseDir = process.cwd(), strict = false } = {}) {
  const doc = parseHtml(html);
  const slides = find(doc, (n) => n.name === "section" && hasClass(n, "slide"));
  const warnings = [];
  const errors = [];

  if (!slides.length) {
    errors.push("No <section class=\"slide\"> elements found.");
    return { ok: false, slides: 0, errors, warnings, stats: [] };
  }

  const stats = [];
  for (let i = 0; i < slides.length; i++) {
    const s = slides[i];
    const sid = s.attrs["data-slide-id"] || `slide-${i + 1}`;
    const isCourseware = "data-courseware" in s.attrs || hasClass(s, "courseware-embed");
    const hasVisual =
      find(s, (n) => ["svg", "img", "table", "iframe", "pre", "canvas"].includes(n.name)).length > 0 ||
      hasClass(s, "hero") ||
      hasClass(s, "quote") ||
      hasClass(s, "divider");

    const plain = textOf(s);
    const wordCount = words(plain);
    const charCount = countCharsNoSpace(plain);

    // Check inline tiny font sizes (< 12px) inside non-SVG HTML nodes
    const rawHtml = html; // light per-slide check via serialized text isn't needed for inline attributes
    const smallInline = [];
    for (const n of find(s, (n) => typeof n.attrs?.style === "string" && n.name !== "svg")) {
      let m;
      SMALL_FONT_RE.lastIndex = 0;
      while ((m = SMALL_FONT_RE.exec(n.attrs.style))) {
        if (parseFloat(m[1]) < 12) smallInline.push(`${n.name}:${m[1]}px`);
      }
    }
    if (smallInline.length) {
      warnings.push(`[${sid}] Tiny inline text (<12px): ${smallInline.join(", ")} — enlarge or move into diagram/notes.`);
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
      // Anti-bloat / Visual-first density checks
      if (charCount > 320 && !hasVisual) {
        const msg = `[${sid}] Dense prose without visual/diagram/table (${charCount} chars). Convert into a diagram, flow, or split slides.`;
        if (strict) errors.push(msg);
        else warnings.push(msg);
      } else if (charCount > 450 && !hasClass(s, "quote")) {
        warnings.push(`[${sid}] High text density (${charCount} chars / ${wordCount} words). Move speaker details to SPEAKER_NOTES.`);
      }

      // Diagram label sanity check
      for (const svg of find(s, (n) => n.name === "svg")) {
        if (svg.attrs["aria-hidden"] !== "true" && !svg.attrs["aria-label"] && !svg.attrs["aria-labelledby"]) {
          warnings.push(`[${sid}] Inline <svg> missing aria-label.`);
        }
      }
    }

    stats.push({ index: i + 1, id: sid, isCourseware, hasVisual, chars: charCount, words: wordCount });
  }

  // Verify SPEAKER_NOTES matches data-slide-id when SPEAKER_NOTES array is populated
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
  const strict = process.argv.includes("--strict");
  if (!input) {
    console.error("Usage: node lint_deck.mjs <deck.html> [--strict]");
    process.exit(2);
  }
  const abs = resolve(input);
  const res = lintDeckHtml(readFileSync(abs, "utf8"), { baseDir: dirname(abs), strict });
  console.log(`Deck Lint: ${res.slides} slides | ${res.errors.length} error(s) | ${res.warnings.length} warning(s)`);
  for (const st of res.stats) {
    console.log(`  #${st.index} [${st.id}] chars=${st.chars} visual=${st.hasVisual} courseware=${st.isCourseware}`);
  }
  for (const w of res.warnings) console.warn(`  ⚠ ${w}`);
  for (const e of res.errors) console.error(`  ✗ ${e}`);
  if (!res.ok) process.exit(1);
}
