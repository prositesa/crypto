import { build } from "esbuild";
import { createHash } from "node:crypto";
import { readFile, readdir, mkdir, writeFile, unlink } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.dirname(fileURLToPath(import.meta.url));
const outputRoot = path.join(root, "dist");
const digest = bytes => createHash("sha256").update(bytes).digest("hex");
const relative = file => path.relative(root, file).split(path.sep).join("/");
const publicPath = file => path.relative(outputRoot, file).split(path.sep).join("/");
const catalogTarget = path.resolve(root, "../../src/trader_dash/portal_bundle.py");
const refused = detail => { throw new Error(`PORTAL_BUILD_REFUSED: ${detail}`); };
const fontOutput = /^fonts\/[a-z][a-z0-9-]{0,63}-([0-9a-f]{64})\.(?:ttf|woff2)$/;
function inside(name) {
  if (!/^(?:assets\/[A-Za-z0-9_.-]+\.(?:js|css)|fonts\/[a-z][a-z0-9-]{0,63}-[0-9a-f]{64}\.(?:ttf|woff2)|licenses\/[A-Za-z0-9_.-]+|index\.html|THIRD-PARTY-NOTICES\.txt)$/.test(name)) refused("unexpected output name");
  const resolved = path.resolve(outputRoot, name);
  if (!resolved.startsWith(outputRoot + path.sep)) refused("output escaped directory");
  return resolved;
}
async function tree(directory) {
  const entries = await readdir(directory, { withFileTypes: true });
  const result = [];
  for (const entry of entries) {
    if (entry.isSymbolicLink()) refused("symbolic source path");
    const location = path.join(directory, entry.name);
    if (entry.isDirectory()) result.push(...await tree(location));
    else if (entry.isFile()) result.push(location);
    else refused("special source path");
  }
  return result.sort();
}
const sourceFiles = await tree(path.join(root, "src"));
const publicFiles = await tree(path.join(root, "public"));
for (const file of sourceFiles) {
  const source = await readFile(file, "utf8");
  if (/\b(?:dangerouslySetInnerHTML|innerHTML|outerHTML|insertAdjacentHTML)\b|\bdocument\.write\b|\beval\s*\(|\bnew\s+Function\b|\bstyle\s*=\s*\{/.test(source)) refused(`unsafe application source ${relative(file)}`);
  if (/\b(?:localStorage|sessionStorage|indexedDB|serviceWorker)\b/.test(source)) refused(`persistent browser state ${relative(file)}`);
}
const packageJson = JSON.parse(await readFile(path.join(root, "package.json"), "utf8"));
const lock = JSON.parse(await readFile(path.join(root, "package-lock.json"), "utf8"));
const fontSources = JSON.parse(await readFile(path.join(root, "font-sources.json"), "utf8"));
if (fontSources.schema !== 1 || fontSources.conversion !== "NONE" ||
    !Array.isArray(fontSources.families) || fontSources.families.length !== 2 ||
    fontSources.families.map(family => family.family).join("|") !== "IBM Plex Sans Arabic|Noto Naskh Arabic") refused("approved font source pair missing");
for (const family of fontSources.families) {
  for (const file of [...family.files, family.licence]) {
    if (typeof file.path !== "string" || !file.path.startsWith("public/") || !publicFiles.some(input => relative(input) === file.path)) refused("font input outside public assets");
    const body = await readFile(path.join(root, file.path));
    if (body.byteLength !== file.bytes || digest(body) !== file.sha256) refused("external font or licence differs from pinned source");
  }
}
for (const [name, version] of Object.entries({ ...packageJson.dependencies, ...packageJson.devDependencies })) {
  const entry = lock.packages[`node_modules/${name}`];
  if (entry?.version !== version || !/^sha512-/.test(entry.integrity ?? "")) refused(`unpinned dependency ${name}`);
}
const result = await build({
  absWorkingDir: root,
  entryPoints: ["src/main.tsx"], bundle: true, format: "esm", splitting: true,
  platform: "browser", target: ["es2022"], minify: true, sourcemap: false,
  legalComments: "eof", metafile: true, write: false, outdir: outputRoot,
  entryNames: "assets/portal-[hash]", chunkNames: "assets/chunk-[hash]", assetNames: "fonts/[name]",
  loader: { ".ttf": "file", ".woff2": "file" },
  define: { "process.env.NODE_ENV": '"production"' },
  logLevel: "warning",
});
const artifacts = new Map();
function artifact(name, body) {
  inside(name);
  const font = fontOutput.exec(name);
  if (font !== null && (body.byteLength === 0 || body.byteLength > 1_048_576 || digest(body) !== font[1])) refused("font name, size or content differs");
  const previous = artifacts.get(name);
  if (previous !== undefined && digest(previous) !== digest(body)) refused("output collision");
  artifacts.set(name, body);
}
for (const file of result.outputFiles) {
  const name = publicPath(file.path);
  inside(name);
  const source = new TextDecoder().decode(file.contents);
  if (file.path.endsWith(".js") && /\beval\s*\(|\bnew\s+Function\b/.test(source)) refused("executable compilation in bundle");
  artifact(name, file.contents);
}
const entries = Object.entries(result.metafile.outputs);
const entry = entries.find(([, value]) => value.entryPoint === "src/main.tsx");
if (entry === undefined || entry[1].cssBundle === undefined) refused("missing entry or external stylesheet");
const entryFile = publicPath(path.resolve(root, entry[0]));
const cssFile = publicPath(path.resolve(root, entry[1].cssBundle));
inside(entryFile); inside(cssFile);
const template = await readFile(path.join(root, "index.html"), "utf8");
if (/<script\b|<style\b|\sstyle\s*=|\son[a-z]+\s*=/i.test(template)) refused("inline template content");
const html = template.replace("</head>", `    <link rel="stylesheet" href="./${cssFile}">\n  </head>`)
  .replace("</body>", `    <script type="module" src="./${entryFile}"></script>\n  </body>`);
artifact("index.html", new TextEncoder().encode(html));
for (const file of publicFiles) {
  const name = path.relative(path.join(root, "public"), file).split(path.sep).join("/");
  artifact(name, await readFile(file));
}
if (!artifacts.has("THIRD-PARTY-NOTICES.txt") || !artifacts.has("licenses/lightweight-charts.NOTICE")) refused("required notices missing");
const sourceInputs = [...new Set([
  ...sourceFiles, ...publicFiles,
  ...["index.html", "package.json", "package-lock.json", "build.mjs", "tsconfig.json", ".npmrc", ".gitattributes", "header-contract.json", "font-sources.json"].map(name => path.join(root, name)),
])].sort();
const sources = {};
for (const file of sourceInputs) sources[relative(file)] = digest(await readFile(file));
const files = [...artifacts].sort(([a], [b]) => a.localeCompare(b, "en")).map(([name, bytes]) => ({
  path: name, sha256: digest(bytes), bytes: bytes.byteLength,
  cache: name.startsWith("assets/") || name.startsWith("fonts/") ? "max-age=31536000, immutable" : "no-store",
}));
let old = null;
try { old = JSON.parse(await readFile(path.join(outputRoot, "assets.manifest.json"), "utf8")); }
catch (error) { if (error.code !== "ENOENT") throw error; }
if (old !== null) {
  if (old.owner !== "crypto-private-portal" || !Array.isArray(old.files)) refused("foreign output manifest");
  for (const file of old.files) {
    const target = inside(file.path);
    if (typeof file.sha256 !== "string" || digest(await readFile(target)) !== file.sha256) refused("changed prior output preserved");
  }
}
await mkdir(outputRoot, { recursive: true });
for (const [name, bytes] of artifacts) {
  const target = inside(name);
  await mkdir(path.dirname(target), { recursive: true });
  await writeFile(target, bytes);
}
if (old !== null) {
  for (const file of old.files) if (!artifacts.has(file.path)) await unlink(inside(file.path));
}
const manifest = {
  schema: 1, owner: "crypto-private-portal", framework: "React + TypeScript static browser assets",
  manifestSelfExcluded: true,
  build: { node: process.versions.node, esbuild: lock.packages["node_modules/esbuild"].version, mode: "production" },
  sources,
  fonts: fontSources,
  dependencies: Object.entries(lock.packages).filter(([name]) => name !== "").map(([name, value]) => ({
    package: name.replace(/^node_modules\//, ""), version: value.version, integrity: value.integrity,
    license: value.license, buildOnly: value.dev === true, optional: value.optional === true,
  })),
  files,
};
const manifestBody = Buffer.from(JSON.stringify(manifest, null, 2) + "\n", "utf8");
await writeFile(path.join(outputRoot, "assets.manifest.json"), manifestBody);
await writeFile(catalogTarget, portalCatalog(files, manifestBody), "utf8");
console.log(JSON.stringify({ assets: files.length, bytes: files.reduce((total, file) => total + file.bytes, 0), manifest: "dist/assets.manifest.json", manifestSha256: digest(manifestBody), catalog: "src/trader_dash/portal_bundle.py" }));

/** Derived declarations only: no manifest/catalog self-hash or second file loader. */
function portalCatalog(files, manifestBody) {
  const rows = [...files, { path: "assets.manifest.json", sha256: digest(manifestBody), bytes: manifestBody.length }];
  const literal = (value, indent) => {
    if (indent.length + value.length + 3 <= 96) return [indent + JSON.stringify(value)];
    const chunks = value.match(/.{1,68}/g) ?? [""];
    return [indent + "(", ...chunks.map(chunk => indent + "    " + JSON.stringify(chunk)), indent + ")"];
  };
  const lines = [`"""Closed React bundle catalog from the frozen P17 production manifest.

The release/image owner installs the exact dist payload under this package's
static/portal directory. No repository fallback, arbitrary file root, network
fetch or Node runtime is used. Original assets._load owns all anchored reads,
identity rechecks and descriptor retirement; selection retains immutable bytes.
The HTTP owner admits requests and applies the original response policy.
"""

from __future__ import annotations

from typing import Final

from trader_dash.assets import PortalAsset, PortalAssetsHeldError, _load, _Spec
from trader_domain.portal_security import ResponseKind

BUNDLE_MANIFEST_SHA256: Final = "${digest(manifestBody)}"
BUNDLE_MANIFEST_BYTES: Final = ${manifestBody.length}
_PACKAGED_PARTS: Final = ("static", "portal")

# Generated from frontend/portal/dist/assets.manifest.json at the pin above.
# The unhashed document/notices retain the original SHELL no-store policy.
_SPECS: Final = (`];
  for (const row of rows) {
    const parts = row.path.split("/");
    lines.push("    _Spec(");
    if (parts.length === 1) lines.push(`        (${JSON.stringify(parts[0])},),`);
    else {
      lines.push("        (");
      for (const part of parts) { const values = literal(part, "            "); values[values.length - 1] += ","; lines.push(...values); }
      lines.push("        ),");
    }
    const route = row.path === "index.html" ? "/portal/" : `/portal/${row.path}`;
    const routeLines = literal(route, "        "); routeLines[routeLines.length - 1] += ","; lines.push(...routeLines);
    const extension = path.extname(row.path);
    const media = ({ ".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".ttf": "font/ttf", ".woff2": "font/woff2", ".json": "application/json" })[extension] ?? "text/plain; charset=utf-8";
    lines.push(`        "${row.sha256}",`, `        ${row.bytes},`, `        "${media}",`, `        ResponseKind.${row.path.startsWith("assets/") || row.path.startsWith("fonts/") ? "HASHED_STATIC" : "SHELL"},`, "    ),");
  }
  lines.push(`)
PORTAL_ROUTES: Final = frozenset(spec.route for spec in _SPECS)


class PortalBundle:
    """Verify this installed release once, then select its closed immutable bytes."""

    __slots__ = ("_entries",)

    def __init__(self) -> None:
        try:
            self._entries = _load(_SPECS, packaged_parts=_PACKAGED_PARTS)
        except OSError as primary:
            raise PortalAssetsHeldError from primary

    def select(self, path: str) -> PortalAsset | None:
        if type(path) is not str:
            raise PortalAssetsHeldError
        return next((asset for asset in self._entries if asset.path == path), None)
`);
  return lines.join("\n");
}
