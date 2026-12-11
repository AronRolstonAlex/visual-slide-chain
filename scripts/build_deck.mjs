#!/usr/bin/env node
/**
 * Stage 2 (guizang-ppt-skill stage + courseware embedder + Stage 1 compiler):
 * Assembles slides HTML fragment + optional SPEAKER_NOTES JSON into a complete
 * Magazine or Swiss presentation HTML, compiles inline Mermaid/ve-* diagrams,
 * embeds interactive HTML courseware directly (relative copy or single-file srcdoc),
 * copies motion.min.js for offline animation, and runs lint_deck.
 */
import { copyFileSync, existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { basename, dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { compileDiagramMarkup } from "./compile_diagrams.mjs";
import { lintDeckHtml } from "./lint_deck.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const SKILL_ROOT = resolve(here, "..");

function parseArgs(argv) {
  const opts = {
    style: "swiss",
    theme: "",
    title: "Visual Slide Chain Deck",
    slides: "",
    notes: "",
    out: "",
    inlineCourseware: false,
    strict: true,
  };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === "--style") opts.style = argv[++i];
    else if (a === "--theme") opts.theme = argv[++i];
    else if (a === "--title") opts.title = argv[++i];
    else if (a === "--slides") opts.slides = argv[++i];
    else if (a === "--notes") opts.notes = argv[++i];
    else if (a === "--out") opts.out = argv[++i];
    else if (a === "--inline-courseware") opts.inlineCourseware = true;
    else if (a === "--strict") opts.strict = true;
    else if (a === "--no-strict") opts.strict = false;
  }
  return opts;
}

function escapeAttr(str) {
  return str
    .replace(/&/g, "&amp;")
    .replace(/"/g, "&quot;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

function processCoursewareEmbeds(html, { sourceDir, outDir, inlineCourseware }) {
  const cwRegex = /<section\b([^>]*\bdata-courseware="([^"]+)"[^>]*)>([\s\S]*?)<\/section>/gi;
  let embeddedCount = 0;
  const outHtml = html.replace(cwRegex, (full, attrs, rawPath, inner) => {
    embeddedCount++;
    const absCw = resolve(sourceDir, rawPath);
    if (!existsSync(absCw)) {
      throw new Error(`Courseware file not found: ${absCw} (referenced by data-courseware="${rawPath}")`);
    }
    const fileName = basename(absCw);
    const relTarget = `./courseware/${fileName}`;
    const cwOutDir = join(outDir, "courseware");
    mkdirSync(cwOutDir, { recursive: true });
    copyFileSync(absCw, join(cwOutDir, fileName));

    let iframeAttr = `src="${relTarget}"`;
    if (inlineCourseware) {
      const cwHtml = readFileSync(absCw, "utf8");
      iframeAttr = `srcdoc="${escapeAttr(cwHtml)}" data-cw-rel="${relTarget}"`;
    }

    let updatedInner = inner;
    if (/<iframe\b[^>]*class="[^"]*\bcw-iframe\b/i.test(updatedInner)) {
      updatedInner = updatedInner.replace(
        /<iframe\b([^>]*)>/i,
        `<iframe class="cw-iframe" ${iframeAttr} sandbox="allow-scripts allow-same-origin allow-forms allow-modals allow-popups" allowfullscreen loading="lazy">`
      );
    } else {
      const titleMatch = inner.match(/<h[1-3][^>]*>([\s\S]*?)<\/h[1-3]>/i);
      const titleText = titleMatch ? titleMatch[1].replace(/<[^>]+>/g, "").trim() : fileName;
      updatedInner = `
  <div class="canvas-card">
    <div class="cw-bar">
      <div class="cw-meta">
        <span class="cw-badge">互动课件 · 直接内嵌</span>
        <h2 class="cw-title">${titleText}</h2>
      </div>
      <div class="cw-actions">
        <button class="cw-btn" type="button" data-cw-lock aria-pressed="true">防误触: 已锁翻页</button>
        <button class="cw-btn" type="button" data-cw-fullscreen>全屏互动</button>
        <a class="cw-btn" href="${relTarget}" target="_blank" rel="noopener">新窗口</a>
      </div>
    </div>
    <div class="cw-frame-wrap">
      <iframe class="cw-iframe" ${iframeAttr} sandbox="allow-scripts allow-same-origin allow-forms allow-modals allow-popups" allowfullscreen loading="lazy"></iframe>
    </div>
  </div>`;
    }
    updatedInner = updatedInner.replace(/href="__CW_HREF__"/g, `href="${relTarget}"`);
    const updatedAttrs = /\bclass="/i.test(attrs)
      ? attrs.replace(/\bclass="([^"]*)"/i, (m, c) => (c.includes("courseware-embed") ? m : `class="${c} courseware-embed"`))
      : `${attrs} class="slide courseware-embed"`;
    return `<section${updatedAttrs} data-cw-locked="true">${updatedInner}\n</section>`;
  });
  return { html: outHtml, embeddedCount };
}

function main() {
  const opts = parseArgs(process.argv.slice(2));
  if (!opts.slides || !opts.out) {
    console.error(
      "Usage: node build_deck.mjs --slides <slides.html> --out <dist/index.html> [--style magazine|swiss] [--theme <name>] [--title <str>] [--notes <notes.json>] [--inline-courseware] [--strict]"
    );
    process.exit(2);
  }

  const tplName = opts.style === "magazine" ? "template-magazine.html" : "template-swiss.html";
  const tplPath = join(SKILL_ROOT, "assets", tplName);
  let tpl = readFileSync(tplPath, "utf8");

  const slidesAbs = resolve(opts.slides);
  const outAbs = resolve(opts.out);
  const outDir = dirname(outAbs);
  mkdirSync(outDir, { recursive: true });
  mkdirSync(join(outDir, "assets"), { recursive: true });
  copyFileSync(join(SKILL_ROOT, "assets/motion.min.js"), join(outDir, "assets/motion.min.js"));

  let slidesHtml = readFileSync(slidesAbs, "utf8");
  const cwRes = processCoursewareEmbeds(slidesHtml, {
    sourceDir: dirname(slidesAbs),
    outDir,
    inlineCourseware: opts.inlineCourseware,
  });
  slidesHtml = cwRes.html;

  // Replace title & theme
  tpl = tpl.replace(/<title>[\s\S]*?<\/title>/i, `<title>${opts.title}</title>`);
  if (opts.theme) {
    tpl = tpl.replace(/\bdata-theme="[^"]*"/, `data-theme="${opts.theme}"`);
  }

  // Insert slides into template
  if (tpl.includes("<!-- SLIDES_HERE -->")) {
    tpl = tpl.replace("<!-- SLIDES_HERE -->", slidesHtml);
  } else {
    tpl = tpl.replace(/<!-- SLIDES_HERE[\s\S]*?-->/, slidesHtml);
  }

  // Replace SPEAKER_NOTES if provided
  if (opts.notes) {
    const notesJson = readFileSync(resolve(opts.notes), "utf8").trim();
    tpl = tpl.replace(/const\s+SPEAKER_NOTES\s*=\s*\[[\s\S]*?\];/, `const SPEAKER_NOTES = ${notesJson};`);
  }

  // Stage 1: compile diagrams (<pre class="mermaid">, <ve-flow>, etc.)
  const compiled = compileDiagramMarkup(tpl, { root: dirname(slidesAbs) });
  for (const w of compiled.warnings) console.warn(`  ⚠ ${w}`);
  if (compiled.errors.length) {
    for (const e of compiled.errors) console.error(`  ✗ ${e}`);
    process.exit(1);
  }

  writeFileSync(outAbs, compiled.html, "utf8");

  // Lint built deck
  const lint = lintDeckHtml(compiled.html, { baseDir: outDir, strict: opts.strict });
  for (const w of lint.warnings) console.warn(`  ⚠ ${w}`);
  if (!lint.ok) {
    for (const e of lint.errors) console.error(`  ✗ ${e}`);
    process.exit(1);
  }

  console.log(
    `✓ Built ${outAbs} | style=${opts.style} slides=${lint.slides} diagrams=${compiled.compiledCount} courseware=${cwRes.embeddedCount}`
  );
}

main();
