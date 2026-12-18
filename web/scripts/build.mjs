import { execFileSync } from "node:child_process";
import {
  existsSync,
  readFileSync,
  writeFileSync,
  cpSync,
  mkdtempSync,
  renameSync,
  rmSync,
} from "node:fs";
import { resolve } from "node:path";
import { createRequire } from "node:module";

const webRoot = resolve(import.meta.dirname, "..");
const distDir = resolve(webRoot, "dist");
const compiler = createRequire(import.meta.url).resolve("typescript/bin/tsc");
const stage = mkdtempSync(resolve(webRoot, ".build-"));

try {
  // Use this Node installation directly, including on Windows where npx is a .cmd shim.
  execFileSync(
    process.execPath,
    [compiler, "--outDir", resolve(stage, "assets")],
    {
      cwd: webRoot,
      stdio: "inherit",
    },
  );
  cpSync(resolve(webRoot, "index.html"), resolve(stage, "index.html"));
  cpSync(resolve(webRoot, "src/styles.css"), resolve(stage, "styles.css"));
  const copy = (from, to) =>
    cpSync(resolve(webRoot, from), resolve(stage, "assets", to), {
      recursive: true,
    });
  copy("src/atlas", "atlas");
  // A source build without the optional regional extract stays usable offline.
  if (!existsSync(resolve(stage, "assets/atlas/streets/index.json"))) {
    writeFileSync(resolve(stage, "assets/streets.json"), '{"version":1,"cells":[]}');
  } else {
    copy("src/atlas/streets/index.json", "streets.json");
  }
  for (const ext of ["css", "js"])
    copy("node_modules/leaflet/dist/leaflet." + ext, "leaflet." + ext);
  for (const pkg of [
    "leaflet",
    "lucide-static",
    "@fontsource-variable/inter",
  ]) {
    copy(
      "node_modules/" + pkg + "/LICENSE",
      pkg.split("/").pop() + "-LICENSE.txt",
    );
  }
  for (const script of ["latin", "latin-ext"]) {
    copy(
      "node_modules/@fontsource-variable/inter/files/inter-" +
        script +
        "-wght-normal.woff2",
      script + ".woff2",
    );
  }
  const html = readFileSync(resolve(webRoot, "src/map.html"), "utf8").replace(
    /<i data-icon="([\w-]+)"><\/i>/g,
    (_, name) =>
      readFileSync(
        resolve(webRoot, "node_modules/lucide-static/icons", name + ".svg"),
        "utf8",
      ).replace("<svg", '<svg aria-hidden="true"'),
  );
  writeFileSync(resolve(stage, "map.html"), html);
  rmSync(distDir, { recursive: true, force: true });
  renameSync(stage, distDir);
} finally {
  rmSync(stage, { recursive: true, force: true });
}
console.log("Built RobotReady TypeScript dashboard into", distDir);
