import {
  compareSegments,
  formatRouteComparisonRows,
  type RouteComparePayload,
} from "./compare.js";
import { setupInventory } from "./inventory.js";
import type * as Leaflet from "leaflet";
import {
  backdrop,
  pin,
  type Atlas,
  type XY,
  type Context,
  type Place,
} from "./cartography.js";
import {
  fetchProfiles,
  fetchSegmentAssessment,
  fetchVisionStatus,
  postVisionAnalyze,
  requestJson,
} from "./api.js";
import {
  notes,
  summary,
  matchPhoto,
  type Nearby,
  type Photo,
} from "./photo.js";
import { editProfile } from "./editor.js";
import type { RobotProfile } from "./types.js";
declare const L: typeof Leaflet;

const $ = (id: string) => document.getElementById(id)!;
const field = (id: string) => $(id) as HTMLInputElement;
const select = (id: string) => $(id) as HTMLSelectElement;
const mobile = () => matchMedia("(max-width:760px)").matches;
const fmt = (n: number) =>
  n.toLocaleString("tr-TR", { maximumFractionDigits: 1 });
const dist = (n: number) => (n >= 1000 ? fmt(n / 1000) + " km" : fmt(n) + " m");
const pct = (n: number, d = 1) => (d ? "%" + fmt((100 * n) / d) : "—");
const hint = (s = "") => {
  $("hint").textContent = s;
};
const error = (e: unknown) => hint("İşlem tamamlanamadı · " + String(e));
function add(parent: HTMLElement, tag: string, text: string) {
  const item = document.createElement(tag);
  item.textContent = text;
  parent.append(item);
  return item;
}
function table(
  parent: HTMLElement,
  rows: Record<string, string | number | null | undefined>,
) {
  const dl = add(parent, "dl", "");
  for (const [k, v] of Object.entries(rows)) {
    add(dl, "dt", k);
    add(dl, "dd", String(v ?? "Bilinmiyor"));
  }
}
const layers = {
  compatible: ["Uyumlu", "#0aab72"],
  conditional: ["Koşullu / belirsiz", "#e8a216"],
  blocked: ["Uyumsuz", "#e54850"],
  unknown: ["Yetersiz kanıt", "#798896"],
};
type Layer = keyof typeof layers;
type Edge = {
  id: string;
  a: string;
  b: string;
  path: XY[];
  name: string | null;
  length: number;
  layer: Layer;
  candidate: boolean;
  shared: boolean;
  surface: string | null;
  status: string;
  coverage: number;
  missing: string[];
  blocked: string[];
};
type Pack = {
  region?: string;
  name: string;
  source: string;
  bbox: [number, number, number, number];
};
type Candidate = {
  segment_ids: string[];
  rank: number;
  length_m: number;
  search_cost: number;
  unverified_m: number;
  uncertain_m: number;
  estimated_wh: number | null;
  bottleneck_ids: string[];
};
const criteria: Record<string, string> = {
  pedestrian_access: "Yaya erişimi",
  hard_obstruction: "Engel",
  clear_width: "Net genişlik",
  max_step: "Basamak",
  max_slope: "Eğim",
  surface_compatibility: "Zemin",
  network_requirement: "Bağlantı",
  surface_rating: "Yüzey puanı",
};
const reason = (k: string) => criteria[k] ?? k;
const map = L.map("map", {
  preferCanvas: true,
  zoomControl: false,
  zoomSnap: 0.1,
  zoomAnimation: false,
  fadeAnimation: false,
  markerZoomAnimation: false,
  minZoom: 3,
  maxZoom: 19,
  maxBounds: [
    [27, 12],
    [51, 60],
  ],
});
map.attributionControl
  .setPrefix(false)
  .addAttribution(
    '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> · ODbL | Natural Earth | Leaflet',
  );
L.control.scale({ imperial: false }).addTo(map);
const streetRenderer = L.svg();
const streetPreview = L.layerGroup().addTo(map);
const network = L.layerGroup().addTo(map),
  highlights = L.layerGroup().addTo(map),
  markers = L.layerGroup().addTo(map),
  box = L.layerGroup().addTo(map);
const pilot = "osm_city_eskisehir";
let cities: Record<string, Pack> = {},
  profiles: RobotProfile[] = [],
  atlas: Atlas,
  context: Context | undefined;
let draw: (ctx?: Context) => void = () => {},
  dataset = "",
  edges: Edge[] = [],
  visible: Edge[] = [],
  generation = 0,
  inspection = 0,
  routeVersion = 0;
let area: Leaflet.LatLngBounds | undefined,
  corners: Leaflet.LatLng[] | null = null;
let points: [string, XY][] = [],
  current = "",
  panel = "",
  ready = false;
let lines = new Map<string, Leaflet.Polyline>();
const profile = () => profiles.find((p) => p.id === field("profile").value)!;
function filters(open: boolean) {
  if (open && mobile()) close();
  $("filters").hidden = !open;
  $("show").hidden = open;
}
function fit(bounds: Leaflet.LatLngBoundsExpression) {
  const left = mobile() || $("filters").hidden ? 12 : 350;
  map.fitBounds(bounds, {
    paddingTopLeft: [left, 32],
    paddingBottomRight: [mobile() ? 12 : 70, 65],
    animate: false,
    maxZoom: 17,
  });
}
function frameRoute(path: XY[]) {
  const left = mobile() || $("filters").hidden ? 28 : 376;
  const right = mobile() ? 32 : 448;
  if (map.getSize().x - left - right < 140 && !mobile()) filters(false);
  map.fitBounds(L.latLngBounds(path), {
    animate: false,
    maxZoom: 18,
    paddingTopLeft: [$("filters").hidden ? 32 : left, 70],
    paddingBottomRight: [right, mobile() ? map.getSize().y * 0.5 : 75],
  });
}
function country() {
  fit([
    [35.65, 25.55],
    [42.3, 45.05],
  ]);
}
function cityBounds() {
  const [w, s, e, n] = cities[dataset].bbox;
  return L.latLngBounds([s, w], [n, e]);
}
function focus(pt: XY, z: number) {
  const dx = mobile() || $("filters").hidden ? 0 : 146;
  map.setView(map.unproject(map.project(pt, z).subtract([dx, 0]), z), z, {
    animate: false,
  });
}
function open(kind: string, title: string) {
  streetPreview.clearLayers();
  inspection++;
  if (panel === "ai") {
    invalidatePhoto();
    field("photo").value = "";
    $("choices").replaceChildren();
    target = undefined;
  }
  panel = kind;
  current = "";
  $("panel").hidden = false;
  if (mobile()) filters(false);
  $("title").textContent = title;
  $("report").replaceChildren();
  for (const id of ["planner", "create", "ai"]) $(id).hidden = id !== kind;
  for (const [id, name] of Object.entries({
    home: "inspect",
    route: "planner",
    analytics: "analytics",
    vision: "ai",
  }))
    $(id).classList.toggle("active", kind === name);
  if (kind !== "planner") clearRoute();
  if (kind !== "inspect") hint();
  if (!mobile() && innerWidth < 980 && kind === "planner") filters(false);
  $("panel").scrollTop = 0;
}
function close() {
  open("inspect", "");
  panel = "";
  $("panel").hidden = true;
  hint();
}
function buildLegend() {
  for (const [key, [name, color]] of Object.entries(layers)) {
    const row = add($("legend"), "label", "");
    row.className = "legend";
    add(row, "i", "").style.background = color;
    add(row, "span", name);
    add(row, "b", "—").id = "count-" + key;
    const input = document.createElement("input");
    input.type = "checkbox";
    input.checked = true;
    input.id = key;
    input.onchange = () => paint();
    row.append(input);
  }
}
const elevation = L.imageOverlay(
  "/assets/atlas/eskisehir-dsm.png",
  [
    [39.754, 30.495],
    [39.795, 30.547],
  ],
  { opacity: 0.47, pane: "tilePane", zIndex: 2, className: "dsm" },
);
function updateElevation() {
  const enabled = ready && dataset === pilot && field("dsm").checked;
  $("dsm-key").hidden = !enabled;
  if (enabled) elevation.addTo(map);
  else elevation.remove();
}

// Pack edges are consecutive node pairs in OSM way order. Never bridge
// a gap, a vetoed node or a split between different source ways.
function leads() {
  open("leads", "İnceleme adayları");
  if (field("coverage-on").checked) field("coverage-on").click();
  field("leads-on").checked = true;
  field("unknown").checked = true;
  paint();
  stats();
  const out = $("report");
  add(
    out,
    "p",
    "Pilot genelinde kaplaması kayıtlı, bilinen engeli olmayan adaylar. Sıralama aynı OSM yolundaki kesintisiz uzunluğa göre. Genişlik, eğim ve geçiş doğrulanmadı.",
  );
  const runs: { path: Edge[]; length: number }[] = [];
  for (const e of edges) {
    if (!e.candidate) continue;
    const last = runs.at(-1),
      prev = last?.path.at(-1);
    if (
      last &&
      prev &&
      prev.b === e.a &&
      prev.id.split("_")[2] === e.id.split("_")[2]
    ) {
      last.path.push(e);
      last.length += e.length;
    } else runs.push({ path: [e], length: e.length });
  }
  if (!runs.length) add(out, "p", "Bu profil için aday yok.");
  for (const run of runs.sort((a, b) => b.length - a.length).slice(0, 10)) {
    const first = run.path[0],
      last = run.path.at(-1)!;
    const label = first.shared
      ? "Ortak yaya ve bisiklet yolu"
      : first.name || "Yaya yolu";
    const button = add(out, "button", dist(run.length) + " · " + label);
    add(
      button,
      "small",
      first.surface +
        " · OSM " +
        first.id.split("_")[2] +
        (first.a === last.b ? " · Halka" : ""),
    );
    button.onclick = () => {
      const path = run.path.flatMap((e) => e.path);
      frameRoute(path);
      highlights.clearLayers();
      highlights.addLayer(
        L.polyline(path, {
          color: "#7334ab",
          weight: 7,
          dashArray: "8 5",
          interactive: false,
        }),
      );
      for (const b of out.querySelectorAll("button"))
        b.classList.toggle("selected", button === b);
    };
  }
}
// Compare the same frozen set, even after the reader zooms in on one difference.
function compareProfiles() {
  if (!ready) return;
  const scope = [...visible], primary = profile();
  open("compare", "Robotları karşılaştır");
  stats();
  const token = inspection, out = $("report");
  add(out, "p", (area ? "Seçili alan" : "Açılıştaki görünüm") + " · " +
    fmt(scope.length) + " kesim · Tüm katmanlar");
  if (!scope.length) {
    add(out, "p", "Bu alanda pilot kesimi yok. Ağ kapsamına dönüp tekrar deneyin.");
    return;
  }
  const menu = document.createElement("select");
  menu.id = "compare-other";
  menu.setAttribute("aria-label", "İkinci robot");
  add(out, "strong", "A · " + profileName(primary));
  for (const p of profiles)
    if (p.id !== primary.id) menu.add(new Option("B · " + profileName(p), p.id));
  out.append(menu);
  const body = add(out, "div", "");
  body.id = "compare-result";
  let serial = 0;
  async function refresh() {
    const seq = ++serial;
    highlights.clearLayers();
    body.replaceChildren();
    const other = profiles.find(p => p.id === menu.value)!;
    const pending = add(body, "p", "Aynı kesimler değerlendiriliyor…");
    try {
      const query = new URLSearchParams({dataset_id: dataset, profile_id: other.id});
      const result = await requestJson<{segments: Edge[]}>("/v1/map/network?" + query);
      if (inspection !== token || seq !== serial) return;
      const {changed, length, counts, missing} = compareSegments(scope, result.segments);
      pending.remove();
      const grid = document.createElement("table");
      grid.className = "profile-grid";
      body.append(grid);
      function row(title: string, a: string, b: string) {
        const tr = grid.insertRow();
        for (const value of [title, a, b]) tr.insertCell().textContent = value;
      }
      row("Profil", "A", "B");
      for (const [title, value] of [
        ["Gerekli net genişlik", (p: RobotProfile) => fmt(100*(p.width_m+2*p.clearance_margin_m))+" cm"],
        ["Azami eğim", (p: RobotProfile) => "%"+fmt(p.max_abs_slope_pct)],
        ["Azami basamak", (p: RobotProfile) => fmt(100*p.max_step_m)+" cm"],
        ["Bağlantı şartı", (p: RobotProfile) => p.require_network ? "Var" : "Yok"],
      ] as const) row(title, value(primary), value(other));
      for (const [k, [name]] of Object.entries(layers))
        row(name, fmt(counts("a", k)), fmt(counts("b", k)));
      if (missing.length) {
        row("Eksik ölçüt · kesim", "A", "B");
        for (const item of missing) row(reason(item.key), fmt(item.a), fmt(item.b));
      }
      add(body, "strong", fmt(changed.length) + " kesimde karar veya renk değişiyor · " + dist(length));
      if (!changed.length)
        add(body, "small", "Aynı karar, iki robotun da geçebileceğini göstermez. Eksik ölçütleri kontrol edin.");
      else add(body, "small", "Mavi kesik çizgiler farkları gösterir. Renkler A profiline aittir. Eksik ölçüm geçiş izni vermez.");
      function mark(focused?: Edge) {
        highlights.clearLayers();
        const paths = changed.map(pair => pair.a.path);
        if (paths.length) L.polyline(paths, {color:"#087ac1", weight:6, dashArray:"5 6",
          interactive:false}).addTo(highlights);
        if (focused) {
          frameRoute(focused.path);
          L.polyline(focused.path, {color:"#00568f", weight:9, interactive:false}).addTo(highlights);
        }
      }
      mark();
      function explain(e: Edge) {
        return layers[e.layer][0] +
          (e.blocked.length ? " · Engel — " + e.blocked.map(reason).join(", ") : "") +
          (e.missing.length ? " · Belirsiz — " + e.missing.map(reason).join(", ") : "");
      }
      const list = add(body, "div", "");
      let shown = 0;
      function more() {
        const page = changed.slice(shown, shown + 10);
        for (const {a,b} of page) {
          const button = add(list, "button", (a.name || a.id) + " · " + dist(a.length));
          add(button, "small", "A · " + explain(a));
          add(button, "small", "B · " + explain(b));
          button.onclick = () => {
            mark(a);
            for (const item of list.querySelectorAll("button"))
              item.classList.toggle("selected", item === button);
          };
        }
        shown += page.length;
        if (shown < changed.length) {
          const next = add(list, "button", "Daha fazla göster");
          next.onclick = () => { next.remove(); more(); };
        }
      }
      more();
    } catch {
      if (inspection === token && seq === serial)
        body.textContent = "Karşılaştırma yüklenemedi. Aynı pilotu yeniden açın.";
    }
  }
  menu.onchange = () => void refresh();
  void refresh();
}

function paint() {
  network.clearLayers();
  lines = new Map();
  for (const e of [...edges].sort(
    (a, b) => Number(b.layer === "unknown") - Number(a.layer === "unknown"),
  )) {
    if (!field(e.layer).checked) continue;
    const coverage = field("coverage-on").checked;
    const candidate = !coverage && e.candidate && field("leads-on").checked;
    const line = L.polyline(e.path, {
      color: candidate ? "#8749c8" : layers[e.layer][1],
      dashArray: candidate ? "7 4" : undefined,
      weight: e.layer === "unknown" ? 4 : 6,
      opacity: coverage && e.layer !== "blocked" ? 0.32 + 0.68 * e.coverage : 0.92,
      bubblingMouseEvents: false,
    });
    line.on("click", (evt) => clicked(evt.latlng, e));
    line
      .on("mouseover", () => line.setStyle({ weight: 8 }))
      .on("mouseout", () =>
        line.setStyle({ weight: e.layer === "unknown" ? 4 : 6 }),
      );
    lines.set(e.id, line);
    network.addLayer(line);
  }
}
function stats() {
  const bounds = area ?? map.getBounds();
  visible = edges.filter((e) =>
    bounds.contains(L.latLngBounds(e.path).getCenter()),
  );
  const total = visible.length;
  const survey = visible.filter((e) => e.candidate);
  $("lead-count").textContent = fmt(survey.length);
  for (const k of Object.keys(layers))
    $("count-" + k).textContent = ready
      ? fmt(visible.filter((e) => e.layer === k).length)
      : "—";
  const good = visible.filter((e) => e.status === "compatible").length;
  const blocked = visible.filter((e) => e.status === "blocked").length;
  const assessed = good + blocked;
  const length = visible.reduce((s, e) => s + e.length, 0);
  const summary = $("summary");
  summary.hidden = !ready || panel !== "";
  summary.replaceChildren();
  const label = area ? "Seçili alan" : "Görünen pilot ağı";
  for (const [title, value] of [
    [label, fmt(total) + " kesim"],
    ["Ağ uzunluğu", dist(length)],
    ["Karar oranı", pct(assessed, total)],
  ]) {
    const div = add(summary, "div", "");
    add(div, "span", title);
    add(div, "strong", value);
  }
  if (area) add(summary, "button", "Alanı kaldır").onclick = resetArea;
  if (panel !== "analytics") return;
  const out = $("report");
  out.replaceChildren();
  if (!ready) {
    add(out, "p", "Analiz için Eskişehir pilotunu açın.");
    add(out, "button", "Pilotu analiz et").onclick = async () => {
      await load("Eskişehir");
      if (ready) {
        open("analytics", "Alan analizi");
        stats();
      }
    };
    return;
  }
  add(out, "p", label + " · " + profile().name);
  table(out, {
    "Ağ uzunluğu": dist(length),
    Kesim: total,
    "Karar verilen": assessed,
    "Karar verilenlerde uyum": pct(good, assessed),
    "Engelli kesim": blocked,
    "Ölçüm adayı": dist(survey.reduce((sum, e) => sum + e.length, 0)),
    "Ortak yaya ve bisiklet": dist(
      visible.filter((e) => e.shared).reduce((sum, e) => sum + e.length, 0),
    ),
    Kararsız: total - assessed,
    "Ortalama puan kapsamı": pct(
      visible.reduce((s, e) => s + e.coverage, 0),
      total,
    ),
  });
  for (const key of ["blocked", "missing"] as const) {
    const counts = new Map<string, number>();
    for (const e of visible)
      for (const k of e[key]) counts.set(k, (counts.get(k) ?? 0) + 1);
    if (!counts.size) continue;
    add(
      out,
      "h3",
      key === "blocked" ? "İyileştirme adayları" : "Ölçüm öncelikleri",
    );
    table(
      out,
      Object.fromEntries(
        [...counts].sort((a, b) => b[1] - a[1]).map(([k, n]) => [reason(k), n]),
      ),
    );
  }
  add(
    out,
    "small",
    "Orta noktası alanda kalan tüm kesimler dahil. Katman görünürlüğü hesabı değiştirmez. Şehir geneli sonucu değildir.",
  );
  if (area) add(out, "button", "Alanı kaldır").onclick = resetArea;
}
async function inspect(e: Edge) {
  open("inspect", e.name ?? "Yaya kesimi");
  current = e.id;
  const id = inspection,
    out = $("report");
  const selected = L.polyline(e.path, {
    weight: 8, color: "#007cbe", interactive: false,
  });
  highlights.addLayer(selected);
  const tag = add(out, "p", layers[e.layer][0] + " · " + dist(e.length));
  tag.style.fontWeight = "bold";
  const review = add(out, "details", "");
  review.id = "street-view";
  add(review, "summary", "Google Street View ile incele");
  add(
    review, "small",
    "Bağlantıya tıkladığınızda seçilen noktanın koordinatları Google’a gönderilir. " +
    "En yakın çekim başka bir sokakta veya iç mekânda olabilir. Tarihi ve kaldırımın hangi tarafta olduğunu kontrol edin.",
  );
  const links = add(review, "div", "");
  const points = [
    ["İlk uç", L.latLng(e.path[0])],
    ["Orta nokta", selected.getCenter()],
    ["Diğer uç", L.latLng(e.path.at(-1)!)],
  ] as const;
  for (const [label, point] of points) {
    const url = new URL("https://www.google.com/maps/@");
    url.search = new URLSearchParams({
      api: "1", map_action: "pano",
      viewpoint: point.lat.toFixed(7) + "," + point.lng.toFixed(7),
    }).toString();
    sourceLink(links, label + " ↗", url.href);
  }
  add(review, "small", "Rampa, daralma ve engellere bakın. Görüntü ölçüm sağlamaz ve uyumluluk puanını etkilemez.");
  const noteKey = dataset + "/" + e.id,
    note = notes.get(noteKey);
  if (note) {
    const card = add(out, "details", "");
    card.id = "photo-note";
    card.setAttribute("open", "");
    add(card, "summary", "Yerel fotoğraf · Elle ilişkilendirildi");
    add(
      card,
      "small",
      note.model_id + " · " + note.model_revision + " · " + note.inferred_at,
    );
    add(
      card,
      "p",
      note.detections.join(", ") ||
        note.classes.join(", ") ||
        "Metrik bulgu yok.",
    );
    add(card, "small", note.uncertainty_note + " · " + note.weight_license);
    add(card, "button", "Notu kaldır").onclick = () => {
      notes.delete(noteKey);
      void inspect(e);
    };
  }
  add(
    out,
    "button",
    note ? "Fotoğraf notunu değiştir" : "Kesime fotoğraf ekle",
  ).onclick = () => void vision(e);
  try {
    const {
      segment: s,
      assessment: a,
      evidence,
    } = await fetchSegmentAssessment(e.id, dataset, profile().id);
    if (id !== inspection) return;
    if (e.candidate)
      add(
        out,
        "p",
        "İnceleme adayı · Sert kaplama kayıtlı. Eksik ölçümler nedeniyle katı rotaya alınmadı.",
      );
    if (e.shared)
      add(
        out,
        "p",
        "Yaya ve bisiklet kullanımı · Bisiklet trafiği ve geçiş önceliği incelenmeli.",
      );
    const t = s.infrastructure_tags ?? {},
      ped = ["path", "footway", "steps", "pedestrian"].includes(t.highway);
    const attr = (key: string) =>
      [
        ...new Set(
          Object.entries(t)
            .filter(
              ([k]) =>
                k === key || (k.startsWith("node:") && k.endsWith(":" + key)),
            )
            .map(([, v]) => v),
        ),
      ].join(", ") || undefined;
    add(
      out,
      "small",
      (e.shared
        ? "Ortak yol"
        : ped
          ? "Haritalanmış yaya yolu"
          : "Yol merkez çizgisi") +
        " · " +
        t.highway +
        " · Kaldırım geometrisi doğrulanmadı.",
    );
    table(out, {
      Kesim: e.id.replace("OSM_W_", ""),
      "Uyum puanı": a.score_0_100 == null ? null : fmt(a.score_0_100) + "/100",
      "Puan kapsamı": pct(e.coverage),
      "Veri güveni":
        evidence[0]?.confidence == null
          ? "Ölçülmedi"
          : pct(evidence[0].confidence),
      "Net genişlik": s.width_m?.value == null ? null : dist(s.width_m.value),
      Gerekli: dist(profile().width_m + 2 * profile().clearance_margin_m),
      Eğim: s.slope_pct?.value == null ? null : "%" + s.slope_pct.value,
      Yüzey: t.surface ?? s.surface_type,
      "Basamak sayısı": t.step_count,
      Erişim: attr("access") ?? attr("foot"),
      Engel:
        attr("barrier") ??
        (s.hard_blocked_obstruction === null
          ? null
          : s.hard_blocked_obstruction
            ? "Var"
            : "Yok"),
      Bordür: attr("kerb"),
      "Basamak / bordür":
        s.step_m?.value == null ? null : s.step_m.value + " m",
      Geçit: attr("crossing"),
    });
    if (e.blocked.length)
      add(out, "p", "Dışlama nedeni · " + e.blocked.map(reason).join(", "));
    if (e.missing.length)
      add(
        out,
        "p",
        "Eksik veya belirsiz · " + e.missing.map(reason).join(", "),
      );
    add(out, "small", s.notes ?? "");
    add(
      out,
      "small",
      "© OpenStreetMap · ODbL · Etiket tahmini · " + cities[dataset].source,
    );
    const link = add(out, "a", "OSM yol kaydı") as HTMLAnchorElement;
    link.href = "https://www.openstreetmap.org/way/" + e.id.split("_")[2];
    link.target = "_blank";
    link.rel = "noopener";
    if (!$("lake").hidden) void segmentImages(out, e.id, id);
    add(out, "button", "Başlangıç olarak seç").onclick = () => {
      planner();
      pick(L.latLng(e.path[0]));
    };
  } catch (err) {
    if (id === inspection) error(err);
  }
}
function resetArea() {
  area = undefined;
  corners = null;
  box.clearLayers();
  hint();
  stats();
}
function street(pt: Leaflet.LatLng) {
  if (!context || !ready || map.getZoom() < 13) return false;
  const click = map.latLngToLayerPoint(pt);
  let nearest: XY[] | undefined,
    best = 7;
  for (const [kind, path] of context.lines) {
    if (kind !== "street" && kind !== "artery") continue;
    for (let i = 1; i < path.length; i++) {
      const d = L.LineUtil.pointToSegmentDistance(
        click,
        map.latLngToLayerPoint(path[i - 1]),
        map.latLngToLayerPoint(path[i]),
      );
      if (d < best) {
        nearest = path;
        best = d;
      }
    }
  }
  if (!nearest) return false;
  const mid = nearest[Math.floor(nearest.length / 2)];
  const name = Object.entries(context.places).find(
    ([, p]) => p[0] === mid[0] && p[1] === mid[1],
  )?.[0];
  open("inspect", name ?? "Haritalanmış yol");
  highlights.addLayer(
    L.polyline(nearest, { color: "#147da8", weight: 5, interactive: false }),
  );
  add(
    $("report"),
    "p",
    "OSM yol çizgisi · Burada görünür bir yaya kesimi seçilmedi. Kaldırım geometrisi ve robot geçişi doğrulanmadı. Yalnızca renkli ağ çizgileri rota hesabına katılır.",
  );
  return true;
}
function clicked(pt: Leaflet.LatLng, e?: Edge) {
  if (corners) {
    if (!corners.length) {
      corners.push(pt);
      box.addLayer(L.circleMarker(pt, { radius: 4 }));
      hint("Karşı köşeyi seçin");
      return;
    }
    area = L.latLngBounds(corners[0], pt);
    corners = null;
    box.clearLayers();
    hint();
    box.addLayer(
      L.rectangle(area, {
        interactive: false,
        color: "#008674",
        fillOpacity: 0.08,
        weight: 2,
        dashArray: "5 6",
      }),
    );
    open("analytics", "Alan analizi");
    stats();
    return;
  }
  if (panel === "planner") {
    pick(pt);
    return;
  }
  if (e) void inspect(e);
  else if (!street(pt)) close();
  stats();
}
function spec() {
  const p = profile();
  $("spec").replaceChildren();
  for (const [k, v] of [
    ["Genişlik", fmt(p.width_m * 100) + " cm"],
    ["Azami eğim", "%" + fmt(p.max_abs_slope_pct)],
    ["Basamak", fmt(p.max_step_m * 100) + " cm"],
  ]) {
    const div = add($("spec"), "div", k);
    add(div, "strong", v);
  }
}
function profileName(p: RobotProfile) {
  const name =
    p.id === "narrow_robot_v1"
      ? "Dar kaldırım robotu"
      : p.id === "wider_robot_v1"
        ? "Geniş yük robotu"
        : p.name;
  return name + (p.source_type === "hypothetical" ? " · Hipotetik" : " · Belgeli");
}
function addProfile(p: RobotProfile) {
  select("profile").add(new Option(profileName(p), p.id));
}
async function load(name: string, keep = false, requested = "") {
  if (panel === "ai" || panel === "archive") close();
  const token = ++generation;
  cameras.clearLayers();
  cameraVersion++;
  if (panel === "lake" || panel === "compare") close();
  const old = current,
    was = panel;
  $("matches").replaceChildren();
  field("search").value = "";
  ready = false;
  $("extra").hidden = true;
  updateElevation();
  edges = [];
  clearRoute();
  network.clearLayers();
  inspection++;
  if (!keep) {
    close();
    resetArea();
    context = undefined;
    draw();
    field("city").value = name;
    const menu = select("district");
    menu.replaceChildren(new Option("Tüm ilçeler", ""));
    for (const [label] of sorted(atlas.districts[name] ?? []))
      menu.add(new Option(label, label));
    menu.disabled = menu.length === 1;
    if (mobile()) filters(false);
  }
  const choices = Object.keys(cities).filter(k => cities[k].name === name).sort();
  const regions = select("region");
  const preferred = keep ? dataset : requested;
  dataset = choices.includes(preferred) ? preferred : (choices[0] ?? "");
  regions.replaceChildren(...choices.map(k => new Option(cities[k].region ?? "Merkez pilotu", k)));
  regions.hidden = choices.length < 2;
  regions.value = dataset;
  $("archive").hidden = dataset !== pilot;
  $("pilot").hidden = !!dataset;
  $("scope").textContent = name ? "Bu ilde yaya ağı paketi yok." : "";
  stats();
  if (!dataset) {
    const pt = atlas.places.find((p) => p[0] === name);
    if (pt) {
      focus([pt[1], pt[2]], 8);
      hint("Bu ilde yaya ağı paketi yok.");
    } else country();
    return;
  }
  if (!keep) {
    fit(cityBounds());
    hint();
  }
  $("scope").textContent = "Yaya ağı yükleniyor…";
  try {
    const q = new URLSearchParams({
      dataset_id: dataset,
      profile_id: profile().id,
    });
    const [data, ctx] = await Promise.all([
      requestJson<{ segments: Edge[]; local_layer?: boolean }>("/v1/map/network?" + q),
      context ??
        requestJson<Context>(
          "/v1/map/context?dataset_id=" + encodeURIComponent(dataset),
        ),
    ]);
    if (token !== generation) return;
    edges = data.segments;
    $("lake").hidden = !data.local_layer;
    context = ctx;
    ready = true;
    void loadCameras();
    $("extra").hidden = false;
    $("dsm-label").hidden = dataset !== pilot;
    updateElevation();
    draw(ctx);
    paint();
    $("scope").textContent = fmt(edges.length) + " kesim · OSM pilot alanı";
    if (keep && was === "inspect" && old && current === old) {
      const e = edges.find((x) => x.id === old);
      if (e) void inspect(e);
    }
    stats();
  } catch (err) {
    if (token === generation) {
      $("scope").textContent = "Ağ yüklenemedi.";
      error(err);
    }
  }
}
function sorted(items: Place[]) {
  return [...items].sort((a, b) => a[0].localeCompare(b[0], "tr"));
}
function district(name: string) {
  const pt = atlas.districts[field("city").value]?.find((p) => p[0] === name);
  if (!pt) {
    if (dataset) fit(cityBounds());
    else void load(field("city").value);
    return;
  }
  const point: XY = [pt[1], pt[2]];
  resetArea();
  close();
  if (mobile()) filters(false);
  if (dataset && cityBounds().contains(point)) {
    focus(point, 16);
    hint("İlçe odağı · Görünen ağla sınırlı");
  } else {
    focus(point, 9);
    hint("Bu ilçe merkezinde pilot veri yok.");
  }
}
function normalized(s: string) {
  return s
    .toLocaleLowerCase("tr")
    .normalize("NFD")
    .replace(/\p{M}/gu, "")
    .replaceAll("ı", "i");
}
function search() {
  const list = $("matches");
  list.replaceChildren();
  const q = normalized(field("search").value.trim());
  if (!q) return;
  function result(text: string, fn: () => void) {
    if (list.childElementCount >= 7 || !normalized(text).includes(q)) return;
    add(list, "button", text).onclick = () => {
      list.replaceChildren();
      field("search").value = "";
      fn();
    };
  }
  for (const [n] of atlas.places) result(n, () => void load(n));
  for (const [n, items] of Object.entries(atlas.districts))
    for (const [d] of items)
      if (normalized(d).includes(q))
        result(d + " · " + n, async () => {
          await load(n);
          if (field("city").value === n) {
            field("district").value = d;
            district(d);
          }
        });
  for (const [n, pt] of Object.entries(context?.places ?? {}))
    result(n, () => {
      close();
      resetArea();
      if (mobile()) filters(false);
      focus(pt, 17);
      markers.addLayer(pin(pt, n, "marker"));
    });
  if (!list.childElementCount)
    add(
      list,
      "small",
      context
        ? "Pilot dizininde eşleşme yok."
        : "Sokak ve adres için Eskişehir pilotunu açın.",
    );
}
function clearRoute() {
  points = [];
  markers.clearLayers();
  highlights.clearLayers();
  routeVersion++;
  $("points").textContent = "A · Başlangıç seçin";
  $("results").replaceChildren();
  $("route-profile-compare").replaceChildren();
}
function planner() {
  if (!ready) {
    hint("Önce Eskişehir pilotunu açın");
    return;
  }
  close();
  open("planner", "Rota planla");
  stats();
  $("sample").hidden = dataset !== pilot;
}
function pick(pt: Leaflet.LatLng) {
  let best = 80,
    pair: [string, XY] | undefined;
  for (const e of edges) {
    if (!lines.has(e.id)) continue;
    for (const [key, pos] of [
      [e.a, e.path[0]],
      [e.b, e.path.at(-1)!],
    ] as [string, XY][]) {
      const delta = pt.distanceTo(pos);
      if (delta < best) {
        best = delta;
        pair = [key, pos];
      }
    }
  }
  if (!pair) {
    hint("Görünür ağa 80 m içinde bir nokta seçin");
    return;
  }
  if (points.length === 2) clearRoute();
  if (points[0]?.[0] === pair[0]) {
    hint("Farklı bir düğüm seçin");
    return;
  }
  hint();
  points.push(pair);
  const letter = points.length === 1 ? "A" : "B";
  markers.addLayer(pin(pair[1], letter, "marker"));
  $("points").textContent =
    points
      .map(
        ([, pt], i) =>
          (i ? "B" : "A") + " · " + pt.map((n) => n.toFixed(5)).join(", "),
      )
      .join("\n") + (points.length === 1 ? "\nB · Varış seçin" : "");
}
async function plan() {
  const out = $("results"),
    token = ++routeVersion;
  highlights.clearLayers();
  out.replaceChildren();
  $("route-profile-compare").replaceChildren();
  if (points.length !== 2) {
    out.textContent = "İki uç seçin.";
    return;
  }
  if (!field("rate").checkValidity()) {
    out.textContent = "Tüketim değerini kontrol edin.";
    return;
  }
  const mode = field("mode").value;
  const ranking = field("ranking").value;
  out.textContent = "Hesaplanıyor…";
  try {
    const data = await requestJson<{ candidates: Candidate[] }>(
      "/v1/routes/alternatives",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          dataset_id: dataset,
          profile_id: profile().id,
          start_node: points[0][0],
          end_node: points[1][0],
          mode,
          ranking,
          max_candidates: 3,
          wh_per_km: Number(field("rate").value) || null,
        }),
      },
    );
    if (token !== routeVersion) return;
    const strict = mode === "strict";
    out.replaceChildren();
    add(
      out,
      "p",
      strict
        ? "Katı mod · Model uyumu güvenlik garantisi vermez."
        : "Keşif · Doğrulanmamış güzergâhlar. Güvenli geçiş garantisi yok.",
    );
    if (!data.candidates.length)
      add(out, "strong", "Bu modda bağlantı bulunamadı.");
    if (data.candidates.length && (ranking === "risk" || ranking === "coverage"))
      add(out, "small", "Eksik kanıt mesafe boyunca toplanır. Doğrulanmamış kesimler tam eksik sayılır. " +
        (ranking === "risk" ? "Model riski ayrıca uygunluk puanını kullanır. Olasılık değildir." : ""));
    if (data.candidates.length && profile().battery_wh != null)
      add(
        out,
        "small",
        "Profil bataryası " +
          profile().battery_wh +
          " Wh · Başlangıç şarjı ve rezerv doğrulanmadı.",
      );
    const byId = new Map(edges.map((e) => [e.id, e]));
    function show(c: Candidate, button: HTMLElement) {
      highlights.clearLayers();
      for (const b of out.querySelectorAll("button"))
        b.classList.toggle("selected", b === button);
      frameRoute(c.segment_ids.flatMap((id) => byId.get(id)!.path));
      for (const id of c.segment_ids)
        highlights.addLayer(
          L.polyline(byId.get(id)!.path, {
            weight: 6,
            color: "#3055da",
            interactive: false,
            dashArray: strict ? undefined : "10 5",
          }),
        );
    }
    for (const c of data.candidates) {
      const button = add(
        out,
        "button",
        c.rank +
          ". rota · " +
          dist(c.length_m) +
          " · " +
          (c.estimated_wh == null
            ? "Tüketim girilmedi"
            : fmt(c.estimated_wh) + " Wh"),
      );
      add(
        button,
        "small",
        "Doğrulanmamış " +
          dist(c.unverified_m) +
          " · Belirsiz " +
          dist(c.uncertain_m) +
          " · Darboğaz " +
          (c.bottleneck_ids.join(", ") || "—"),
      );
      if (ranking === "risk" || ranking === "coverage")
        add(button, "small", (ranking === "risk" ? "Model risk maliyeti · " : "Kanıt eksiği maliyeti · ") +
          fmt(c.search_cost));
      if (c.segment_ids.some((id) => byId.get(id)?.shared))
        add(button, "small", "Ortak yaya ve bisiklet yolu içerir.");
      button.onclick = () => show(c, button);
      if (c === data.candidates[0]) show(c, button);
    }
    const excluded = edges.filter(
      (e) => e.status === "blocked" || (strict && e.status === "unknown"),
    );
    add(
      out,
      "small",
      "Tüm pilot ağında " +
        fmt(excluded.length) +
        " kesim dışlandı. Eksik bağlantılar da rotayı engelleyebilir. Ayrıntı için kesimi inceleyin.",
    );
    const reasons = new Set(
      excluded.flatMap((e) => (e.blocked.length ? e.blocked : e.missing)),
    );
    add(out, "small", [...reasons].map(reason).join(" · "));
  } catch (err) {
    if (token === routeVersion) out.textContent = String(err);
  }
}
async function compareRoutesAcrossProfiles() {
  const out = $("route-profile-compare"),
    token = ++routeVersion;
  out.replaceChildren();
  if (points.length !== 2) {
    out.textContent = "İki uç seçin.";
    return;
  }
  if (!field("rate").checkValidity()) {
    out.textContent = "Tüketim değerini kontrol edin.";
    return;
  }
  const active = profile();
  const profileIds = [
    active.id,
    ...profiles.filter((p) => p.id !== active.id).slice(0, 7).map((p) => p.id),
  ];
  if (profileIds.length < 2) {
    out.textContent = "Karşılaştırma için en az iki robot profili gerekir.";
    return;
  }
  out.textContent = "Profiller aynı rotada değerlendiriliyor…";
  try {
    const data = await requestJson<RouteComparePayload>("/v1/routes/compare", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        dataset_id: dataset,
        profile_ids: profileIds,
        start_node: points[0][0],
        end_node: points[1][0],
        mode: field("mode").value,
        ranking: field("ranking").value,
        max_candidates: 3,
        wh_per_km: Number(field("rate").value) || null,
      }),
    });
    if (token !== routeVersion) return;
    out.replaceChildren();
    const wrap = document.createElement("div");
    wrap.className = "route-compare-wrap";
    wrap.tabIndex = 0;
    wrap.setAttribute("role", "region");
    wrap.setAttribute("aria-labelledby", "route-compare-caption");
    const table = document.createElement("table");
    table.className = "route-compare-grid";
    const caption = document.createElement("caption");
    caption.id = "route-compare-caption";
    caption.textContent =
      "Profil rota karşılaştırması · " +
      (data.mode === "strict" ? "Katı mod" : "Keşif · doğrulanmamış");
    table.append(caption);
    const thead = document.createElement("thead");
    const hr = thead.insertRow();
    for (const label of ["Profil", "Durum", "Mesafe", "Doğrulanmamış", "Darboğaz", "Enerji"]) {
      const th = document.createElement("th");
      th.scope = "col";
      th.textContent = label;
      hr.append(th);
    }
    table.append(thead);
    const tbody = document.createElement("tbody");
    for (const row of formatRouteComparisonRows(data)) {
      const tr = tbody.insertRow();
      const th = document.createElement("th");
      th.scope = "row";
      th.textContent = profileName({ id: row.profileId, name: row.profileName } as RobotProfile);
      tr.append(th);
      for (const value of [
        row.statusText,
        row.distanceText,
        row.unknownText,
        row.bottleneckText,
        row.energyText,
      ]) {
        tr.insertCell().textContent = value;
      }
    }
    table.append(tbody);
    wrap.append(table);
    out.append(wrap);
    if (data.comparison.length_span_m != null)
      add(out, "small", "Mesafe farkı · " + dist(data.comparison.length_span_m));
    if (data.comparison.energy_span_wh != null)
      add(out, "small", "Enerji farkı · " + fmt(data.comparison.energy_span_wh) + " Wh");
    add(out, "small", "Model karşılaştırmasıdır; geçiş onayı vermez.");
    const download = document.createElement("button");
    download.type = "button";
    download.id = "compare-routes-export";
    download.textContent = "Karşılaştırmayı indir (.json)";
    download.onclick = () => {
      const link = document.createElement("a");
      link.download = "RobotReady-rota-karsilastirma.json";
      link.href = URL.createObjectURL(
        new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
      );
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    };
    out.append(download);
  } catch (err) {
    if (token === routeVersion) out.textContent = String(err);
  }
}
function choices(out: HTMLElement, near: Nearby, choose: (e: Edge) => void) {
  if (near.location_available === false) {
    add(
      out,
      "p",
      "GPS kaydı yok. Haritada kesimi açarak elle seçim yapabilirsiniz.",
    );
    return;
  }
  add(
    out,
    "p",
    near.count +
      " kesim 25 m içinde. En yakın 10 sonuç gösterilir. Otomatik eşleştirme yapılmaz.",
  );
  for (const match of near.candidates) {
    const edge = edges.find((e) => e.id === match.segment_id);
    if (!edge) continue;
    const button = add(
      out,
      "button",
      dist(match.distance_m) +
        " · " +
        (edge.name || "Yaya yolu") +
        " · " +
        edge.id.replace("OSM_W_", ""),
    );
    button.className = "photo-choice";
    button.onclick = () => choose(edge);
  }
}
function sourceLink(out: HTMLElement, title: string, url: string) {
  const link = add(out, "a", title) as HTMLAnchorElement;
  link.href = url;
  link.target = "_blank";
  link.rel = "noopener noreferrer";
}
function showArchive(records: Photo[], selected?: Photo) {
  open("archive", "Fotoğraf arşivi");
  stats();
  const out = $("report");
  add(
    out,
    "small",
    "Wikimedia Commons · Tarihsel kamera konumları. Fotoğraflar ve tahminler bugünkü geçişi doğrulamaz.",
  );
  if (!records.length) {
    add(out, "p", "Bu alan için kayıt yok.");
    return;
  }
  for (const row of records) {
    if (selected && row !== selected) continue;
    const point: XY = [row.lat, row.lon];
    const view = () => showArchive(records, row);
    markers.addLayer(
      pin(point, String(records.indexOf(row) + 1), "archive-pin", view),
    );
    if (!selected) {
      const btn = add(
        out,
        "button",
        records.indexOf(row) + 1 + ". " + row.title,
      );
      btn.className = "photo-row";
      const thumb=document.createElement("img");
      thumb.alt="";
      thumb.loading="lazy";
      thumb.src="/assets/atlas/commons/"+row.page+".jpg";
      btn.prepend(thumb);
      add(btn, "small", row.date + " · " + row.nearby.count + " yakın kesim");
      btn.onclick = view;
    }
  }
  if (!selected) {
    frameRoute(records.map((r) => [r.lat, r.lon]));
    return;
  }
  const row = selected,
    pos: XY = [row.lat, row.lon];
  const circle = L.circle(pos, {
    radius: 25,
    interactive: false,
    color: "#007b73",
    weight: 2,
  });
  highlights.addLayer(circle);
  frameRoute([
    pos,
    [pos[0] + 0.0002, pos[1] + 0.00025],
    [pos[0] - 0.0002, pos[1] - 0.00025],
  ]);
  add(out, "button", "Arşive dön").onclick = () => showArchive(records);
  const image=add(out,"img","") as HTMLImageElement;
  image.id="commons-preview";
  image.src="/assets/atlas/commons/"+row.page+".jpg";
  image.alt=row.title;
  add(out, "h3", row.title);
  add(out, "p", row.date + " · " + row.author);
  sourceLink(
    out,
    "Fotoğrafı Commons’ta aç",
    "https://commons.wikimedia.org/?curid=" + row.page,
  );
  sourceLink(
    out,
    " · " + row.license,
    row.licenseUrl.replace(/^http:/, "https:"),
  );
  const v = row.vision;
  const counts = new Map<string, number>();
  for (const item of v.objects)
    counts.set(item.label, (counts.get(item.label) ?? 0) + 1);
  add(
    out,
    "p",
    "Kayıtlı YOLOS tahminleri · " +
      ([...counts].map(([k, n]) => k + " × " + n).join(", ") ||
        "Algılama yok. Bu, yolun boş olduğunu göstermez."),
  );
  const details = add(out, "details", "");
  add(details, "summary", "Model, kaynak ve güven değerleri");
  add(
    details,
    "small",
    v.model + " · " + v.revision + " · " + v.license + " · " + v.timestamp,
  );
  add(details, "small", v.uncertainty);
  add(
    details,
    "small",
    v.objects.map((o) => o.label + " " + o.score.toFixed(2)).join(", "),
  );
  choices(out, row.nearby, (e) => void inspect(e));
}
async function archive() {
  const token = ++inspection;
  try {
    const records = await requestJson<Photo[]>(
      "/v1/map/photo-archive?" + new URLSearchParams({ dataset_id: dataset }),
    );
    if (token === inspection) showArchive(records);
  } catch (err) {
    if (token === inspection) error(err);
  }
}
let target: Edge | undefined,
  photoVersion = 0;
function invalidatePhoto() {
  photoVersion++;
  $("output").replaceChildren();
  $("attach").hidden = true;
  $("attach").onclick = null;
}
let gpsSelected = false;
function targetEdge(e?: Edge, viaGps = false) {
  gpsSelected = viaGps;
  target = e;
  invalidatePhoto();
  highlights.clearLayers();
  $("target").textContent = e
    ? "Elle seçilen kesim · " +
      (e.name ?? "") +
      " " +
      e.id +
      " · Görselin bu kesime ait olduğunu kontrol edin."
    : "Kesim seçilmedi.";
  if (e) {
    frameRoute(e.path);
    highlights.addLayer(
      L.polyline(e.path, { interactive: false, color: "#1975c6", weight: 8 }),
    );
  }
}
async function nearby() {
  const file = field("photo").files?.[0],
    out = $("choices");
  out.replaceChildren();
  targetEdge();
  if (!file || file.size > 5242880) {
    out.textContent = "En fazla 5 MB fotoğraf seçin.";
    return;
  }
  const token = photoVersion;
  try {
    const result = await matchPhoto(dataset, file);
    if (token !== photoVersion) return;
    choices(out, result, (e) => {
      targetEdge(e, true);
      out.replaceChildren();
    });
  } catch (err) {
    if (token === photoVersion) out.textContent = String(err);
  }
}
async function vision(edge?: Edge) {
  open("ai", "Görüntü analizi");
  stats();
  const out = $("output"),
    token = inspection;
  targetEdge(edge);
  $("association").hidden = true;
  ($("run") as HTMLButtonElement).disabled = true;
  try {
    const status = await fetchVisionStatus();
    if (token !== inspection) return;
    $("association").hidden = !ready || status.public_demo;
    const providers = [
      status.detector_provider,
      status.depth_provider,
      status.real_provider,
    ];
    for (const [i, opt] of [...select("model").options].entries())
      opt.disabled = !providers[i].available;
    select("model").selectedIndex = providers.findIndex((p) => p.available);
    ($("run") as HTMLButtonElement).disabled = !field("model").value;
    out.textContent = field("model").value
      ? "En fazla 5 MB · Kalıcı kayıt yok."
      : "Gerçek model kullanılamıyor.";
  } catch (err) {
    out.textContent = String(err);
  }
}
async function run() {
  invalidatePhoto();
  const token = photoVersion,
    edge = target;
  const file = field("photo").files?.[0],
    out = $("output");
  if (!file || file.size > 5242880) {
    out.textContent = "En fazla 5 MB bir görsel seçin.";
    return;
  }
  out.textContent = "Analiz ediliyor…";
  try {
    const r = await postVisionAnalyze(
      file,
      field("model").value as "real" | "depth" | "detector",
    );
    if (token !== photoVersion) return;
    if (edge && !r.is_mock) {
      const note = summary(r);
      $("attach").hidden = false;
      $("attach").onclick = () => {
        if (token !== photoVersion) return;
        notes.set(dataset + "/" + edge.id, note);
        void inspect(edge);
        stats();
      };
    }
    out.textContent = r.model_id + " · " + fmt(r.inference_time_ms) + " ms";
    if (r.overlay_png) {
      const img = add(out, "img", "") as HTMLImageElement;
      img.src = "data:image/png;base64," + r.overlay_png;
      img.alt = "Model tahminleri";
    }
    add(out, "small", r.uncertainty_note + " · " + r.weight_license);
  } catch (err) {
    if (token === photoVersion) out.textContent = String(err);
  }
}
async function init() {
  filters(!mobile());
  $("show").onclick = () => filters(true);
  $("hide").onclick = () => filters(false);
  country();
  buildLegend();
  $("compare").onclick = compareProfiles;
  $("leads").onclick = leads;
  $("coverage-on").onchange = () => {
    const on = field("coverage-on").checked;
    field("leads-on").disabled = on;
    $("coverage-note").hidden = !on;
    paint();
  };
  $("leads-on").onchange = paint;
  $("dsm").onchange = updateElevation;
  const [tr, packs, robots] = await Promise.all([
    requestJson<Atlas>("/assets/atlas/tr.json"),
    requestJson<Record<string, Pack>>("/v1/map/cities"),
    fetchProfiles(),
  ]);
  atlas = tr;
  cities = packs;
  profiles = robots.profiles;
  if (robots.filename_inventory) setupInventory(map, {
    fit, focus,
    hideFilters: () => { if (mobile()) filters(false); },
    show: title => {
      open("inventory", title);
      const token = inspection;
      return () => inspection === token && panel === "inventory";
    },
    dismiss: () => { if (panel === "inventory") close(); },
  });
  draw = backdrop(map, atlas, (n) => void load(n));
  for (const [n] of sorted(atlas.places)) select("city").add(new Option(n, n));
  profiles.forEach(addProfile);
  spec();
  $("new").hidden = robots.profile_storage === "read_only";
  $("new").onclick = () => {
    open("create", "Robot profili oluştur");
    stats();
    editProfile(profile(), (p) => {
      profiles.push(p);
      addProfile(p);
      field("profile").value = p.id;
      close();
      spec();
      void load(field("city").value, true);
    });
  };
  $("profile").onchange = () => {
    spec();
    if (dataset) void load(field("city").value, true);
  };
  $("search").oninput = search;
  $("search").onkeydown = (e) => {
    if (e.key === "Enter") $("matches").querySelector("button")?.click();
  };
  $("region").onchange = () => void load(field("city").value, false, field("region").value);
  $("city").onchange = () => void load(field("city").value);
  $("district").onchange = () => district(field("district").value);
  $("metro").onclick = () => {
    if (mobile()) filters(false);
    fit([[39.68, 30.27], [39.89, 30.72]]);
  };
  $("pilot").onclick = () => void load("Eskişehir");
  $("theme").onclick = () => {
    document.body.classList.toggle("dark");
    draw(context);
  };
  $("plus").onclick = () => map.zoomIn();
  $("minus").onclick = () => map.zoomOut();
  $("home").onclick = () => {
    close();
    stats();
  };
  $("reset").onclick = () => void load("");
  $("fit").onclick = () => {
    resetArea();
    if (dataset) fit(cityBounds());
    else country();
  };
  $("area").onclick = () => {
    if (!ready) {
      hint("Önce Eskişehir pilotunu açın");
      return;
    }
    close();
    resetArea();
    corners = [];
    hint("Analiz alanının ilk köşesini seçin");
  };
  $("analytics").onclick = () => {
    open("analytics", "Alan analizi");
    stats();
  };
  $("close").onclick = () => {
    close();
    stats();
  };
  $("vision").onclick = () => void vision();
  $("archive").onclick = archive;
  $("nearby").onclick = nearby;
  $("photo").onchange = () => {
    invalidatePhoto();
    $("choices").replaceChildren();
    if (gpsSelected || !field("photo").files?.length) targetEdge();
  };
  $("model").onchange = invalidatePhoto;
  $("run").onclick = run;
  $("route").onclick = async () => {
    if (!ready) await load("Eskişehir");
    if (ready) planner();
  };
  $("plan").onclick = plan;
  $("compare-routes").onclick = compareRoutesAcrossProfiles;
  $("clear").onclick = clearRoute;
  $("rate").oninput = $("ranking").onchange = $("mode").onchange = () => {
    routeVersion++;
    highlights.clearLayers();
    $("results").replaceChildren();
  };
  $("sample").onclick = () => {
    clearRoute();
    const pair: XY[] = [
      [39.7708628, 30.5154564],
      [39.7708922, 30.5114446],
    ];
    frameRoute(pair);
    for (const p of pair) pick(L.latLng(p));
  };
  map.on("click", (e) => clicked(e.latlng));
  map.on("moveend", stats);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      close();
      resetArea();
      $("matches").replaceChildren();
    }
  });
  if (robots.panorama_trial) {
    field("lake-on").checked = true;
    await load("Eskişehir", false, pilot);
    if (ready && dataset === pilot)
      hint(robots.surface_trial
        ? "SegFormer · Mavi kamerayı açın, açı seçin ve Yüzey sınıfları katmanına bakın."
        : "Panorama denemesi · Mavi kamera noktasını seçin. Yapay zekâ kapalı.");
  }
}

type Camera = { reviewed_views?: number; street_count?: number | null; id: number; lat: number; lon: number; status: string };
const reviewLabels: Record<string, string> = {
  panorama: "360° çekim birden çok yolu kapsayabilir. Tek bir kesime otomatik bağlanmaz.",
  missing_position: "Konum bilgisi eksik.",
  outside_pack: "Kamera seçili bölgenin dışında.",
  no_nearby_edge: "Pilot ağda yakın bir yaya kesimi bulunamadı.",
  missing_accuracy: "GPS hata payı bilinmiyor.",
  low_accuracy: "GPS hata payı 10 metreyi aşıyor.",
  too_far: "En yakın kesim, konum hata payının 2 metreden fazla dışında.",
  near_boundary: "Bölge sınırı yakınında başka yollar eksik olabilir.",
  competing_edges: "Birden fazla kesim bu konumla eşleşebilir.",
  missing_heading: "Kameranın baktığı yön bilinmiyor.",
  heading_mismatch: "Kamera yönü ile yol ekseni arasındaki fark 35° üzerinde.",
  steep_pitch: "Kamera eğimi 55° üzerinde.",
  junction: "En yakın kesim bir kavşağa bağlı.",
  centerline: "Yol çizgisi ayrı bir yaya güzergâhı göstermiyor.",
  side_conflict: "Kaldırım tarafı ile görüntü kaydı uyuşmuyor.",
};
type StreetContext = {
  radius_m: number; count: number; incomplete: boolean;
  candidates: {way: string; name: string; distance_m: number; line: XY[]}[];
};
type StreetNote = {
  revision: number; way: string | null; side: string | null;
  decision: "visible" | "not_visible" | "uncertain" | "reset"; created: string;
};
type Annotation = {version: string; notes: Record<number, StreetNote>};
const noteLabels = {visible: "Kaldırım görünüyor", not_visible: "Görünmüyor", uncertain: "Belirsiz", reset: "İncelenmedi"};
const sideLabels: Record<string, string> = {N:"Kuzey", NE:"Kuzeydoğu", E:"Doğu", SE:"Güneydoğu",
  S:"Güney", SW:"Güneybatı", W:"Batı", NW:"Kuzeybatı"};

function noteEditor(box: HTMLElement, id: number, yaw: number, annotation: Annotation,
                    streets: StreetContext, angle: HTMLSelectElement) {
  box.id = "street-review";
  add(box, "h3", yaw + "° · İnceleme notu");
  const saved = add(box, "p", "");
  const target = add(box, "small", "");
  const field = (label: string, name: string, placeholder: string) => {
    const el = add(add(box, "label", label), "select", "") as HTMLSelectElement;
    el.id = name;
    el.add(new Option(placeholder, ""));
    return el;
  };
  const decision = field("Bu açıda kaldırım", "note-decision", "Gözlemini seç");
  for (const [value, text] of Object.entries(noteLabels))
    if (value !== "reset") decision.add(new Option(text, value));
  const side = field("Yolun haritadaki tarafı", "note-side", "Bilinmiyor");
  for (const [value, text] of Object.entries(sideLabels)) side.add(new Option(text, value));
  add(box, "small", "Üst taraf kuzeydir. Fotoğraftaki sağ ve sol yönü kullanma. Emin değilsen tarafı boş bırak.");
  const submit = add(box, "button", "Notu kaydet") as HTMLButtonElement;
  submit.className = "primary";
  const reset = add(box, "button", "Notu kaldır") as HTMLButtonElement;
  const status = add(box, "small", "");
  status.setAttribute("role", "status");
  let way: string | null = null;
  let busy = false;
  function refresh() {
    target.textContent = way ? "Seçilen sokak · " + streetName(way) : "Sokak belirsiz · Not yalnızca bu açıya yazılır.";
    side.disabled = busy || !way || decision.value !== "visible";
    if (!way || decision.value !== "visible") side.value = "";
    decision.disabled = busy;
    clear.hidden = !way;
    box.parentElement?.querySelectorAll<HTMLButtonElement>("#street-context button").forEach(b => b.disabled = busy);
    submit.disabled = busy || !decision.value;
    reset.disabled = busy;
  }
  function streetName(key: string) {
    return (streets.candidates.find(s => s.way === key)?.name || "Adsız yol") + " · #" + key;
  }
  function render() {
    const current = annotation.notes[yaw];
    const active = current && current.decision !== "reset";
    saved.textContent = active ? [noteLabels[current.decision], current.way ? streetName(current.way) : "Sokak belirsiz",
      current.side ? sideLabels[current.side] : "Taraf bilinmiyor", new Date(current.created).toLocaleString("tr-TR")].join(" · ") : "Bu açıya not eklenmedi.";
    reset.hidden = !active;
    decision.value = active ? current.decision : "";
    way = current?.way ?? null;
    side.value = current?.side ?? "";
    const option = Array.from(angle.options).find(o => o.value === String(yaw));
    if (option) option.text = yaw + "°" + (active ? " · " + noteLabels[current.decision] : "");
    refresh();
  }
  const selectWay = (chosen: string | null) => {
    if (busy) return;
    if (streets.incomplete) chosen = null;
    if (way !== chosen) side.value = "";
    way = chosen;
    status.textContent = "Kaydetmeden ayrılırsan değişiklikler silinir.";
    refresh();
  };
  function clearWay() {
    const pressed = box.parentElement?.querySelector<HTMLButtonElement>('#street-context button[aria-pressed="true"]');
    if (pressed) pressed.click();
    else selectWay(null);
  }
  const clear = add(box, "button", "Sokağı belirsiz bırak");
  clear.onclick = clearWay;
  decision.onchange = () => selectWay(way);
  side.onchange = () => selectWay(way);
  async function save(remove: boolean) {
    if (busy || (!remove && !decision.value)) return;
    const payload = {image: id, yaw, revision: annotation.notes[yaw]?.revision ?? 0, version: annotation.version,
      decision: remove ? "reset" : decision.value, way: remove ? null : way, side: remove ? null : side.value || null};
    busy = true;
    refresh();
    status.textContent = "Kaydediliyor…";
    try {
      const result = await requestJson<{notes: Annotation["notes"]}>("/v1/lake/street-notes?region=" + encodeURIComponent(dataset), {
        method: "POST", headers: {"X-RobotReady-Local":"1", "Content-Type":"application/json"}, body: JSON.stringify(payload)
      });
      annotation.notes = result.notes;
      busy = false;
      refresh();
      if (remove) clearWay();
      render();
      status.textContent = remove ? "Not kaldırıldı. Geçmiş korundu." : "Bu açıya kaydedildi. Rota değişmedi.";
      void loadCameras();
    } catch {
      status.textContent = "Not kaydedilemedi. Açıyı yeniden açıp izinleri ve kaydı kontrol et.";
    } finally {
      busy = false;
      refresh();
    }
  }
  submit.onclick = () => void save(false);
  reset.onclick = () => void save(true);
  const back = add(box, "button", "Rapora dön");
  back.onclick = () => { if (!busy) void reviewReport(); };
  render();
  return selectWay;
}

function showStreets(out: HTMLElement, streets: StreetContext, camera: XY, pick?: (way: string | null) => void, revisit = false) {
  const section = add(out, "section", "");
  section.id = "street-context";
  add(section, "h3", "OSM sokak adayları · " + streets.radius_m + " m");
  if (streets.incomplete) add(section, "p", "Harita hücresi eksik. Aday listesi eksik olabilir.");
  if (!streets.count && !streets.incomplete)
    add(section, "p", "Bu mesafede ana veya yerel sokak çizgisi bulunamadı.");
  if (!streets.count) return;
  if (revisit) add(section, "small", "Adaylar alfabetik sırada. Çizgiyi haritada kontrol etmek için bir sokağa dokun.");
  else add(section, "small", pick && !streets.incomplete ? "Sokağı seçerek haritada göster. Seçimi inceleme notuyla kaydedebilirsin." :
    "Kameradan çizgiye yaklaşık uzaklık. Seçim yalnızca haritada gösterir. Kaldırım tarafı bilinmiyor.");
  if (streets.count > streets.candidates.length)
    add(section, "small", streets.count + " çizgiden en yakın " + streets.candidates.length + " tanesi gösteriliyor.");
  const choices = revisit ? [...streets.candidates].sort((a,b) =>
    (a.name || "Adsız yol").localeCompare(b.name || "Adsız yol", "tr") || a.way.localeCompare(b.way)) : streets.candidates;
  for (const street of choices) {
    const button = add(section, "button", (street.name || "Adsız yol") + " · " +
      (revisit ? "" : street.distance_m.toLocaleString("tr-TR") + " m · ") + "#" + street.way);
    button.setAttribute("aria-pressed", "false");
    button.onclick = () => {
      streetPreview.clearLayers();
      const active = button.getAttribute("aria-pressed") === "true";
      section.querySelectorAll("button").forEach(b => {
        b.setAttribute("aria-pressed", "false");
        b.style.borderColor = "";
      });
      pick?.(active ? null : street.way);
      if (active) return;
      button.setAttribute("aria-pressed", "true");
      button.style.borderColor = "#8539bf";
      frameRoute([camera, camera]);
      L.polyline(street.line, {color: "#8539bf", dashArray: "8 6", weight: 6, interactive: false,
        renderer: streetRenderer, className: "street-context-line"}).addTo(streetPreview);
      L.circleMarker(camera, {radius: 10, color: "#8539bf", fill: false, interactive: false}).addTo(streetPreview);
    };
  }
}
type View = {
  streets?: StreetContext;
  annotation?: Annotation;
  sidewalk_cues: {yaw: number | null; model_id?: string; fraction?: number; confidence?: number | null;
    review: "visible" | "not_visible" | "uncertain" | null; reviewed_at?: string}[];
  layers: string[];
  advisory?: {status: string; checks: string[]; possible_duplicate: boolean};
  angles: number[];
  yaw: number | null;
  review_reasons: string[];
  segment: string | null;
  preview: string | null;
  candidates: {segment_id: string; distance_m: number}[];
  pose: {lat: number; lon: number; captured: string | null; accuracy_m: number | null};
  models: {id: string; note: string; inferred_at?: string}[];
  obstacles: string[];
  surfaces: string[];
  status: string;
};
const cameras = L.layerGroup().addTo(map);
let cameraVersion = 0;
const association = (status: string) =>
  ({manual: "Elle eşleştirildi", ambiguous: "Belirsiz", candidate: "Aday"} as Record<string,string>)[status] ?? "Eşleşmedi";

function lake<T>(query: Record<string,string>) {
  const params = new URLSearchParams({region: dataset, ...query});
  return requestJson<T>("/v1/lake?" + params, {headers: {"X-RobotReady-Local": "1"}});
}
type TrialReport = {
  summary: {
    groups: Record<"single" | "multiple" | "other", {cameras: number; reviewed: number}>;
    annotated: number; with_side: number; target_per_group: number;
    nearest: {same: number; different: number; tied: number; unspecified: number;
      uncertain: number; agreement: number | null; unavailable: number; single: number};
    sidewalk_cue: {both: number; neither: number; human_only: number; model_only: number; missing: number; uncertain: number};
  };
  revisit: {image: number; yaw: number; count: number}[];
  queue: {image: number; yaw: number; count: number; gap_m: number | null}[];
};

async function revisitStreet(item: TrialReport["revisit"][number]) {
  const {image, yaw} = item;
  open("lake", "Sokak seçimi · #" + image + " · " + yaw + "°");
  const token = inspection, out = $("report");
  const back = () => { add(out, "button", "Kaydetmeden dön").onclick = () => void reviewReport(); };
  const getAngle = (a: number) => lake<View>({image:String(image), yaw:String(a)});
  try {
    const view = await getAngle(yaw);
    if (token !== inspection) return;
    const {annotation, streets, preview} = view;
    const note = annotation?.notes[yaw];
    if (!note || !annotation || !streets || streets.incomplete || streets.count < 2 || !preview ||
        note.way || !["visible", "not_visible"].includes(note.decision)) {
      add(out, "p", "Kayıt değişmiş veya önizleme kullanılamıyor. Raporu yenile.");
      back();
      return;
    }
    const pt: XY = [view.pose.lat, view.pose.lon];
    frameRoute([pt, pt]);
    const picture = (parent: HTMLElement, a: number, data: string) => {
      const img = add(parent, "img", "") as HTMLImageElement;
      img.alt = "Kamera " + image + " · " + a + "°";
      img.style.width = "100%";
      img.src = "data:image/jpeg;base64," + data;
      return img;
    };
    add(out, "p", "Kayıtlı not · " + noteLabels[note.decision]);
    const target = picture(out, yaw, preview);
    target.id = "revisit-image";
    const others = add(out, "details", "") as HTMLDetailsElement;
    add(others, "summary", "Aynı kameranın diğer açılarına bak");
    others.ontoggle = async () => {
      if (!others.open) return;
      others.ontoggle = null;
      add(others, "small", "Yalnızca karşılaştırma için. Seçim üstteki " + yaw + "° açısına kaydedilir. Açılar pusula yönü vermez.");
      for (const a of view.angles.filter(a => a !== yaw)) {
        if (inspection !== token) return;
        const ref = await getAngle(a).catch(() => null);
        if (inspection !== token) return;
        add(others, "small", a + "°" + (ref?.preview ? "" : " · Önizleme yok"));
        if (ref?.preview) picture(others, a, ref.preview);
      }
    };
    let selected: string | null = null;
    let busy = false;
    const status = document.createElement("p");
    status.setAttribute("role", "status");
    const save = document.createElement("button");
    save.id = "save-street";
    save.textContent = "Sokak seçimini kaydet";
    save.className = "primary";
    const update = (way: string | null) => {
      if (busy) return;
      selected = way;
      const picked = streets.candidates.find(c => c.way === way);
      status.textContent = picked ? (picked.name || "Adsız yol") + " · #" + way + " · " + yaw + "°" :
        "Sokağı ayırt edemiyorsan kaydetmeden dön. Eski notun korunur.";
      save.disabled = !picked || !target.naturalWidth;
    };
    showStreets(out, streets, pt, update, true);
    out.append(status, save);
    const cancel = add(out, "button", "Kaydetmeden dön") as HTMLButtonElement;
    cancel.onclick = () => void reviewReport();
    update(null);
    target.onload = () => update(selected);
    target.onerror = () => { save.disabled = true; status.textContent = "Önizleme açılamadı."; };
    save.onclick = async () => {
      if (!selected || busy || !target.naturalWidth) return;
      busy = true;
      save.disabled = cancel.disabled = true;
      out.querySelectorAll<HTMLButtonElement>("#street-context button").forEach(b => b.disabled = true);
      try {
        await requestJson("/v1/lake/street-notes?region=" + encodeURIComponent(dataset), {
          method:"POST", headers:{"X-RobotReady-Local":"1", "Content-Type":"application/json"},
          body:JSON.stringify({image, yaw, decision:note.decision, side:null, way:selected,
            version:annotation.version, revision:note.revision})
        });
        if (token === inspection) {
          void loadCameras();
          void reviewReport();
        }
      } catch {
        status.textContent = "Seçim kaydedilemedi. Raporu yeniden açıp kaydı kontrol et.";
        cancel.disabled = false;
      }
    };
  } catch {
    if (token !== inspection) return;
    add(out, "p", "Kayıtlı açı açılamadı.");
    back();
  }
}

async function reviewReport() {
  open("lake", "İnceleme raporu");
  const token = inspection, out = $("report");
  const loading = add(out, "p", "Notlar okunuyor…");
  try {
    const {summary, queue, revisit = []} = await lake<TrialReport>({review_report:"true"});
    if (token !== inspection) return;
    loading.remove();
    const {groups, nearest, sidewalk_cue: cue} = summary;
    const progress = (g: {cameras: number; reviewed: number}) => g.reviewed + " / " + g.cameras;
    add(out, "small", "Tüm deneme · En az bir notu olan kameralar");
    table(out, {"Tek aday":progress(groups.single), "Çok aday":progress(groups.multiple),
      "Diğer":progress(groups.other), "Notlu açı":summary.annotated, "Taraf belirtilen açı":summary.with_side});
    const goal = summary.target_per_group;
    if (queue.length) {
      add(out, "h3", "Sıradaki inceleme");
      add(out, "small", "Her gruptan " + goal + " kamera hedefi. Önerilen açıdan başlayıp yönü değiştirebilirsin.");
      const next = (parent: HTMLElement, item: TrialReport["queue"][number]) => {
        const desc = item.gap_m == null ? "Tek aday" :
          item.count + " aday · İlk iki mesafe farkı " + fmt(item.gap_m) + " m";
        const button = add(parent, "button", "#" + item.image + " · " + item.yaw + "°");
        add(button, "small", desc);
        button.onclick = () => void cameraView(item.image, item.yaw, undefined, true);
        return button;
      };
      next(out, queue[0]).id = "review-next";
      if (queue.length > 1) {
        const rest = add(out, "details", "");
        add(rest, "summary", "Diğer öneriler (" + (queue.length - 1) + ")");
        for (const item of queue.slice(1)) next(rest, item);
      }
    } else {
      add(out, "p", groups.single.reviewed >= goal && groups.multiple.reviewed >= goal
        ? "İlk inceleme hedefi tamamlandı." : "Önerilebilecek başka notsuz önizleme yok.");
    }
    if (nearest.unspecified) {
      const section = add(out, "section", "");
      section.id = "street-revisit";
      add(section, "h3", "Sokak seçilmemiş açılar · " + nearest.unspecified);
      add(section, "small", "Sadece ayırt edebildiğin sokakları seç. Kaldırım notların değişmez.");
      for (const item of revisit) {
        const button = add(section, "button", "#" + item.image + " · " + item.yaw + "° · " + item.count + " aday");
        button.onclick = () => void revisitStreet(item);
      }
      if (nearest.unspecified > revisit.length)
        add(section, "p", (nearest.unspecified - revisit.length) + " açı için önizleme bulunamadı.");
    }
    add(out, "h3", "En yakın sokakla uyum");
    const compared = nearest.same + nearest.different;
    add(out, "p", nearest.agreement == null ? "Henüz karşılaştırılabilir not yok." :
      nearest.same + " / " + compared + " açı · %" + fmt(nearest.agreement * 100) + " uyum");
    add(out, "small", "Yalnızca çok adaylı, sokak seçilmiş ve kararı belirli açılar karşılaştırılır. Eşit mesafeler hariçtir.");
    table(out, {"Farklı sokak":nearest.different, "Eşit mesafe":nearest.tied,
      "Sokak seçilmedi":nearest.unspecified, "Belirsiz karar":nearest.uncertain,
      "Tek adaylı açı":nearest.single, "Eksik veya adaysız":nearest.unavailable});
    const total = cue.both + cue.neither + cue.model_only + cue.human_only;
    if (total) add(out, "p", "Kaldırım görünürlüğü · " + (cue.both + cue.neither) + " / " + total +
      " açıda insan notu ve model özeti uyumlu. Belirsiz notlar ve eksik özetler hariç.");
    const visual = add(out, "details", "");
    add(visual, "summary", "SegFormer ve kaldırım notları");
    table(visual, {"İkisinde de var":cue.both, "Yalnız insan":cue.human_only,
      "Yalnız model":cue.model_only, "İkisinde de yok":cue.neither,
      "Belirsiz not":cue.uncertain, "Model özeti eksik":cue.missing});
    add(visual, "small", "Model özetinde kaldırım etiketi ve aynı açının görünürlük notu karşılaştırılır. Görünmemesi kaldırımın bulunmadığını göstermez.");
    add(out, "small", "Açılar örtüşebilir. Seçeneklerin sırası incelemeyi etkileyebilir. Bu sayılar doğruluk veya geçiş onayı vermez.");
    const download = add(out, "button", "Sayısal özeti indir (.json)");
    download.id = "review-export";
    download.onclick = () => {
      const link = document.createElement("a");
      link.download = "RobotReady-inceleme.json";
      link.href = URL.createObjectURL(new Blob([JSON.stringify(summary, null, 2)], {type:"application/json"}));
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    };
    add(out, "small", "Dosyada fotoğraf, konum, kamera numarası veya sokak adı bulunmaz.");
  } catch {
    if (token === inspection) loading.textContent = "Rapor açılamadı. İnceleme modunu ve izin kaydını kontrol edin.";
  }
}

const reportButton = add($("lake"), "button", "İnceleme raporu");
reportButton.id = "review-report";
reportButton.className = "link";
reportButton.hidden = true;
reportButton.onclick = () => void reviewReport();

async function cameraView(id: number, yaw?: number, overlay?: string, locate = false) {
  open("lake", "Yerel görüntü · " + id);
  const token = inspection, out = $("report");
  try {
    const view = await lake<View>({image: String(id), ...(overlay ? {overlay} : {}), ...(yaw == null ? {} : {yaw: String(yaw)})});
    if (token !== inspection) return;
    if (view.annotation) {
      if (locate) {
        const pt: XY = [view.pose.lat, view.pose.lon];
        frameRoute([pt, pt]);
      }
      add(out, "button", "Tüm deneme kameraları").onclick = async () => {
        try {
          const all = await lake<{points: Camera[]}>({layer:"cameras"});
          if (inspection === token) cameraList(all.points, "Tüm deneme kameraları");
        } catch {
          if (inspection === token) add(out, "p", "Kamera listesi açılamadı.");
        }
      };
    }
    if (view.angles?.length) {
      const label = add(out, "label", "360° bakış açısı");
      const angle = add(label, "select", "") as HTMLSelectElement;
      angle.id = "panorama-angle";
      angle.add(new Option("Panorama · tüm yönler", ""));
      for (const a of view.angles) {
        const note = view.annotation?.notes[a];
        angle.add(new Option(a + "°" + (note && note.decision !== "reset" ? " · " + noteLabels[note.decision] : ""), String(a)));
      }
      angle.value = String(view.yaw ?? "");
      angle.onchange = () => void cameraView(id, angle.value ? Number(angle.value) : undefined, angle.value ? overlay : undefined);
      const turns = add(out, "div", "");
      for (const step of [-1, 1]) {
        const turn = add(turns, "button", step < 0 ? "← Önceki açı" : "Sonraki açı →");
        turn.onclick = () => {
          const angles = view.angles!;
          const index = yaw == null ? (step < 0 ? 0 : -1) : angles.indexOf(yaw);
          void cameraView(id, angles[(index + step + angles.length) % angles.length], overlay);
        };
      }
      if (yaw != null) angle.focus();
      add(out, "small", "0° görüntünün ortasıdır. Açılar sağa doğru artar. Kuzey yönü bilinmiyor.");
      if (view.yaw == null) add(out, "p", "Yön bazındaki bulguları görmek için bir açı seçin.");
    }
    if (view.layers?.length) {
      const label = add(out, "label", "Görüntü katmanı");
      const layer = add(label, "select", "") as HTMLSelectElement;
      layer.id = "camera-layer";
      layer.add(new Option("Önizleme", ""));
      for (const key of view.layers)
        layer.add(new Option(key === "real" ? "Yüzey sınıfları" : "Nesne kutuları", key));
      layer.value = overlay ?? "";
      layer.onchange = () => void cameraView(id, yaw, layer.value);
      if (overlay != null) layer.focus();
      if (overlay === "real") add(out, "small", "Mavi kaldırım · Mor yol · Sarı basamak · Turuncu olası engel");
      if (overlay && !view.preview) add(out, "small", "Katman dosyası kullanılamıyor.");
    }
    if (view.preview) {
      const img = add(out, "img", "") as HTMLImageElement;
      img.alt = overlay === "real" ? "Yüzey sınıfları" : overlay ? "Nesne kutuları" : "Yerel kamera önizlemesi";
      img.style.maxWidth = "100%";
      img.src = "data:image/jpeg;base64," + view.preview;
    }
    add(out, "p", (view.streets ? "Pilot yaya ağı · " : "") + association(view.status) + " · Kamera konumu geçiş kanıtı değildir.");
    if (view.streets) {
      const box = document.createElement("section");
      const editor = view.annotation && view.yaw != null && view.preview ?
        noteEditor(box, id, view.yaw, view.annotation, view.streets, select("panorama-angle")) : undefined;
      showStreets(out, view.streets, [view.pose.lat, view.pose.lon], editor);
      if (editor) out.appendChild(box);
    }
    const cues = view.sidewalk_cues?.filter(c => yaw == null || c.yaw === yaw) ?? [];
    if (cues.length) {
      const section = add(out, "section", "");
      section.id = "sidewalk-cues";
      add(section, "h3", "Kaldırım incelemesi");
      add(section, "small", "Nokta kamerayı gösterir. Kaldırımın yeri, genişliği ve sürekliliği bilinmiyor.");
      for (const cue of cues) {
        if (cue.yaw != null && yaw == null) {
          const angle = cue.yaw;
          add(section, "button", angle + "° görünümünü aç").onclick = () => void cameraView(id, angle);
        }
        if (cue.model_id && cue.fraction != null) {
          add(section, "p", "SegFormer · Görüntüde kaldırım etiketli piksel oranı " +
            (100 * cue.fraction).toLocaleString("tr-TR", {maximumFractionDigits: 2}) + "%");
          if (cue.confidence != null)
            add(section, "small", "Ortalama model puanı " + cue.confidence.toFixed(3) + " · Kalibre edilmedi");
        }
        const verdict = {visible: "Görünüyor", not_visible: "Görünmüyor", uncertain: "Belirsiz"};
        if (!view.annotation || cue.review)
          add(section, "small", cue.review ? "İnsan incelemesi · " + verdict[cue.review] : "İncelenmedi");
      }
    }
    if (view.advisory) {
      const labels: Record<string, string> = {clearance: "açıklık", level_change: "kot farkı",
        surface: "zemin", occlusion: "görüş engeli"};
      const status: Record<string, string> = {hit: "Benzer sahne", novel: "Yeni inceleme",
        invalid: "Önizleme okunamadı", unavailable: "Yerel yorumlayıcı kullanılamıyor"};
      add(out, "small", status[view.advisory.status] +
        (view.advisory.possible_duplicate ? " · Olası görsel tekrar" : ""));
      if (view.advisory.checks.length) add(out, "p", "Genel kontrol önerileri · " +
        view.advisory.checks.map(key => labels[key]).join(", "));
    }
    if (view.segment) add(out, "small", "İlişkili kesim · " + view.segment);
    if (view.review_reasons?.length) {
      add(out, "h3", "Konum kontrolü");
      const flags = add(out, "ul", "");
      flags.id = "location-reasons";
      for (const flag of view.review_reasons)
        add(flags, "li", reviewLabels[flag] ?? "Konumu elle inceleyin.");
    }
    table(out, {"Çekim": view.pose.captured, "GPS hatası (m)": view.pose.accuracy_m});
    if (!view.angles?.length || view.yaw != null) table(out, {
      "Yüzey ipuçları": view.surfaces.join(", ") || null,
      "Olası engeller": view.obstacles.join(", ") || null});
    for (const m of view.models) add(out, "small", m.id + " · " + m.note + (m.inferred_at ? " · Analiz " + new Date(m.inferred_at).toLocaleString("tr-TR") : ""));
    add(out, "h3", "Yakındaki kesimler");
    for (const c of view.candidates) {
      const edge = edges.find(e => e.id === c.segment_id);
      if (!edge) continue;
      const button = add(out, "button", edge.id + " · " + dist(c.distance_m));
      button.onclick = () => { focus(edge.path[0], 18); void inspect(edge); };
    }
  } catch {
    if (token === inspection) add(out, "p", "Yerel önizlemeye erişilemiyor.");
  }
}
async function segmentImages(out: HTMLElement, segment: string, token: number) {
  try {
    const data = await lake<{conflict: boolean; truncated: boolean;
      profile_review: {required_width_m: number; max_step_m: number};
      items: {id: number; association: string; stale: boolean | null; checks: string[];
        terrain_flags: string[]; obstacles: string[]; surfaces: string[]}[]}>({segment, profile_id: profile().id});
    if (token !== inspection || !data.items.length) return;
    add(out, "h3", "Yerel gözlemler");
    add(out, "small", "Puanı ve rotayı değiştirmez." +
      (data.truncated ? " Son 20 kayıt incelendi." : "") +
      (data.conflict ? " Gözlemler çelişiyor." : ""));
    const review = data.profile_review;
    const limits = add(out, "p", profile().name + " · Gerekli açıklık " + review.required_width_m +
      " m · Azami basamak " + review.max_step_m + " m");
    limits.id = "review-limits";
    add(out, "small", "Görüntüden fiziksel uygunluk bilinmiyor. Aşağıdakiler kontrol önerileridir.");
    for (const item of data.items) {
      const checks: Record<string, string> = {width: "Engel çevresindeki açıklığı ölçün",
        step: "Basamak yüksekliğini ölçün", terrain: "Profil ile çelişebilen yüzey · " + item.terrain_flags.join(", "),
        alignment: "Kesimi ve bakış yönünü doğrulayın", date: "Çekim tarihini doğrulayın"};
      const cues = [...item.surfaces, ...item.obstacles];
      if (cues.length) add(out, "p", "Olası sınıflar · " + cues.join(", "));
      for (const key of item.checks) add(out, "small", checks[key]);
      const age = item.stale === null ? "Tarih yok" : item.stale ? "Tarihi kontrol edin" : "Son bir yıl";
      add(out, "button", association(item.association) + " · " + age).onclick =
        () => void cameraView(item.id);
    }
  } catch {
    if (token === inspection) add(out, "small", "Yerel gözlem dizini kullanılamıyor.");
  }
}
function cameraList(points: Camera[], title: string) {
  open("lake", title);
  const out = $("report");
  if (points.some(p => p.reviewed_views != null)) {
    const tally = (rows: Camera[]) => rows.filter(p => p.reviewed_views).length + " / " + rows.length;
    add(out, "p", tally(points) + " kamerada en az bir inceleme notu var.");
    add(out, "small", "Tek aday · " + tally(points.filter(p => p.street_count === 1)) +
      " · Çok aday · " + tally(points.filter(p => (p.street_count ?? 0) > 1)));
    points.sort((a,b) => Number(!!a.reviewed_views) - Number(!!b.reviewed_views) ||
      Number(b.street_count === 1) - Number(a.street_count === 1) || a.id - b.id);
  }
  for (const p of points) {
    const info = p.street_count === undefined ? association(p.status) :
      "Yaya ağı · " + association(p.status) + " · " +
      (p.street_count === null ? "Eksik harita" : p.street_count + " sokak çizgisi");
    add(out, "button", "#" + p.id + " · " + info +
      (p.reviewed_views ? " · " + p.reviewed_views + " açı incelendi" : "")).onclick = () => {
        if (p.reviewed_views != null) frameRoute([[p.lat, p.lon], [p.lat, p.lon]]);
        void cameraView(p.id);
      };
  }
}
async function loadCameras() {
  const version = ++cameraVersion;
  cameras.clearLayers();
  reportButton.hidden = true;
  $("lake-list").hidden = true;
  $("lake-info").textContent = "";
  $("lake-kind").hidden = !field("lake-on").checked;
  if (!ready || $("lake").hidden || !field("lake-on").checked) return;
  const layer = field("lake-layer").value;
  const sidewalk = layer === "sidewalks";
  const [west,south,east,north] = map.getBounds().toBBoxString().split(",");
  try {
    const data = await lake<{points: Camera[]; truncated: boolean; needs_backfill?: boolean; manual_only?: boolean; review_available?: boolean}>({west,south,east,north,layer});
    if (version !== cameraVersion) return;
    $("lake-info").textContent = data.truncated ? "100 nokta gösteriliyor. Daha yakına gelin." :
      data.points.length + " kamera konumu · Geçiş onayı vermez.";
    if (sidewalk) {
      $("lake-info").textContent = (data.truncated ? "100+ kamera · Yaklaşın. " : data.points.length + " kamera · ") +
        "Turkuaz noktalar kesime bağlanmamış kamera konumlarıdır. Kaldırım varlığı veya yokluğu doğrulanmadı." +
        (data.manual_only ? " Bu arşivde yalnızca insan incelemeleri var." : "") +
        (data.needs_backfill ? " Dizin eksik. Yerel sidewalks komutunu çalıştırın." : "");
    }
    for (const p of data.points) {
      L.circleMarker([p.lat,p.lon], {radius: sidewalk ? 8 : 6, weight: 2, color: sidewalk ? "#073849" : "#fff",
        fillColor: sidewalk ? "#28d5d1" : "#155ad8",
        fillOpacity: 1, bubblingMouseEvents: false, className: "lake-pin"})
        .on("click", () => void cameraView(p.id)).addTo(cameras);
    }
    reportButton.hidden = !data.review_available;
    $("lake-list").hidden = !data.points.length;
    $("lake-list").onclick = () => cameraList(data.points, sidewalk ? "Kaldırım ipuçları" : "Görünür kamera noktaları");
  } catch {
    if (version === cameraVersion) $("lake-info").textContent = "Yerel arşiv bu bölge için kullanılamıyor.";
  }
}
field("lake-on").onchange = field("lake-layer").onchange = () => {
  if (panel === "lake") close();
  void loadCameras();
};
map.on("moveend", () => void loadCameras());

init().catch(error);
