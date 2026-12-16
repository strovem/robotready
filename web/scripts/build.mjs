import { execFileSync } from "node:child_process";
import { cpSync, mkdirSync, rmSync } from "node:fs";
import { resolve } from "node:path";

const webRoot = resolve(import.meta.dirname, "..");
const distDir = resolve(webRoot, "dist");

rmSync(distDir, { recursive: true, force: true });
mkdirSync(resolve(distDir, "assets"), { recursive: true });

execFileSync("npx", ["tsc"], { cwd: webRoot, stdio: "inherit" });

cpSync(resolve(webRoot, "index.html"), resolve(distDir, "index.html"));
cpSync(resolve(webRoot, "src/styles.css"), resolve(distDir, "styles.css"));

console.log("Built RobotReady TypeScript dashboard into", distDir);
