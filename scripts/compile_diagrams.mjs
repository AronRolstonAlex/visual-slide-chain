#!/usr/bin/env node
/**
 * Stage 1 (visual-explainer engine):
 * Compiles <pre class="mermaid">, <ve-flow>, <ve-bars>, <ve-waffle>, and <ve-stack>
 * blocks inside an HTML slide fragment or full HTML file into self-contained inline SVGs
 * using the vendored visual-explainer kit + Pele Mermaid renderer (zero external deps).
 */
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { decode, esc, find, hasClass, inner, parseHtml, serialize } from "../assets/kit/html.mjs";
import { expandFlow } from "../assets/kit/flow.mjs";
import { TAGS } from "../assets/kit/tags.mjs";
import { PeleError, render as drawMermaid } from "../assets/kit/vendor/pele.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const DEFS_SVG = readFileSync(join(here, "../assets/kit/defs.svg"), "utf8");
const MERMAID_CSS = readFileSync(join(here, "../assets/kit/mermaid.css"), "utf8");

export function compileDiagramMarkup(html, { root = process.cwd() } = {}) {
  const doc = parseHtml(html);
  const errors = [];
  const warnings = [];
  const lineOf = (pos) => html.slice(0, pos).split("\n").length;
  const where = (n) => `line ${lineOf(n.pos)}`;

  const tags = find(doc, (n) => Object.hasOwn(TAGS, n.name) || n.name === "ve-flow");
  const mermaids = find(doc, (n) => n.name === "pre" && hasClass(n, "mermaid"));

  const ref = (pos, tag) => `${where({ pos })} (${tag})`;
  for (const t of tags) {
    if (t.name === "ve-flow") {
      t.html = expandFlow(t, { errors, warnings, where, ref, page: true, root, models: true });
    } else {
      t.html = TAGS[t.name](t, { errors, warnings, where });
    }
  }

  for (const t of tags.filter((x) => x.auto)) {
    mermaids.push({
      name: "ve-flow",
      attrs: { "aria-label": t.attrs.label || "Architecture flow diagram" },
      pos: t.pos,
      children: [{ text: t.auto.mermaid }],
      flow: t,
    });
  }

  for (const [i, pre] of mermaids.entries()) {
    const label = pre.attrs["aria-label"] || "Diagram";
    let wide;
    let narrow;
    try {
      const text = decode(inner(pre));
      const draw = (maxWidth, idPrefix) => {
        for (let fontSize = 15; ; fontSize++) {
          const r = drawMermaid(text, { fontSize, maxWidth, idPrefix });
          const sizes = [...r.svg.matchAll(/font-size(?:="|:\s*)([\d.]+)/g)].map((m) => +m[1]);
          const minSize = sizes.length ? Math.min(...sizes) : fontSize;
          if (fontSize >= 24 || minSize >= 14) return r;
        }
      };
      wide = draw(980, `vsc-m${i}w`);
      narrow = draw(360, `vsc-m${i}n`);
    } catch (e) {
      if (!(e instanceof PeleError)) throw e;
      errors.push(`${where(pre)}: Mermaid compile error: ${e.message.replace(/\s*\n\s*/g, " ")}`);
      continue;
    }
    const both = narrow.width < wide.width;
    const svg = (r, cls) =>
      r.svg
        .replace(' role="graphics-document document"', ` role="img" aria-label="${esc(label)}"`)
        .replace('class="pele ', `class="pele${cls} `)
        .replace('style="', `style="min-width:${Math.min(r.width, 960)}px;`);
    pre.html = `<div class="ve-mermaid"${pre.attrs.id ? ` id="${esc(pre.attrs.id)}"` : ""}>${svg(wide, both ? " is-wide" : "")}${both ? svg(narrow, " is-narrow") : ""}</div>`;
    if (pre.flow) pre.flow.html = `<div class="frame">${pre.html}</div>`;
  }

  let out = serialize(doc);
  if ((tags.length || mermaids.length) && !out.includes("ve-dot-grid") && out.includes("<body")) {
    out = out.replace(/<body([^>]*)>/i, `<body$1>\n${DEFS_SVG}`);
  }
  if (mermaids.length && !out.includes(".pele-node") && out.includes("</head>")) {
    out = out.replace("</head>", `<style data-vsc-mermaid>\n${MERMAID_CSS}\n</style>\n</head>`);
  }
  return { html: out, errors, warnings, compiledCount: tags.length + mermaids.length };
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const input = process.argv[2];
  const output = process.argv[3] || input;
  if (!input) {
    console.error("Usage: node compile_diagrams.mjs <input.html> [output.html]");
    process.exit(2);
  }
  const src = readFileSync(input, "utf8");
  const res = compileDiagramMarkup(src);
  for (const w of res.warnings) console.warn(`  ⚠ ${w}`);
  for (const e of res.errors) console.error(`  ✗ ${e}`);
  if (res.errors.length) process.exit(1);
  writeFileSync(output, res.html, "utf8");
  console.log(`✓ Compiled ${res.compiledCount} diagram block(s) -> ${resolve(output)}`);
}
