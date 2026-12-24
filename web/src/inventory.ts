import type * as Leaflet from "leaflet";
import { ApiError, requestJson } from "./api.js";

declare const L: typeof Leaflet;
const streetLabels = {
  single: "Tek aday", multiple: "Birden fazla aday", none: "Aday yok", missing: "Eksik harita",
};
type Street = keyof typeof streetLabels;
const kinds = Object.keys(streetLabels) as Street[];
type StratumSummary = { candidates: number; selected: number; candidate_cells: number; selected_cells: number };
type SamplePlan = {
  schema: string; method: string; allocation_rule: string; cell_deg: number; equal_area_cells: boolean;
  seed: string; budget: number; locations: number; selected: number;
  candidate_cells: number; selected_cells: number;
  strata: Record<string, StratumSummary>; empty_strata: string[];
  missing_map_locations: number; missing_map_selected: number;
  bounds: [number, number, number, number] | null;
  pixels_read: boolean; assigned: boolean; routing_evidence: boolean;
  queued_for_ai: boolean; direct_city_projection_valid: boolean;
};
type Position = { street?: Street; sampled?: boolean; id: number | null; lon: number; lat: number; files: number; bounds?: [number, number, number, number] };
type Point = Position & { locations: number };
type Snapshot = {
  streets?: {
    radius_m: number; source_sha256: string | null;
    groups: Record<Street, { count: number; outside: number; bounds: [number, number, number, number] | null }>;
  };
  sample?: SamplePlan;
  pilots: {
    inside: number; outside: number; overlap: number;
    regions: {name: string; count: number}[];
    target: {count: number; bounds: [number, number, number, number]} | null;
  };
  version: number; failed: boolean; interval: number; scanned_at: string;
  counts: {images: number; accepted: number}; unique: number; repeated: number;
  bounds: [number, number, number, number] | null; points: Point[];
};
type Nearby = {
  candidates: (Position & {distance_m: number; bearing_deg: number | null})[];
  dense: boolean; more: boolean;
};
type Controls = {
  fit: (bounds: Leaflet.LatLngBoundsExpression) => void;
  focus: (pt: [number, number], z: number) => void;
  hideFilters: () => void;
  show: (title: string) => () => boolean;
  dismiss: () => void;
};

const el = (id: string) => document.getElementById(id)!;
const fmt = (v: number) => v.toLocaleString("tr-TR");
const location = (p: Position) => p.lat.toFixed(6) + ", " + p.lon.toFixed(6);
function read<T>(query: Record<string, string>) {
  return requestJson<T>("/v1/local/coverage?" + new URLSearchParams(query), {
    headers: {"X-RobotReady-Local": "1"}, cache: "no-store",
  });
}

export function setupInventory(map: Leaflet.Map, controls: Controls) {
  const pins = L.layerGroup().addTo(map);
  const toggle = el("inventory-on") as HTMLInputElement;
  const stats = el("inventory-stats"), list = el("inventory-list"), out = el("report");
  const audit = el("street-audit"), filter = el("street-filter") as HTMLSelectElement;
  const sampleBox = el("sample-plan"), sampleOnly = el("sample-only") as HTMLInputElement;
  const sampleReset = el("sample-reset");
  let generation = 0, version = 0, timer = 0, poll = 0;
  el("inventory").hidden = false;

  function showAudit(data: Snapshot) {
    const streets = data.streets;
    audit.hidden = !streets;
    if (!streets) return;
    const {groups} = streets;
    if (!filter.options.length || data.version !== version) {
      filter.replaceChildren(new Option("Tümü · " + fmt(data.unique), "all"));
      for (const kind of kinds) {
        const option = new Option(streetLabels[kind] + " · " + fmt(groups[kind].count), kind);
        option.disabled = !groups[kind].count;
        filter.add(option);
      }
    }
    const selected = filter.value === "all" ? null : groups[filter.value as Street];
    const visible = data.points.reduce((sum, p) => sum + p.locations, 0);
    el("street-summary").textContent = fmt(visible) + " görünür · " +
      fmt(selected?.outside ?? data.pilots.outside) + " pilot dışında (tüm arşiv)";
    el("street-export").onclick = () => {
      // Explicit allowlist. Never include bounds, coordinates, private IDs or filenames.
      const summary = {
        schema: "street-coverage-v1", source: "© OpenStreetMap contributors · ODbL",
        source_sha256: streets.source_sha256, radius_m: streets.radius_m, locations: data.unique,
        groups: Object.fromEntries(kinds.map(k => [k, {count: groups[k].count, outside: groups[k].outside}])),
        pixels_read: false, assigned: false, routing_evidence: false,
      };
      const a = document.createElement("a");
      a.download = "RobotReady-sokak-kapsami.json";
      a.href = URL.createObjectURL(new Blob([JSON.stringify(summary, null, 2)], {type: "application/json"}));
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    };
  }

  function showSample(data: Snapshot) {
    const sample = data.sample;
    sampleBox.hidden = !sample;
    if (!sample) {
      sampleOnly.checked = false;
      sampleReset.hidden = true;
      return;
    }
    const visible = data.points.reduce((sum, p) => sum + p.locations, 0);
    sampleReset.hidden = !sampleOnly.checked;
    el("sample-summary").textContent = fmt(sample.selected) + " / " + fmt(sample.budget) +
      " seçili · " + fmt(sample.selected_cells) + " / " + fmt(sample.candidate_cells) +
      " hücre (0,01°) · " + fmt(visible) + " görünür · " +
      fmt(sample.empty_strata.length) + " boş tabaka";
    el("sample-export").onclick = () => {
      // Explicit allowlist. Never include bounds, coordinates, cells, private IDs or filenames.
      const summary = {
        schema: sample.schema,
        method: sample.method,
        allocation_rule: sample.allocation_rule,
        cell_deg: sample.cell_deg,
        equal_area_cells: false,
        seed: sample.seed,
        budget: sample.budget,
        locations: sample.locations,
        selected: sample.selected,
        candidate_cells: sample.candidate_cells,
        selected_cells: sample.selected_cells,
        source: "© OpenStreetMap contributors · ODbL",
        source_sha256: data.streets?.source_sha256 ?? null,
        radius_m: data.streets?.radius_m ?? null,
        strata: Object.fromEntries(Object.entries(sample.strata).map(([k, v]) => [k, {
          candidates: v.candidates, selected: v.selected,
          candidate_cells: v.candidate_cells, selected_cells: v.selected_cells,
        }])),
        empty_strata: [...sample.empty_strata],
        missing_map_locations: sample.missing_map_locations,
        missing_map_selected: sample.missing_map_selected,
        pixels_read: false, assigned: false, routing_evidence: false,
        queued_for_ai: false, direct_city_projection_valid: false,
      };
      const a = document.createElement("a");
      a.download = "RobotReady-orneklem-plani.json";
      a.href = URL.createObjectURL(new Blob([JSON.stringify(summary, null, 2)], {type: "application/json"}));
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    };
  }

  function line(text: string, action?: () => void) {
    const item = document.createElement(action ? "button" : "p");
    item.textContent = text;
    if (action) item.onclick = action;
    out.append(item);
  }

  async function inspect(p: Position, snapshot: number, radius = 35) {
    if (!p.id) {
      controls.dismiss();
      controls.hideFilters();
      if (p.bounds && map.getZoom() < 16) {
        const [w, s, e, n] = p.bounds;
        controls.fit([[s, w], [n, e]]);
      } else controls.focus([p.lat, p.lon], Math.min(19, map.getZoom() + 2));
      return;
    }
    const current = controls.show("Yakın çekim adayları");
    line(location(p) + " · " + fmt(p.files) + " dosya");
    if (p.street) line("OSM · 25 m · " + streetLabels[p.street] + ". Yol ataması yapılmadı.");
    if (p.sampled) line("Tabakalı örneklem planında seçili (yalnızca konum; AI kuyruğuna eklenmedi).");
    line("Mesafe ve açı iki konum arasındadır. Kamera yönü, konum doğruluğu ve çekim sırası bilinmiyor.");
    const select = document.createElement("select");
    select.setAttribute("aria-label", "Arama yarıçapı");
    for (const r of [15, 35, 75, 150]) select.add(new Option(r + " m içinde", String(r), false, r === radius));
    select.onchange = () => void inspect(p, snapshot, Number(select.value));
    out.append(select);
    try {
      const data = await read<Nearby>({point: String(p.id), version: String(snapshot), radius: String(radius)});
      if (!current()) return;
      if (data.dense) line("Yoğun alan. Yalnızca 512 konum tarandı. En yakın adaylar eksik olabilir.");
      else if (data.more) line("En yakın 8 konum gösteriliyor.");
      if (!data.candidates.length) line("Bu aralıkta başka konum bulunamadı.");
      for (const q of data.candidates) {
        const bearing = q.bearing_deg === null ? "" : " · " + fmt(q.bearing_deg) + "°";
        line(fmt(q.distance_m) + " m" + bearing + " · " + location(q), () => {
          controls.focus([q.lat, q.lon], 18);
          void inspect(q, snapshot, radius);
        });
      }
    } catch (err) {
      if (current()) line(err instanceof ApiError && err.status === 409 ?
        "Dizin yenilendi. Noktayı haritadan tekrar seçin." : "Komşu konumlar okunamadı.");
    }
  }

  async function refresh(fit = false) {
    const token = ++generation;
    if (!toggle.checked) return;
    const [west, south, east, north] = map.getBounds().toBBoxString().split(",");
    try {
      const query: Record<string, string> = {
        west, south, east, north, street: filter.value || "all",
      };
      if (sampleOnly.checked) query.sampled = "true";
      const data = await read<Snapshot>(query);
      if (token !== generation) return;
      if (data.interval && !poll) poll = window.setInterval(() => {
        if (toggle.checked && !document.hidden) void refresh();
      }, 30000);
      if (data.version !== version) controls.dismiss();
      showAudit(data);
      showSample(data);
      version = data.version;
      const {images, accepted} = data.counts;
      stats.textContent = (data.failed ? "Son tarama başarısız. Önceki sonuçlar · " : "") +
        new Date(data.scanned_at).toLocaleTimeString("tr-TR") + " · " +
        fmt(images) + " dosya · " + fmt(data.unique) + " konum · " +
        fmt(data.repeated) + " tekrarlı koordinat · " + fmt(images - accepted) + " okunamayan ad";
      const {inside, outside, overlap, regions, target} = data.pilots;
      el("pilot-coverage").hidden = false;
      el("pilot-totals").textContent = fmt(inside) + " pilot içinde · " + fmt(outside) +
        " pilot dışında · " + fmt(overlap) + " birden fazla pilotta";
      el("pilot-breakdown").textContent = regions.map(r => r.name + " (" + fmt(r.count) + ")").join(" / ");
      const gap = el("pilot-gap");
      gap.hidden = !target;
      if (target) {
        gap.textContent = "En yoğun dış bölgeye git · " + fmt(target.count) + " konum";
        gap.onclick = () => {
          const [w, s, e, n] = target.bounds;
          controls.dismiss();
          controls.hideFilters();
          controls.fit([[s, w], [n, e]]);
        };
      }
      pins.clearLayers();
      list.hidden = !data.points.length;
      list.onclick = () => {
        controls.show("Görünen dosya konumları");
        if (data.points.length > 40) line("İlk 40 kayıt gösteriliyor. Alanı daraltmak için yakınlaşın.");
        for (const p of data.points.slice(0, 40))
          line((p.id ? location(p) : fmt(p.locations) + " konuma yaklaş") + " · " + fmt(p.files) + " dosya",
            () => {
              if (p.id) controls.focus([p.lat, p.lon], 18);
              void inspect(p, data.version);
            });
      };
      const pinColor = sampleOnly.checked ? "#00776a" : "#bd3488";
      for (const p of data.points) {
        const label = (p.id ? location(p) : fmt(p.locations) + " konum") + " · " + fmt(p.files) + " dosya";
        if (!p.id) {
          const count = document.createElement("span");
          count.textContent = fmt(p.locations);
          L.marker([p.lat, p.lon], {
            title: label, alt: label, riseOnHover: true,
            icon: L.divIcon({className: "file-cluster", html: count, iconSize: [32, 32]}),
          }).on("click", () => void inspect(p, data.version)).addTo(pins);
          continue;
        }
        L.circleMarker([p.lat, p.lon], {radius: 6, weight: 2, color: "#fff",
          fillColor: pinColor, fillOpacity: 0.9, bubblingMouseEvents: false})
          .bindTooltip(label).on("click", () => void inspect(p, data.version)).addTo(pins);
      }
      const bounds = data.streets && filter.value !== "all" ?
        data.streets.groups[filter.value as Street].bounds :
        sampleOnly.checked && data.sample ? data.sample.bounds : data.bounds;
      if (fit && bounds) {
        const [w, s, e, n] = bounds;
        controls.dismiss();
        controls.hideFilters();
        controls.fit([[s, w], [n, e]]);
      }
    } catch {
      if (token !== generation) return;
      el("pilot-coverage").hidden = true;
      audit.hidden = true;
      sampleBox.hidden = true;
      stats.textContent = "Konum dizinine erişilemedi. Tekrar deneyin.";
      pins.clearLayers();
      list.hidden = true;
    }
  }
  filter.onchange = () => {
    controls.dismiss();
    pins.clearLayers();
    list.hidden = true;
    void refresh(true);
  };
  sampleOnly.onchange = () => {
    controls.dismiss();
    pins.clearLayers();
    list.hidden = true;
    void refresh(true);
  };
  sampleReset.onclick = () => {
    sampleOnly.checked = false;
    controls.dismiss();
    pins.clearLayers();
    list.hidden = true;
    void refresh(true);
  };
  el("inventory-fit").onclick = () => {
    filter.value = "all";
    sampleOnly.checked = false;
    toggle.checked = true;
    void refresh(true);
  };
  toggle.onchange = () => {
    if (toggle.checked) return void refresh();
    generation++;
    pins.clearLayers();
    controls.dismiss();
    list.hidden = true;
    el("pilot-coverage").hidden = true;
    audit.hidden = true;
    sampleBox.hidden = true;
    stats.textContent = "";
  };
  map.on("moveend", () => {
    generation++;
    window.clearTimeout(timer);
    if (toggle.checked) timer = window.setTimeout(() => void refresh(), 100);
  });
}
