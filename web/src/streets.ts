/** Display-only street geometry. Never included in the assessment or route graph. */
import type * as Leaflet from "leaflet";
import type { XY } from "./cartography.js";
import { requestJson } from "./api.js";
declare const L: typeof Leaflet;

type Run = [string, number, string, XY[]];
type Manifest = {version: number; cells: string[]};
const resolution = (z: number) => z >= 14 ? 20 : z >= 11 ? 8 : z >= 8 ? 2 : 0;

export function streetLayer(map: Leaflet.Map, draw: () => void) {
  const notice = document.getElementById("street-status")!;
  const online = document.getElementById("online") as HTMLInputElement;
  const button = document.getElementById("metro")!;
  const index = new Set<string>();
  const cache = new Map<string, Run[]>();
  let runs: Run[] = [], request = 0, tileErrors = false;
  const remote = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19, noWrap: true, updateWhenIdle: true, keepBuffer: 1,
    attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
  });
  remote.on("tileerror", () => {
    if (online.checked && !tileErrors) {
      tileErrors = true;
      online.checked = false;
      remote.remove();
      void update();
    }
  });
  online.checked = false;
  online.onchange = () => {
    tileErrors = false;
    if (online.checked) remote.addTo(map);
    else remote.remove();
    void update();
  };

  function status(message: string) {
    notice.textContent = (tileErrors ? "Çevrimiçi harita açılamadı. Yerel görünüme dönüldü. " : "") + message;
  }

  async function update() {
    const token = ++request;
    runs = [];
    draw();
    const scale = resolution(map.getZoom());
    if (online.checked) {
      status("OpenStreetMap açık. Uygunluk ve rota yalnızca seçili pilotta hesaplanır.");
      return;
    }
    if (!scale) {
      status(index.size ? "Sokakları görmek için Eskişehir’e yaklaşın." : "");
      return;
    }
    const bounds = map.getBounds();
    const keys: string[] = [];
    for (let x = Math.floor(bounds.getWest()*scale); x <= Math.floor(bounds.getEast()*scale); x++)
      for (let y = Math.floor(bounds.getSouth()*scale); y <= Math.floor(bounds.getNorth()*scale); y++) {
        const key = [scale, x, y].join("-");
        if (index.has(key)) keys.push(key);
      }
    if (!keys.length) {
      status("Ayrıntılı altlık için çevrimiçi sokak haritasını açabilirsiniz.");
      return;
    }

    status("Yerel yollar yükleniyor…");
    const cells = await Promise.allSettled(keys.map(key =>
      cache.get(key) ?? requestJson<Run[]>("/assets/atlas/streets/" + key + ".json")));
    if (token !== request) return;
    const seen = new Set<string>();
    let failed = false;
    cells.forEach((result, i) => {
      if (result.status === "rejected") {
        failed = true;
        return;
      }
      cache.delete(keys[i]);
      cache.set(keys[i], result.value);
      for (const run of result.value) {
        if (seen.has(run[0])) continue;
        seen.add(run[0]);
        runs.push(run);
      }
    });
    while (cache.size > 60) cache.delete(cache.keys().next().value!);
    status(failed ? "Bazı yerel yollar yüklenemedi." :
      "Çevrimdışı OSM · " + (scale === 2 ? "Ana yollar. Sokaklar için yaklaşın." :
      "Sokaklar görünür. Uygunluk ve rota yalnızca seçili pilotta hesaplanır."));
    draw();
  }

  map.on("moveend resize", update);
  requestJson<Manifest>("/assets/streets.json").then(manifest => {
    if (manifest.version === 1) for (const key of manifest.cells) index.add(key);
    button.hidden = !index.has("8-244-318");
    void update();
  }).catch(() => status("Yerel sokak dizini okunamadı."));

  function paint(c: CanvasRenderingContext2D, dark: boolean, label: (p: XY, n: string, k: string) => void) {
    const z = map.getZoom(), bounds = map.getBounds().pad(0.05);
    const paths = Array.from({length: 4}, () => new Path2D());
    const names = new Map<string, XY>();
    for (const [, level, name, pts] of runs) {
      if (level === 4) {
        if (z < 15 && bounds.contains(pts[0])) label(pts[0], name, "district-name");
        continue;
      }
      if (!bounds.intersects(L.latLngBounds(pts))) continue;
      const path = paths[level];
      for (let i = 0; i < pts.length; i++) {
        const p = map.latLngToContainerPoint(pts[i]);
        if (!i) path.moveTo(p.x, p.y);
        else path.lineTo(p.x, p.y);
      }
      const mid = pts[Math.floor(pts.length/2)];
      if (level < 2 && name && z >= (level ? 15 : 12) && !names.has(name) && bounds.contains(mid))
        names.set(name, mid);
    }
    const width = Math.min(24, Math.max(1, 2 ** (z - 14)));
    c.save();
    function stroke(i: number, color: string, w: number) {
      c.strokeStyle = color;
      c.lineWidth = w;
      c.stroke(paths[i]);
    }
    stroke(3, dark ? "#267799" : "#77bddb", Math.max(1.5, width * 2.6));
    if (z >= 14) stroke(2, dark ? "#536b74" : "#bfc8c7", width * 0.75);
    if (z >= 11) {
      stroke(1, dark ? "#192a39" : "#c3cbd0", width * 1.95 + 1.1);
      stroke(1, dark ? "#496272" : "#ffffff", width * 1.95);
    }
    stroke(0, dark ? "#463e32" : "#cdab72", width * 2.9 + 1);
    stroke(0, dark ? "#9d855e" : "#ffe0a0", width * 2.9);
    c.restore();
    for (const [name, point] of names) label(point, name, "street");
  }
  return {paint, active: () => runs.length > 0, online: () => online.checked};
}
