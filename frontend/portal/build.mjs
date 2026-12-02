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
const refused = detail => { throw new Error(`PORTAL_BUILD_REFUSED: ${detail}`); };
function inside(name) {
  if (!/^(?:assets\/[A-Za-z0-9_.-]+\.(?:js|css)|licenses\/[A-Za-z0-9_.-]+|index\.html|THIRD-PARTY-NOTICES\.txt)$/.test(name)) refused("unexpected output name");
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
for (const file of sourceFiles) {
  const source = await readFile(file, "utf8");
  if (/\b(?:dangerouslySetInnerHTML|innerHTML|outerHTML|insertAdjacentHTML)\b|\bdocument\.write\b|\beval\s*\(|\bnew\s+Function\b|\bstyle\s*=\s*\{/.test(source)) refused(`unsafe application source ${relative(file)}`);
  if (/\b(?:localStorage|sessionStorage|indexedDB|serviceWorker)\b/.test(source)) refused(`persistent browser state ${relative(file)}`);
}
const packageJson = JSON.parse(await readFile(path.join(root, "package.json"), "utf8"));
const lock = JSON.parse(await readFile(path.join(root, "package-lock.json"), "utf8"));
for (const [name, version] of Object.entries({ ...packageJson.dependencies, ...packageJson.devDependencies })) {
  const entry = lock.packages[`node_modules/${name}`];
  if (entry?.version !== version || !/^sha512-/.test(entry.integrity ?? "")) refused(`unpinned dependency ${name}`);
}
const result = await build({
  absWorkingDir: root,
  entryPoints: ["src/main.tsx"], bundle: true, format: "esm", splitting: true,
  platform: "browser", target: ["es2022"], minify: true, sourcemap: false,
  legalComments: "eof", metafile: true, write: false, outdir: outputRoot,
  entryNames: "assets/portal-[hash]", chunkNames: "assets/chunk-[hash]", assetNames: "assets/asset-[hash]",
  define: { "process.env.NODE_ENV": '"production"' },
  logLevel: "warning",
});
const artifacts = new Map();
for (const file of result.outputFiles) {
  const name = publicPath(file.path);
  inside(name);
  const source = new TextDecoder().decode(file.contents);
  if (file.path.endsWith(".js") && /\beval\s*\(|\bnew\s+Function\b/.test(source)) refused("executable compilation in bundle");
  artifacts.set(name, file.contents);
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
artifacts.set("index.html", new TextEncoder().encode(html));
for (const file of await tree(path.join(root, "public"))) {
  const name = path.relative(path.join(root, "public"), file).split(path.sep).join("/");
  inside(name); artifacts.set(name, await readFile(file));
}
if (!artifacts.has("THIRD-PARTY-NOTICES.txt") || !artifacts.has("licenses/lightweight-charts.NOTICE")) refused("required notices missing");
const sourceInputs = [...sourceFiles, path.join(root, "index.html"), path.join(root, "package.json"), path.join(root, "package-lock.json"), path.join(root, "build.mjs")];
const sources = {};
for (const file of sourceInputs) sources[relative(file)] = digest(await readFile(file));
const files = [...artifacts].sort(([a], [b]) => a.localeCompare(b, "en")).map(([name, bytes]) => ({
  path: name, sha256: digest(bytes), bytes: bytes.byteLength,
  cache: name.startsWith("assets/") ? "public, max-age=31536000, immutable" : "no-cache",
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
  dependencies: Object.entries(lock.packages).filter(([name]) => name !== "").map(([name, value]) => ({
    package: name.replace(/^node_modules\//, ""), version: value.version, integrity: value.integrity,
    license: value.license, buildOnly: value.dev === true, optional: value.optional === true,
  })),
  files,
};
await writeFile(path.join(outputRoot, "assets.manifest.json"), JSON.stringify(manifest, null, 2) + "\n", "utf8");
console.log(JSON.stringify({ assets: files.length, bytes: files.reduce((total, file) => total + file.bytes, 0), manifest: "dist/assets.manifest.json" }));
