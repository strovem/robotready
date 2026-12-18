import { streetLayer } from "./streets.js";
import type * as Leaflet from "leaflet";
declare const L: typeof Leaflet;
export type XY = [number, number]; // Leaflet latitude, longitude
export type Place = [string, number, number];
export type Context = { lines: [string, XY[]][]; places: Record<string, XY> };
export type Atlas = {
  places: Place[];
  districts: Record<string, Place[]>;
  countries: XY[][];
  lines: XY[][];
  roads: XY[][];
  lakes: XY[][];
};

export function pin(pt: XY, text: string, kind: string, click?: () => void) {
  const span = document.createElement("span");
  span.textContent = text;
  if (kind === "pilot") {
    const badge = document.createElement("em");
    badge.textContent = "Pilot";
    span.append(badge);
  }
  const marker = L.marker(pt, {
    icon: L.divIcon({ className: kind, html: span, iconSize: [0, 0] }),
    title: text,
    interactive: !!click,
    keyboard: !!click,
    zIndexOffset: click ? 1000 : 0,
  });
  if (click) marker.on("click", click);
  return marker;
}

export function backdrop(
  map: Leaflet.Map,
  atlas: Atlas,
  select: (name: string) => void,
) {
  const paper = L.imageOverlay(
    "/assets/atlas/terrain.webp",
    [
      [27, 12],
      [51, 60],
    ],
    { className: "terrain", pane: "tilePane" },
  ).addTo(map);
  const canvas = document.createElement("canvas");
  canvas.style.pointerEvents = "none";
  map.getPanes().tilePane.append(canvas);
  const labels = L.layerGroup().addTo(map);
  const main = [
    "İstanbul",
    "Ankara",
    "İzmir",
    "Antalya",
    "Bursa",
    "Adana",
    "Diyarbakır",
    "Samsun",
    "Erzurum",
    "Van",
    "Konya",
    "Trabzon",
    "Gaziantep",
  ];
  const ordered = [...atlas.places].sort(
    (a, b) => Number(main.includes(b[0])) - Number(main.includes(a[0])),
  );
  let pack: Context | undefined;
  function draw() {
    const z = map.getZoom(),
      dark = document.body.classList.contains("dark");
    const local = !!pack && z >= 12;
    const detailed = local || (streets.active() && z >= 11);
    const size = map.getSize(),
      ratio = Math.min(devicePixelRatio, 2);
    canvas.width = size.x * ratio;
    canvas.height = size.y * ratio;
    canvas.style.width = size.x + "px";
    canvas.style.height = size.y + "px";
    L.DomUtil.setPosition(canvas, map.containerPointToLayerPoint([0, 0]));
    const c = canvas.getContext("2d")!;
    c.scale(ratio, ratio);
    c.lineJoin = "round";
    c.lineCap = "round";
    map.getContainer().classList.toggle("local", detailed);
    paper.setOpacity(detailed || streets.online() ? 0 : 1);
    const taken: number[][] = [];
    const named = new Set<string>();
    labels.clearLayers();
    if (streets.online()) return;
    function label(pos: XY, name: string, kind: string, click?: () => void) {
      const { x, y } = map.latLngToContainerPoint(pos);
      const w =
        kind === "pilot"
          ? 82
          : name.length * (kind === "major" ? 4.4 : 3.6) + 8;
      if (
        named.has(name) ||
        x < 0 ||
        x > size.x ||
        y < 0 ||
        y > size.y ||
        taken.some(
          ([a, b, d, h]) => Math.abs(x - a) < w + d && Math.abs(y - b) < h,
        )
      )
        return;
      named.add(name);
      taken.push([x, y, w, kind === "pilot" ? 61 : 21]);
      labels.addLayer(
        pin(pos, name, kind === "pilot" ? kind : "label " + kind, click),
      );
    }
    function path(points: XY[]) {
      for (let i = 0; i < points.length; i++) {
        const p = map.latLngToContainerPoint(points[i]);
        if (i) c.lineTo(p.x, p.y);
        else c.moveTo(p.x, p.y);
      }
    }
    function stroke(lines: XY[][], color: string, width: number) {
      c.beginPath();
      lines.forEach(path);
      c.strokeStyle = color;
      c.lineWidth = width;
      c.stroke();
    }
    if (!detailed) {
      if (!streets.active()) stroke(atlas.roads, dark ? "#655847" : "#dec591", z > 7 ? 1.25 : 0.66);
      stroke(atlas.lines, dark ? "#5f727f" : "#ffffff", 1.25);
      stroke(atlas.countries, dark ? "#879ba1" : "#a4aa9f", 1);
      stroke(atlas.lakes, "#8fbece", 0.9);
      if (!pack || z < 10)
        label([39.7743941, 30.519116], "Eskişehir", "pilot", () =>
          select("Eskişehir"),
        );
      for (const [n, y, x] of ordered) {
        if (n === "Eskişehir") continue;
        if (main.includes(n) || z > 5)
          label([y, x], n, main.includes(n) ? "major" : "", () => select(n));
      }
      if (z > 7)
        for (const items of Object.values(atlas.districts))
          for (const [n, y, x] of items) label([y, x], n, "");
      label([43.28, 35.7], "KARADENİZ", "sea");
      label([35.32, 30.5], "AKDENİZ", "sea");
      label([35.2, 38.8], "SURİYE", "country");
      label([42.8, 25.2], "BULGARİSTAN", "country");
      label([33.7, 44.2], "IRAK", "country");
      label([40, 23], "YUNANİSTAN", "country");
    }
    if (streets.active()) streets.paint(c, dark, label);
    if (!local) return;
    const groups: Record<string, XY[][]> = {};
    const bounds = map.getBounds().pad(0.35);
    for (const [k, pts] of pack!.lines) {
      if (k === "block" && (z < 14 || !bounds.contains(pts[0]))) continue;
      (groups[k] ??= []).push(pts);
    }
    for (const [type, color] of Object.entries({
      block: dark ? "#344858" : "#d8dbd5",
      park: dark ? "#285245" : "#bfdebb",
      water: dark ? "#275675" : "#94cbe4",
    })) {
      c.fillStyle = color;
      for (const points of groups[type] ?? []) {
        c.beginPath();
        path(points);
        c.fill();
      }
    }
    const width = Math.max(1, 2 ** (z - 14));
    stroke(groups.river ?? [], dark ? "#275675" : "#94cbe4", width * 3);
    stroke(groups.street ?? [], dark ? "#445967" : "white", width * 1.7);
    stroke(groups.artery ?? [], dark ? "#726651" : "#f8d7a0", width * 3);
    for (const [n, pt] of Object.entries(pack!.places)) {
      if (!/\d/.test(n) && (z >= 16 || /Caddesi|Bulvarı/.test(n)))
        label(pt, n, "street");
    }
  }
  const streets = streetLayer(map, draw);
  draw();
  return (data?: Context) => {
    pack = data;
    draw();
  };
}
