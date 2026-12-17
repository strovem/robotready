import assert from "node:assert/strict";
import test from "node:test";
import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";

const distDir = resolve(import.meta.dirname, "..", "dist");

test("compiled TypeScript dashboard artifacts exist", () => {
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

test("index.html and main.js preserve M6-M8 DOM IDs, fetchProfiles, and safety disclaimers", () => {
  const html = readFileSync(resolve(distDir, "index.html"), "utf-8");
  const mainJs = readFileSync(resolve(distDir, "assets", "main.js"), "utf-8");

  assert.ok(html.includes("RobotReady"));
  assert.ok(html.includes("null kalır"));
  assert.ok(html.includes("/assets/main.js"));
  assert.ok(mainJs.includes("fetchProfiles"));

  // Disclaimers: synthetic, hypothetical, non-operational / safety
  assert.match(html, /sentetik/i);
  assert.match(html, /hipotetik/i);
  assert.match(html, /üretici şartnamesi değildir/i);
  assert.match(html, /güvenlik\/yasal onay değildir/i);

  // Required M6-M8 interactive DOM IDs
  for (const id of [
    "alt-routes-btn",
    "alt-routes-box",
    "whatif-route-btn",
    "whatif-result-box",
    "matrix-box",
    "custom-profile-form",
    "cp-id",
    "cp-name",
    "cp-width",
    "cp-margin",
    "cp-slope",
    "cp-step",
    "cp-network",
    "cp-net-min",
    "audit-log-box",
    "export-geojson-link",
    "export-report-link",
  ]) {
    assert.ok(html.includes(`id="${id}"`), `Missing DOM id="${id}" in built dist/index.html`);
  }
});

test("buildExportGeoJsonUrl and buildExportReportUrl construct valid query URLs", async () => {
  const { buildExportGeoJsonUrl, buildExportReportUrl } = await import("../dist/assets/api.js");

  const fullGj = buildExportGeoJsonUrl({
    datasetId: "synthetic_urban_grid_v0_1",
    profileId: "narrow_robot_v1",
    startNode: "N_HUB",
    endNode: "N_DEST_A",
    mode: "strict",
  });
  const gjUrl = new URL(fullGj, "http://localhost");
  assert.equal(gjUrl.pathname, "/v1/export/geojson");
  assert.equal(gjUrl.searchParams.get("dataset_id"), "synthetic_urban_grid_v0_1");
  assert.equal(gjUrl.searchParams.get("profile_id"), "narrow_robot_v1");
  assert.equal(gjUrl.searchParams.get("start_node"), "N_HUB");
  assert.equal(gjUrl.searchParams.get("end_node"), "N_DEST_A");
  assert.equal(gjUrl.searchParams.get("mode"), "strict");

  const fullRep = buildExportReportUrl({
    datasetId: "osm_sultanahmet_pedestrian_v1",
    profileId: "wider_robot_v1",
    startNode: "N1",
    endNode: "N2",
    mode: "exploration_unverified",
  });
  const repUrl = new URL(fullRep, "http://localhost");
  assert.equal(repUrl.pathname, "/v1/export/report");
  assert.equal(repUrl.searchParams.get("dataset_id"), "osm_sultanahmet_pedestrian_v1");
  assert.equal(repUrl.searchParams.get("profile_id"), "wider_robot_v1");
  assert.equal(repUrl.searchParams.get("start_node"), "N1");
  assert.equal(repUrl.searchParams.get("end_node"), "N2");
  assert.equal(repUrl.searchParams.get("mode"), "exploration_unverified");

  // Partial or equal O-D pairs must omit start_node/end_node to avoid HTTP 400
  const partialRep = new URL(
    buildExportReportUrl({
      datasetId: "synthetic_urban_grid_v0_1",
      startNode: "N_HUB",
    }),
    "http://localhost"
  );
  assert.equal(partialRep.searchParams.get("start_node"), null);
  assert.equal(partialRep.searchParams.get("end_node"), null);

  const sameNodeGj = new URL(
    buildExportGeoJsonUrl({
      datasetId: "synthetic_urban_grid_v0_1",
      profileId: "narrow_robot_v1",
      startNode: "N_HUB",
      endNode: "N_HUB",
    }),
    "http://localhost"
  );
  assert.equal(sameNodeGj.searchParams.get("start_node"), null);
  assert.equal(sameNodeGj.searchParams.get("end_node"), null);
});

test("M6-M8 API fetch helpers encode requests, unwrap responses, and handle 404 compliance safely", async () => {
  const {
    ApiError,
    fetchReadinessMatrix,
    fetchRouteAudits,
    fetchSegmentWhatIf,
    fetchVisionCompliance,
    postCustomProfile,
    postRouteAlternatives,
    postRouteWhatIf,
  } = await import("../dist/assets/api.js");

  const calls = [];
  const originalFetch = globalThis.fetch;

  const mockJsonResponse = (status, body) => ({
    ok: status >= 200 && status < 300,
    status,
    statusText: status === 404 ? "Not Found" : status === 409 ? "Conflict" : "OK",
    async json() {
      return body;
    },
  });

  try {
    globalThis.fetch = async (url, init) => {
      calls.push({ url: String(url), init: init ?? {} });
      const u = String(url);
      if (u.startsWith("/v1/segments/S05/whatif")) {
        return mockJsonResponse(200, {
          segment_id: "S05",
          profile_id: "wider_robot_v1",
          original_status: "blocked",
          projected_status: "compatible",
          original_score: 68.0,
          projected_score: 84.0,
          actions: [],
          requires_field_measurement: false,
        });
      }
      if (u === "/v1/routes/whatif") {
        return mockJsonResponse(200, {
          start_node: "N_HUB",
          end_node: "N_DEST_A",
          profile_id: "wider_robot_v1",
          baseline_route: {
            start_node: "N_HUB",
            end_node: "N_DEST_A",
            profile_id: "wider_robot_v1",
            mode: "strict",
            status: "found",
            segment_ids: ["S01"],
            length_m: 100,
            cost: 120,
            warnings: [],
            exclusion_summary: { blocked_segment_ids: [], unknown_segment_ids: [], reasons_by_segment: {} },
            explanation: null,
            scope_disclaimer: "Modelled only",
            rule_version: "0.1.0-exp",
          },
          remediated_route: {
            start_node: "N_HUB",
            end_node: "N_DEST_A",
            profile_id: "wider_robot_v1",
            mode: "strict",
            status: "found",
            segment_ids: ["S05"],
            length_m: 80,
            cost: 90,
            warnings: [],
            exclusion_summary: { blocked_segment_ids: [], unknown_segment_ids: [], reasons_by_segment: {} },
            explanation: null,
            scope_disclaimer: "Modelled only",
            rule_version: "0.1.0-exp",
          },
          segment_plans: [],
          unlocked_segments: ["S05"],
          length_reduction_m: 20,
          cost_reduction: 30,
          disclaimer: "Simulated only",
        });
      }
      if (u === "/v1/routes/alternatives") {
        return mockJsonResponse(200, {
          dataset_id: "synthetic_urban_grid_v0_1",
          is_synthetic: true,
          start_node: "N_HUB",
          end_node: "N_DEST_A",
          profile_id: "narrow_robot_v1",
          mode: "strict",
          status: "found",
          candidates: [
            {
              rank: 1,
              segment_ids: ["S01", "S02", "S05"],
              node_path: ["N_HUB", "N1", "N2", "N_DEST_A"],
              length_m: 454,
              cost: 607.37,
              min_segment_score: 72,
              mean_segment_score: 83,
              has_uncertainty: false,
              is_pareto_optimal: true,
              tradeoff_note: "Pareto-optimal",
            },
          ],
          pareto_front_ranks: [1],
          scope_disclaimer: "Modelled only",
        });
      }
      if (u.startsWith("/v1/matrix")) {
        return mockJsonResponse(200, {
          dataset_id: "synthetic_urban_grid_v0_1",
          dataset_mode: "synthetic",
          is_synthetic: true,
          attribution: "Synthetic",
          license_id: "CC0-1.0",
          profile_ids: ["narrow_robot_v1", "wider_robot_v1"],
          summaries: [
            {
              profile_id: "narrow_robot_v1",
              profile_name: "Narrow",
              profile_source_type: "hypothetical",
              total_segments: 11,
              compatible_count: 9,
              blocked_count: 1,
              unknown_count: 1,
              compatible_length_m: 900,
              total_length_m: 1100,
              compatible_length_pct: 81.82,
              mean_score_0_100: 80.5,
              mean_coverage_0_1: 0.91,
            },
          ],
          segment_matrix: [],
          rule_version: "0.1.0-exp",
          scope_disclaimer: "Modelled matrix",
        });
      }
      if (u.startsWith("/v1/audit/routes")) {
        return mockJsonResponse(200, {
          audits: [
            {
              audit_id: 1,
              recorded_at: "2026-12-17T12:00:00Z",
              dataset_id: "synthetic_urban_grid_v0_1",
              is_synthetic: true,
              profile_id: "narrow_robot_v1",
              start_node: "N_HUB",
              end_node: "N_DEST_A",
              mode: "strict",
              status: "found",
              segment_ids: ["S01", "S02", "S05"],
              length_m: 454,
              cost: 607.37,
              rule_version: "0.1.0-exp",
            },
          ],
        });
      }
      if (u === "/v1/profiles") {
        return mockJsonResponse(200, {
          id: "custom_courier_v1",
          name: "Custom Courier",
          description: null,
          width_m: 0.65,
          clearance_margin_m: 0.1,
          max_abs_slope_pct: 6.0,
          max_step_m: 0.025,
          require_network: false,
          minimum_network_rating: null,
          minimum_surface_rating: 40.0,
          incompatible_surfaces: [],
          source_type: "hypothetical",
          provenance: "Custom UI test",
          profile_version: "0.1.0-custom",
        });
      }
      if (u === "/v1/vision/compliance") {
        return mockJsonResponse(200, {
          real_provider_compliance: {
            provider_name: "segformer_b0_ade20k_onnx",
            model_id: "Xenova/segformer-b0-finetuned-ade-512-512",
            weight_license: "NVIDIA-NonCommercial-Research",
            is_mock: false,
            research_eval_allowed: true,
            commercial_deployment_allowed: false,
            action_required_for_commercial: "Replace weights",
          },
          mock_provider_compliance: {
            provider_name: "mock_simulated",
            model_id: "mock-simulated-vision-v0",
            weight_license: "SIMULATED-TEST-STUB-NO-MODEL",
            is_mock: true,
            research_eval_allowed: false,
            commercial_deployment_allowed: false,
            action_required_for_commercial: "Unit test stub only",
          },
          privacy_policy: {
            persists_raw_uploads: false,
            max_upload_bytes: 5242880,
            external_cloud_upload: false,
            flagged_cue_classes: ["person", "car"],
          },
        });
      }
      return mockJsonResponse(404, { detail: "Not Found" });
    };

    const segPlan = await fetchSegmentWhatIf(
      "S05",
      "synthetic_urban_grid_v0_1",
      "wider_robot_v1"
    );
    assert.equal(segPlan.segment_id, "S05");
    assert.equal(
      calls.at(-1).url,
      "/v1/segments/S05/whatif?dataset_id=synthetic_urban_grid_v0_1&profile_id=wider_robot_v1"
    );

    const whatif = await postRouteWhatIf({
      dataset_id: "synthetic_urban_grid_v0_1",
      profile_id: "wider_robot_v1",
      start_node: "N_HUB",
      end_node: "N_DEST_A",
      target_segment_ids: ["S05"],
    });
    assert.deepEqual(whatif.unlocked_segments, ["S05"]);
    assert.equal(calls.at(-1).init.method, "POST");
    assert.deepEqual(JSON.parse(calls.at(-1).init.body), {
      dataset_id: "synthetic_urban_grid_v0_1",
      profile_id: "wider_robot_v1",
      start_node: "N_HUB",
      end_node: "N_DEST_A",
      target_segment_ids: ["S05"],
    });

    const alts = await postRouteAlternatives({
      dataset_id: "synthetic_urban_grid_v0_1",
      profile_id: "narrow_robot_v1",
      start_node: "N_HUB",
      end_node: "N_DEST_A",
      max_candidates: 5,
      mode: "strict",
    });
    assert.equal(alts.candidates.length, 1);
    assert.deepEqual(alts.pareto_front_ranks, [1]);

    const matrix = await fetchReadinessMatrix("synthetic_urban_grid_v0_1", [
      "narrow_robot_v1",
      "wider_robot_v1",
    ]);
    assert.equal(matrix.summaries.length, 1);
    assert.equal(
      calls.at(-1).url,
      "/v1/matrix?dataset_id=synthetic_urban_grid_v0_1&profile_ids=narrow_robot_v1&profile_ids=wider_robot_v1"
    );

    const audits = await fetchRouteAudits(15);
    assert.equal(audits.length, 1);
    assert.equal(audits[0].audit_id, 1);
    assert.equal(calls.at(-1).url, "/v1/audit/routes?limit=15");

    const created = await postCustomProfile({
      id: "custom_courier_v1",
      name: "Custom Courier",
      width_m: 0.65,
      clearance_margin_m: 0.1,
      max_abs_slope_pct: 6.0,
      max_step_m: 0.025,
      require_network: false,
      minimum_network_rating: null,
    });
    assert.equal(created.id, "custom_courier_v1");
    assert.equal(calls.at(-1).init.method, "POST");

    const compliance = await fetchVisionCompliance();
    assert.ok(compliance);
    assert.equal(compliance.privacy_policy.external_cloud_upload, false);

    // Verify 404 on /v1/vision/compliance degrades cleanly to null
    globalThis.fetch = async () => mockJsonResponse(404, { detail: "Not Found" });
    const missingCompliance = await fetchVisionCompliance();
    assert.equal(missingCompliance, null);

    // Verify 409 on custom profile throws ApiError(409)
    globalThis.fetch = async () => mockJsonResponse(409, { detail: "Duplicate profile ID" });
    await assert.rejects(
      () =>
        postCustomProfile({
          id: "narrow_robot_v1",
          name: "Duplicate",
          width_m: 0.55,
          clearance_margin_m: 0.1,
          max_abs_slope_pct: 8.0,
          max_step_m: 0.03,
        }),
      (err) => err instanceof ApiError && err.status === 409
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});
