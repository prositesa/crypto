import { build } from "esbuild";
import { fileURLToPath } from "node:url";
import path from "node:path";
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
await build({ absWorkingDir: root, entryPoints: ["tests/entry.ts"], outfile: ".build/contracts.mjs", bundle: true, platform: "node", format: "esm", target: ["es2022"], logLevel: "warning" });
