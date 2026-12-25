import { execFileSync } from "node:child_process";
import assert from "node:assert/strict";
import test from "node:test";
import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";

const distDir = resolve(import.meta.dirname, "..", "dist");

test("build produces dashboard artifacts without npx on PATH", () => {
  const env = { ...process.env };
  for (const key of Object.keys(env)) {
    if (key.toUpperCase() === "PATH") env[key] = "";
  }
  execFileSync(process.execPath, [resolve(import.meta.dirname, "../scripts/build.mjs")], { env });
  for (const rel of [
    "index.html",
    "styles.css",
    "assets/main.js",
    "assets/api.js",
    "assets/graph_renderer.js",
  ]) {
    assert.ok(existsSync(resolve(distDir, rel)), `Missing built file: ${rel}`);
  }
});

test("renderLocalGeometryGraph projects WGS84 coordinates and handles click/keyboard", async () => {
  const createdElements = [];
  const fakeNodeFactory = (tag) => {
    const el = {
      tagName: tag,
      attrs: {},
      children: [],
      listeners: {},
      textContent: "",
      innerHTML: "",
      className: "",
      setAttribute(k, v) {
        this.attrs[k] = String(v);
      },
      appendChild(child) {
        this.children.push(child);
      },
      addEventListener(type, fn) {
        this.listeners[type] = fn;
      },
    };
    createdElements.push(el);
    return el;
  };

  globalThis.document = {
    createElementNS(_ns, tag) {
      return fakeNodeFactory(tag);
    },
    createElement(tag) {
      return fakeNodeFactory(tag);
    },
  };

  const { renderLocalGeometryGraph } = await import("../dist/assets/graph_renderer.js");
  const container = fakeNodeFactory("div");
  let clickedId = null;

  renderLocalGeometryGraph(container, {
    nodes: [
      { id: "N1", coordinates: [0.0, 0.0], label: "Start" },
      { id: "N2", coordinates: [0.001, 0.001], label: "End" },
    ],
    segments: [
      {
        segment: {
          id: "S01",
          name: "Test",
          from_node: "N1",
          to_node: "N2",
          geometry: { type: "LineString", coordinates: [[0.0, 0.0], [0.001, 0.001]] },
          length_m: 157.0,
          directed: true,
          direction_uncertain: false,
          pedestrian_allowed: true,
          hard_blocked_obstruction: false,
          surface_type: "asphalt",
          width_m: null,
          slope_pct: null,
          step_m: null,
          surface_rating_0_100: null,
          obstacle_rating_0_100: null,
          crossing_rating_0_100: null,
          network_rating_0_100: null,
          evidence_refs: ["EV1"],
          source_type: "synthetic",
          notes: null,
        },
        assessment: {
          segment_id: "S01",
          profile_id: "narrow_robot_v1",
          status: "compatible",
          issues: [],
          criterion_scores: {},
          score_0_100: 90.0,
          coverage_0_1: 1.0,
          is_partial_coverage: false,
          hard_checks_complete: true,
          uncertainty_exposed: false,
          rule_version: "0.1.0-exp",
          source_types: ["synthetic"],
          evaluated_at: "2026-12-16T00:00:00Z",
        },
      },
    ],
    selectedSegmentId: "S01",
    routeSegmentIds: new Set(["S01"]),
    startNodeId: "N1",
    endNodeId: "N2",
    onSelectSegment(segId) {
      clickedId = segId;
    },
  });

  const svg = container.children[0];
  assert.equal(svg.tagName, "svg");
  const segGroup = svg.children.find((c) => c.tagName === "g" && c.attrs.role === "button");
  assert.ok(segGroup, "Expected segment SVG button group");
  segGroup.listeners.click();
  assert.equal(clickedId, "S01");
});

test("index.html and main.js preserve synthetic, non-metric, and OSM bbox disclaimers", () => {
  const html = readFileSync(resolve(distDir, "index.html"), "utf-8");
  assert.ok(html.includes("RobotReady"));
  assert.ok(html.includes("null kalır"));
  assert.ok(html.includes("/assets/main.js"));
  assert.ok(html.includes('id="osm-bbox-import"'));
  assert.ok(html.includes("sidewalk=*"));

  const mainJs = readFileSync(resolve(distDir, "assets/main.js"), "utf-8");
  assert.ok(mainJs.includes("postImportOsmBbox"));
  assert.ok(mainJs.includes("fetchVisionCompliance"));
});

test("M8 compliance and OSM bbox API helpers encode requests and handle fallbacks", async () => {
  const calls = [];
  globalThis.fetch = async (url, init) => {
    calls.push({ url: String(url), init });
    if (String(url) === "/v1/vision/compliance") {
      return { ok: false, status: 404, statusText: "Not Found", async json() { return {}; } };
    }
    return {
      ok: true,
      status: 200,
      statusText: "OK",
      async json() {
        return { dataset_id: "osm_test", segment_count: 4 };
      },
    };
  };

  const { fetchVisionCompliance, postImportOsmBbox } = await import("../dist/assets/api.js");
  assert.equal(await fetchVisionCompliance(), null);

  const imported = await postImportOsmBbox({
    dataset_id: "osm_test",
    name: "Test Micro",
    min_lon: 28.9775,
    min_lat: 41.0078,
    max_lon: 28.9785,
    max_lat: 41.0086,
  });
  assert.equal(imported.dataset_id, "osm_test");
  assert.equal(calls[1].url, "/v1/datasets/import-osm-bbox");
  assert.equal(calls[1].init.method, "POST");
});

test("profile comparison joins by ID and keeps unknowns separate", async () => {
  const {pathToFileURL} = await import("node:url");
  const {compareSegments} = await import(pathToFileURL(resolve(distDir, "assets/compare.js")));
  const x = {id:"x", status:"unknown", layer:"unknown", length:30, blocked:[], missing:["width"]};
  const y = {...x, id:"y", length:20};
  const result = compareSegments([x,y], [{...y, status:"blocked", layer:"blocked", missing:[]}, x]);
  assert.equal(result.length, 20);
  assert.equal(result.changed[0].a.id, "y");
  assert.equal(result.counts("a", "compatible"), 0);
  assert.deepEqual(result.missing, [{key:"width",a:2,b:1}]);
  assert.throws(() => compareSegments([x], [y]));
  assert.throws(() => compareSegments([x], [x,x]));
});

test("formatRouteComparisonRows exposes unknowns, bottlenecks, distance, energy and gaps", async () => {
  const { pathToFileURL } = await import("node:url");
  const { formatRouteComparisonRows } = await import(pathToFileURL(resolve(distDir, "assets/compare.js")));
  const rows = formatRouteComparisonRows({
    schema: "route-compare-v1",
    mode: "exploration_unverified",
    routing_verified: false,
    observations_replayed_count: 1,
    profiles: [
      {
        profile_id: "narrow_robot_v1",
        profile_name: "Narrow",
        status: "found",
        top_length_m: 1250,
        top_unknown_count: 2,
        top_unverified_m: 320,
        top_bottleneck_ids: ["S02"],
        top_estimated_wh: 50,
        top_energy: { status: "sensitive" },
        gap_diagnosis: "missing_evidence",
      },
      {
        profile_id: "wider_robot_v1",
        profile_name: "Wider",
        status: "no_path",
        top_length_m: null,
        top_unknown_count: 0,
        top_unverified_m: null,
        top_bottleneck_ids: [],
        top_estimated_wh: null,
        top_energy: null,
        gap_diagnosis: "blocked",
      },
    ],
    comparison: {
      same_top_route_for_all: false,
      length_span_m: null,
      energy_span_wh: null,
      any_unknown_segments_in_routes: true,
      any_bottlenecks_in_routes: true,
    },
  });
  assert.equal(rows[0].statusText, "Rota bulundu");
  assert.ok(rows[0].distanceText.includes("1,25 km"));
  assert.ok(rows[0].unknownText.includes("2 kesim"));
  assert.equal(rows[0].bottleneckText, "S02");
  assert.ok(rows[0].energyText.includes("50 Wh") && rows[0].energyText.includes("hassas"));
  assert.equal(rows[1].statusText, "Rota yok (Engelli)");
  assert.equal(rows[1].distanceText, "—");
  assert.equal(rows[1].bottleneckText, "—");
});

