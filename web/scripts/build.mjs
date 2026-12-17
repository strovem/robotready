import { execFileSync } from "node:child_process";
import { cpSync, mkdtempSync, renameSync, rmSync } from "node:fs";
import { resolve } from "node:path";
import { createRequire } from "node:module";

const webRoot = resolve(import.meta.dirname, "..");
const distDir = resolve(webRoot, "dist");
const compiler = createRequire(import.meta.url).resolve("typescript/bin/tsc");
const stage = mkdtempSync(resolve(webRoot, ".build-"));

try {
  // Use this Node installation directly, including on Windows where npx is a .cmd shim.
  execFileSync(process.execPath, [compiler, "--outDir", resolve(stage, "assets")], {
    cwd: webRoot, stdio: "inherit",
  });
  cpSync(resolve(webRoot, "index.html"), resolve(stage, "index.html"));
  cpSync(resolve(webRoot, "src/styles.css"), resolve(stage, "styles.css"));
  rmSync(distDir, { recursive: true, force: true });
  renameSync(stage, distDir);
} finally {
  rmSync(stage, { recursive: true, force: true });
}
console.log("Built RobotReady TypeScript dashboard into", distDir);
