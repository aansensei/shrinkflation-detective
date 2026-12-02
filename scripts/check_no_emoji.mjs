#!/usr/bin/env node
// Scans repository text files for emoji and pictographic Unicode code points.

import { readdirSync, readFileSync, statSync } from "node:fs";
import { extname, join, resolve } from "node:path";

const ROOT = resolve(process.cwd());
const TARGETS = ["apps", "services", "docs", "brand", "README.md", "CLAUDE.md"];
const SKIP_DIRS = new Set(["node_modules", ".next", "__pycache__", ".git", "dist", "build"]);
const TEXT_EXTS = new Set([
  ".ts", ".tsx", ".js", ".mjs", ".cjs", ".jsx",
  ".py", ".md", ".json", ".yml", ".yaml", ".sql", ".cql",
  ".css", ".html", ".svg", ".xml", ".webmanifest", ".sh", ".ps1",
]);

// Covers Emoticons, Pictographs, Transport, Symbols, Dingbats, Variation Selector-16.
const FORBIDDEN_RE = /[\u{1F000}-\u{1FAFF}\u{2600}-\u{27BF}\u{FE0F}]/gu;

function walk(entryPath, files) {
  let stats;
  try {
    stats = statSync(entryPath);
  } catch {
    return;
  }
  if (stats.isFile()) {
    const ext = extname(entryPath).toLowerCase();
    if (TEXT_EXTS.has(ext) || entryPath.endsWith("README.md") || entryPath.endsWith("CLAUDE.md")) {
      files.push(entryPath);
    }
    return;
  }
  if (stats.isDirectory()) {
    for (const name of readdirSync(entryPath)) {
      if (SKIP_DIRS.has(name)) continue;
      walk(join(entryPath, name), files);
    }
  }
}

const files = [];
for (const target of TARGETS) {
  walk(join(ROOT, target), files);
}

const violations = [];
for (const filePath of files) {
  const content = readFileSync(filePath, "utf8");
  const lines = content.split(/\r?\n/);
  for (let i = 0; i < lines.length; i += 1) {
    const matches = lines[i].match(FORBIDDEN_RE);
    if (matches) {
      const codes = matches.map((ch) => `U+${ch.codePointAt(0).toString(16).toUpperCase()}`);
      violations.push({ file: filePath.slice(ROOT.length + 1), line: i + 1, codes });
    }
  }
}

if (violations.length > 0) {
  console.error(`Emoji check failed with ${violations.length} violation(s):`);
  for (const v of violations) {
    console.error(`  ${v.file}:${v.line} -> ${v.codes.join(", ")}`);
  }
  process.exit(1);
}

console.log(`Emoji check passed across ${files.length} files.`);
