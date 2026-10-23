// Static guard for merge damage the build can't see: every JSX component tag must be bound in its file, every named
// import from a local module must be exported by it (following `export *` / `export {…} from`), and `<NS.Name>` must
// exist in the namespace's module. Regex-based on purpose (no parser dependency); comments are stripped, strings are not,
// so a string containing `<Capitalised` would need rewording.
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

const SRC = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const ID = "[A-Za-z_$][\\w$]*";

/** Remove block comments and `//` comments that start a line or follow whitespace (so "https://" survives). */
export const stripComments = (src) => src.replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|[\s;{}()])\/\/.*$/gm, "$1");

/** Import statements: [{from, bindings: [{local, imported}]}]; imported is "default", "*" or the exported name. */
export function parseImports(src) {
  const out = [];
  for (const m of src.matchAll(/^\s*import\s+([\s\S]*?)\s+from\s+["']([^"']+)["']/gm)) {
    const [, clause, from] = m;
    const bindings = [];
    const ns = clause.match(new RegExp(`\\*\\s+as\\s+(${ID})`));
    if (ns) bindings.push({ local: ns[1], imported: "*" });
    const def = clause.match(new RegExp(`^(${ID})\\s*(,|$)`));
    if (def) bindings.push({ local: def[1], imported: "default" });
    const named = clause.match(/\{([\s\S]*)\}/);
    for (const part of named ? named[1].split(",") : []) {
      const [imported, local = imported] = part.trim().split(/\s+as\s+/);
      if (imported) bindings.push({ local, imported });
    }
    out.push({ from, bindings });
  }
  return out;
}

/** Component tags used in JSX: <Name …>, <Name/>, <NS.Member …>. Lowercase (DOM / `o.icon`) tags are skipped. */
export function jsxTags(src) {
  return [...src.matchAll(new RegExp(`<(${ID})((?:\\.${ID})*)(?=[\\s/>])`, "g"))]
    .filter((m) => /^[A-Z]/.test(m[1]))
    .map((m) => ({ base: m[1], member: m[2] ? m[2].slice(1).split(".")[0] : null }));
}

/** Names bound in the file outside imports: declarations, destructured names and aliases (`icon: Icon`). */
export function localBindings(src) {
  const names = new Set();
  for (const m of src.matchAll(new RegExp(`\\b(?:function|class|const|let|var)\\s+(${ID})`, "g"))) names.add(m[1]);
  for (const m of src.matchAll(new RegExp(`[{,]\\s*${ID}\\s*:\\s*(${ID})\\s*(?==|,|\\})`, "g"))) names.add(m[1]);
  for (const m of src.matchAll(/\b(?:const|let|var)\s*\{([^}]*)\}\s*=/g))
    for (const part of m[1].split(",")) names.add(part.split(/[:=]/).at(-1).trim() || part.trim());
  // Array destructuring in declarations and params: `const [Icon, tone] =`, `([Icon, text]) =>`.
  for (const m of src.matchAll(/\[([^[\]]*)\]\s*(?=[=)])/g))
    for (const part of m[1].split(",")) names.add(part.split("=")[0].trim());
  return names;
}

const exportCache = new Map();
/** Exported names of a local module file, following re-exports. */
export function exportsOf(file, read = (f) => readFileSync(f, "utf8")) {
  if (exportCache.has(file)) return exportCache.get(file);
  const names = new Set();
  exportCache.set(file, names);
  const src = stripComments(read(file));
  for (const m of src.matchAll(new RegExp(`\\bexport\\s+(?:async\\s+)?(?:function\\*?|class|const|let|var)\\s+(${ID})`, "g")))
    names.add(m[1]);
  if (/\bexport\s+default\b/.test(src)) names.add("default");
  for (const m of src.matchAll(/\bexport\s*\{([^}]*)\}/g))
    for (const part of m[1].split(",")) {
      const [, exported] = part.trim().split(/\s+as\s+/);
      const name = exported ?? part.trim();
      if (name) names.add(name);
    }
  for (const m of src.matchAll(/\bexport\s*\*\s*from\s*["']([^"']+)["']/g))
    for (const n of exportsOf(resolve(dirname(file), m[1]), read)) if (n !== "default") names.add(n);
  return names;
}

function sourceFiles(dir) {
  return readdirSync(dir, { withFileTypes: true }).flatMap((e) =>
    e.isDirectory() ? sourceFiles(join(dir, e.name)) : /\.jsx?$/.test(e.name) && !/\.test\.js$/.test(e.name) ? [join(dir, e.name)] : []
  );
}

/** Problems in one file: unbound component tags, missing named imports, missing namespace members. */
export function checkFile(file, read = (f) => readFileSync(f, "utf8")) {
  const src = stripComments(read(file));
  const problems = [];
  const imports = parseImports(src);
  const bound = localBindings(src);
  const ns = {};
  for (const { from, bindings } of imports) {
    const local = from.startsWith(".") && /\.jsx?$/.test(from) ? resolve(dirname(file), from) : null;
    for (const b of bindings) {
      bound.add(b.local);
      if (!local) continue;
      if (b.imported === "*") ns[b.local] = local;
      else if (!exportsOf(local, read).has(b.imported)) problems.push(`imports missing "${b.imported}" from ${from}`);
    }
  }
  if (file.endsWith(".jsx"))
    for (const { base, member } of jsxTags(src)) {
      if (!bound.has(base)) problems.push(`<${base}> is not imported or declared`);
      else if (member && ns[base] && !exportsOf(ns[base], read).has(member)) problems.push(`<${base}.${member}> is not exported`);
    }
  return [...new Set(problems)];
}

test("parses aliased, default, namespace and multi-line named imports", () => {
  const imps = parseImports(`import React, { useState as useS } from "react";\nimport * as I from "./icons.jsx";\nimport {\n  A,\n  B as C,\n} from "./kit.jsx";`);
  assert.deepEqual(imps.map((i) => i.bindings), [
    [{ local: "React", imported: "default" }, { local: "useS", imported: "useState" }],
    [{ local: "I", imported: "*" }],
    [{ local: "A", imported: "A" }, { local: "C", imported: "B" }],
  ]);
});

test("finds component tags: plain, self-closing and member; skips DOM tags, fragments and comparisons", () => {
  const tags = jsxTags(`<Card as="ol"><Stop/><I.Info className="x" /><div /><o.icon /><></>{a <b}</Card>`);
  assert.deepEqual(tags, [
    { base: "Card", member: null },
    { base: "Stop", member: null },
    { base: "I", member: "Info" },
  ]);
});

test("counts destructuring aliases and declarations as bindings", () => {
  const b = localBindings(`function Callout({ tone = "info", icon: Icon = I.Info, as: Tag = "div" }) {}\nconst { Foo, bar: Baz } = x;\nconst Local = 1;\nconst [Pair, tone] = JOURNEY[k];\nmeta.map(([Glyph, text]) => <Glyph />);`);
  for (const n of ["Callout", "Icon", "Tag", "Foo", "Baz", "Local", "Pair", "Glyph"]) assert.ok(b.has(n), n);
});

test("resolves exports through `export *` and aliased `export { … } from`", () => {
  const files = {
    [resolve("/m/kit.jsx")]: `export * from "./a.jsx";\nexport { X as Y, Z } from "./b.js";`,
    [resolve("/m/a.jsx")]: `export function Button() {}\nexport const cx = 1;\nexport default 1;`,
    [resolve("/m/b.js")]: `export const X = 1;\nexport const Z = 2;`,
    [resolve("/m/view.jsx")]: `import { Button, Y, Missing } from "./kit.jsx";\nimport * as K from "./a.jsx";\nconst V = () => <><Button /><Y/><K.cx /><K.Nope /><RouteItem /></>;`,
  };
  const read = (f) => files[f];
  const kit = exportsOf(resolve("/m/kit.jsx"), read);
  assert.deepEqual([...kit].sort(), ["Button", "Y", "Z", "cx"]); // `export *` never re-exports default
  assert.deepEqual(checkFile(resolve("/m/view.jsx"), read), [
    `imports missing "Missing" from ./kit.jsx`,
    "<K.Nope> is not exported",
    "<RouteItem> is not imported or declared",
  ]);
});

test("every source file's components and local imports resolve", () => {
  const problems = sourceFiles(SRC).flatMap((f) => checkFile(f).map((p) => `${f.slice(SRC.length + 1)}: ${p}`));
  assert.deepEqual(problems, []);
});
