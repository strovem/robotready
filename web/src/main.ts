import {
  ApiError,
  buildExportGeoJsonUrl,
  buildExportReportUrl,
  fetchDataset,
  fetchDatasets,
  fetchProfiles,
  fetchReadinessMatrix,
  fetchRouteAudits,
  fetchSegmentAssessment,
  fetchSegmentWhatIf,
  fetchSegmentsWithAssessments,
  fetchVisionCompliance,
  fetchVisionStatus,
  postCustomProfile,
  postRoute,
  postRouteAlternatives,
  postRouteWhatIf,
  postVisionAnalyze,
} from "./api.js";
import { renderLocalGeometryGraph } from "./graph_renderer.js";
import type {
  AlternativeRoutesReport,
  AssessmentStatus,
  CorridorImprovementReport,
  CustomProfileCreatePayload,
  DatasetSummary,
  Measurement,
  PedestrianNetworkDataset,
  ProfileReadinessMatrix,
  RobotProfile,
  RouteAuditRecord,
  RouteMode,
  RouteResult,
  SegmentRemediationPlan,
  SegmentWithAssessment,
  VisionComplianceResponse,
  VisionStatusResponse,
} from "./types.js";

interface AppState {
  datasets: DatasetSummary[];
  profiles: RobotProfile[];
  activeDatasetId: string;
  activeProfileId: string;
  dataset: PedestrianNetworkDataset | null;
  segments: SegmentWithAssessment[];
  selectedSegmentId: string | null;
  lastRoute: RouteResult | null;
  lastAltReport: AlternativeRoutesReport | null;
  selectedAltRank: number | null;
  lastWhatIfReport: CorridorImprovementReport | null;
  matrix: ProfileReadinessMatrix | null;
  audits: RouteAuditRecord[];
  visionStatus: VisionStatusResponse | null;
  visionCompliance: VisionComplianceResponse | null;
}

const state: AppState = {
  datasets: [],
  profiles: [],
  activeDatasetId: "synthetic_urban_grid_v0_1",
  activeProfileId: "narrow_robot_v1",
  dataset: null,
  segments: [],
  selectedSegmentId: null,
  lastRoute: null,
  lastAltReport: null,
  selectedAltRank: null,
  lastWhatIfReport: null,
  matrix: null,
  audits: [],
  visionStatus: null,
  visionCompliance: null,
};

const el = <T extends HTMLElement>(id: string): T => {
  const node = document.getElementById(id);
  if (!node) throw new Error(`Missing DOM element #${id}`);
  return node as T;
};

function showGlobalError(message: string | null): void {
  const box = el<HTMLDivElement>("global-error");
  if (!message) {
    box.classList.add("hidden");
    box.textContent = "";
    return;
  }
  box.textContent = message;
  box.classList.remove("hidden");
}

function escapeHtml(text: string): string {
  return text
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function statusBadge(status: AssessmentStatus): string {
  const labels: Record<AssessmentStatus, string> = {
    compatible: "compatible (uyumlu)",
    blocked: "blocked (engelli)",
    unknown: "unknown (bilinmiyor)",
  };
  return `<span class="badge badge-${status}">${labels[status]}</span>`;
}

function routeStatusBadge(status: RouteResult["status"]): string {
  const badgeClass =
    status === "found"
      ? "badge-compatible"
      : status === "no_path"
        ? "badge-blocked"
        : "badge-unknown";
  return `<span class="badge ${badgeClass}">${escapeHtml(status.toUpperCase())}</span>`;
}

function formatMeasurement(m: Measurement | null, label: string): string {
  if (!m || m.value === null) {
    return `<li><strong>${escapeHtml(label)}:</strong> <em>Bilinmiyor (null)</em></li>`;
  }
  const interval = m.uncertainty_interval
    ? ` [aralık: ${m.uncertainty_interval[0]} .. ${m.uncertainty_interval[1]}]`
    : "";
  return `<li><strong>${escapeHtml(label)}:</strong> ${m.value} ${escapeHtml(m.unit)}${escapeHtml(interval)} (${escapeHtml(m.status)})</li>`;
}

function formatNullableValue(val: string | number | boolean | null): string {
  if (val === null) return "null";
  return String(val);
}

function renderProvenanceBanner(): void {
  const ds = state.dataset;
  const banner = el<HTMLDivElement>("provenance-banner");
  const footer = el<HTMLSpanElement>("attribution-footer");
  const meta = el<HTMLDivElement>("dataset-meta");

  if (!ds) return;

  const badge = ds.is_synthetic
    ? `<span class="badge badge-synthetic">SENTETİK TEST VERİSİ</span>`
    : `<span class="badge badge-imported">İÇE AKTARILAN VERİ (${escapeHtml(ds.license_id)})</span>`;

  banner.innerHTML = `${badge} <strong>${escapeHtml(ds.name)}</strong><br/>Atıf: ${escapeHtml(ds.attribution)}`;
  footer.textContent = `Aktif veri atfı: ${ds.attribution} (${ds.license_id})`;
  meta.innerHTML = `
    <div>${badge}</div>
    <p style="margin:0.35rem 0;">${escapeHtml(ds.description)}</p>
    <div><strong>Mod:</strong> ${escapeHtml(ds.dataset_mode)} · <strong>Düğüm:</strong> ${ds.nodes.length} · <strong>Segment:</strong> ${ds.segments.length}</div>
    <div><strong>Lisans:</strong> ${escapeHtml(ds.license_id)}</div>
  `;
}

function renderProfileOptions(selectedId: string): void {
  const profSelect = el<HTMLSelectElement>("profile-select");
  profSelect.innerHTML = state.profiles
    .map(
      (p) =>
        `<option value="${escapeHtml(p.id)}">[${escapeHtml(p.source_type)}] ${escapeHtml(p.name)}</option>`
    )
    .join("");
  if (state.profiles.some((p) => p.id === selectedId)) {
    state.activeProfileId = selectedId;
  } else if (state.profiles.length > 0) {
    state.activeProfileId = state.profiles[0].id;
  }
  profSelect.value = state.activeProfileId;
}

function renderProfileSummary(): void {
  const profile = state.profiles.find((p) => p.id === state.activeProfileId);
  const box = el<HTMLDivElement>("profile-summary");
  if (!profile) {
    box.textContent = "Profil seçilmedi.";
    return;
  }
  const reqWidth = (profile.width_m + 2 * profile.clearance_margin_m).toFixed(2);
  box.innerHTML = `
    <div><span class="badge badge-synthetic">${escapeHtml(profile.source_type.toUpperCase())}</span> <strong>${escapeHtml(profile.name)}</strong></div>
    <ul class="kv-list">
      <li><strong>Gerekli Net Genişlik:</strong> ${reqWidth} m (${profile.width_m} m + 2×${profile.clearance_margin_m} m)</li>
      <li><strong>Azami Eğim:</strong> %${profile.max_abs_slope_pct}</li>
      <li><strong>Azami Basamak:</strong> ${profile.max_step_m} m</li>
      <li><strong>Ağ Zorunluluğu:</strong> ${profile.require_network ? `Evet (min ${profile.minimum_network_rating ?? "null"})` : "Hayır"}</li>
      <li><strong>Uyumsuz Yüzeyler:</strong> ${escapeHtml(profile.incompatible_surfaces.join(", ") || "-")}</li>
    </ul>
    <small>${escapeHtml(profile.provenance)}</small>
  `;
}

function renderSegmentTable(): void {
  const tbody = el<HTMLTableSectionElement>("segment-table-body");
  tbody.innerHTML = "";

  for (const item of state.segments) {
    const seg = item.segment;
    const res = item.assessment;
    const tr = document.createElement("tr");
    tr.tabIndex = 0;
    if (state.selectedSegmentId === seg.id) {
      tr.classList.add("is-selected");
    }

    const scoreTxt =
      res && res.score_0_100 !== null ? res.score_0_100.toFixed(1) : "null";
    const covTxt = res ? `${Math.round(res.coverage_0_1 * 100)}%` : "-";
    const stHtml = res ? statusBadge(res.status) : statusBadge("unknown");

    tr.innerHTML = `
      <td><strong>${escapeHtml(seg.id)}</strong></td>
      <td>${escapeHtml(seg.from_node)} → ${escapeHtml(seg.to_node)}</td>
      <td>${seg.length_m.toFixed(1)} m</td>
      <td>${stHtml}</td>
      <td>${scoreTxt}</td>
      <td>${covTxt}</td>
    `;

    const selectSeg = () => {
      void selectSegment(seg.id);
    };
    tr.addEventListener("click", selectSeg);
    tr.addEventListener("keydown", (ev: KeyboardEvent) => {
      if (ev.key === "Enter" || ev.key === " ") {
        ev.preventDefault();
        selectSeg();
      }
    });
    tbody.appendChild(tr);
  }
}

function renderGraph(): void {
  const container = el<HTMLDivElement>("graph-container");
  const startSel = el<HTMLSelectElement>("start-node-select");
  const endSel = el<HTMLSelectElement>("end-node-select");
  const routeSegs = new Set(state.lastRoute?.segment_ids ?? []);

  renderLocalGeometryGraph(container, {
    nodes: state.dataset?.nodes ?? [],
    segments: state.segments,
    selectedSegmentId: state.selectedSegmentId,
    routeSegmentIds: routeSegs,
    startNodeId: startSel.value,
    endNodeId: endSel.value,
    onSelectSegment: (segmentId) => {
      void selectSegment(segmentId);
    },
  });
}

function updateExportLinks(): void {
  const startNode = el<HTMLSelectElement>("start-node-select").value;
  const endNode = el<HTMLSelectElement>("end-node-select").value;
  const mode = el<HTMLSelectElement>("route-mode-select").value as RouteMode;

  const geojsonLink = el<HTMLAnchorElement>("export-geojson-link");
  const reportLink = el<HTMLAnchorElement>("export-report-link");
  const scopeNote = el<HTMLParagraphElement>("export-scope-note");

  const params = {
    datasetId: state.activeDatasetId,
    profileId: state.activeProfileId,
    startNode,
    endNode,
    mode,
  };
  geojsonLink.href = buildExportGeoJsonUrl(params);
  reportLink.href = buildExportReportUrl(params);

  const hasRoutePair = Boolean(startNode && endNode && startNode !== endNode);
  scopeNote.textContent = hasRoutePair
    ? `Dışa aktarım kapsamı: veri seti=${state.activeDatasetId}, profil=${state.activeProfileId}, rota=${startNode} → ${endNode} (${mode}).`
    : `Dışa aktarım kapsamı: veri seti=${state.activeDatasetId}, profil=${state.activeProfileId} (geçerli başlangıç≠hedef seçildiğinde rota vurgusu eklenir).`;
}

function renderSegmentWhatIfSection(plan: SegmentRemediationPlan | null, errorMsg: string | null): string {
  if (errorMsg) {
    return `
      <h4>What-If İyileştirme Önizlemesi</h4>
      <div class="alert alert-error">${escapeHtml(errorMsg)}</div>
    `;
  }
  if (!plan) {
    return "";
  }

  const origScore = plan.original_score !== null ? plan.original_score.toFixed(1) : "null";
  const projScore = plan.projected_score !== null ? plan.projected_score.toFixed(1) : "null";
  const actionsHtml =
    plan.actions.length === 0
      ? "<p>Bu segment mevcut profil için ek iyileştirme gerektirmiyor.</p>"
      : `<ul class="kv-list">${plan.actions
          .map(
            (act) => `
          <li>
            <strong>${escapeHtml(act.action_type)}</strong>
            (<code>${escapeHtml(formatNullableValue(act.current_value))}</code> →
            <code>${escapeHtml(formatNullableValue(act.target_value))}</code>):
            ${escapeHtml(act.delta_description)}
          </li>`
          )
          .join("")}</ul>`;

  return `
    <h4>What-If İyileştirme Önizlemesi <span class="badge badge-sim">SİMÜLE</span></h4>
    <ul class="kv-list">
      <li><strong>Durum Geçişi:</strong> ${statusBadge(plan.original_status)} → ${statusBadge(plan.projected_status)}</li>
      <li><strong>Skor Geçişi:</strong> ${origScore} → ${projScore}</li>
      <li><strong>Saha Ölçümü Gereksinimi:</strong> ${
        plan.requires_field_measurement
          ? `<span class="badge badge-unknown">Evet (eksikler null kalır)</span>`
          : "Hayır"
      }</li>
    </ul>
    ${actionsHtml}
    <small>Not: Yalnızca deterministik simülasyon senaryosudur; inşaat/operasyon onayı değildir.</small>
  `;
}

async function selectSegment(segmentId: string): Promise<void> {
  state.selectedSegmentId = segmentId;
  renderSegmentTable();
  renderGraph();
  if (state.matrix) {
    renderReadinessMatrix();
  }

  const panel = el<HTMLDivElement>("segment-detail-panel");
  panel.innerHTML = "<p>Segment değerlendirmesi ve what-if önizlemesi yükleniyor...</p>";
  try {
    const assessmentPromise = fetchSegmentAssessment(
      segmentId,
      state.activeDatasetId,
      state.activeProfileId
    );
    const whatIfPromise: Promise<{ plan: SegmentRemediationPlan | null; error: string | null }> =
      fetchSegmentWhatIf(segmentId, state.activeDatasetId, state.activeProfileId)
        .then((plan) => ({ plan, error: null }))
        .catch((err) => ({
          plan: null,
          error:
            err instanceof ApiError
              ? `What-If alınamadı (${err.status}): ${err.message}`
              : String(err),
        }));

    const [detail, whatIfOutcome] = await Promise.all([
      assessmentPromise,
      whatIfPromise,
    ]);

    if (state.selectedSegmentId !== segmentId) {
      return;
    }

    const seg = detail.segment;
    const res = detail.assessment;

    const issuesHtml =
      res.issues.length === 0
        ? "<p>Sert kısıt ihlali veya eksik kriter yok.</p>"
        : res.issues
            .map(
              (iss) => `
          <div class="issue-item issue-${iss.status}">
            <strong>[${escapeHtml(iss.status)}] ${escapeHtml(iss.criterion)}</strong>
            (${iss.is_hard_check ? "sert kısıt" : "yumuşak kriter"}):
            ${escapeHtml(iss.reason)}
            ${iss.uncertainty_note ? `<br/><em>Belirsizlik Notu: ${escapeHtml(iss.uncertainty_note)}</em>` : ""}
          </div>`
            )
            .join("");

    const evidenceHtml = detail.evidence
      .map(
        (ev) => `
      <li>
        <strong>${escapeHtml(ev.id)}</strong> [${escapeHtml(ev.source_type)} · ${escapeHtml(ev.license_id)}]<br/>
        Yöntem: ${escapeHtml(ev.method)} · Durum: ${escapeHtml(ev.status)}<br/>
        Kaynak: <code>${escapeHtml(ev.source_reference)}</code>
      </li>`
      )
      .join("");

    panel.innerHTML = `
      <div>
        <strong>${escapeHtml(seg.id)}</strong> ${seg.name ? `— ${escapeHtml(seg.name)}` : ""}
        <div style="margin-top:0.35rem;">${statusBadge(res.status)}
          <span class="badge ${detail.is_synthetic ? "badge-synthetic" : "badge-imported"}">${detail.is_synthetic ? "sentetik" : "içe aktarılan"}</span>
        </div>
      </div>
      <ul class="kv-list">
        <li><strong>Skor (0-100):</strong> ${res.score_0_100 !== null ? res.score_0_100.toFixed(2) : "null (kapsam < %60 veya belirsiz)"}</li>
        <li><strong>Kapsam (Coverage):</strong> ${(res.coverage_0_1 * 100).toFixed(0)}% ${res.is_partial_coverage ? "(kısmi kapsam)" : ""}</li>
        <li><strong>Sert Kısıtlar Tam mı?:</strong> ${res.hard_checks_complete ? "Evet" : "Hayır (eksik/belirsiz)"}</li>
        <li><strong>Belirsizlik Mevcut mu?:</strong> ${res.uncertainty_exposed ? "Evet" : "Hayır"}</li>
        <li><strong>Kural Sürümü:</strong> ${escapeHtml(res.rule_version)}</li>
        <li><strong>Yaya İzni:</strong> ${seg.pedestrian_allowed === null ? "Bilinmiyor (null)" : seg.pedestrian_allowed ? "Evet" : "Hayır (yasak)"}</li>
        <li><strong>Yüzey Türü:</strong> ${seg.surface_type ? escapeHtml(seg.surface_type) : "Bilinmiyor (null)"}</li>
      </ul>
      <h4>Ölçümler</h4>
      <ul class="kv-list">
        ${formatMeasurement(seg.width_m, "Net Genişlik")}
        ${formatMeasurement(seg.slope_pct, "Azami Eğim")}
        ${formatMeasurement(seg.step_m, "Azami Basamak")}
        ${formatMeasurement(seg.surface_rating_0_100, "Yüzey Puanı")}
        ${formatMeasurement(seg.obstacle_rating_0_100, "Engel Puanı")}
        ${formatMeasurement(seg.network_rating_0_100, "Ağ Puanı")}
        ${formatMeasurement(seg.crossing_rating_0_100, "Geçiş Puanı")}
      </ul>
      <h4>Kısıt ve Kriter Bulguları</h4>
      ${issuesHtml}
      ${renderSegmentWhatIfSection(whatIfOutcome.plan, whatIfOutcome.error)}
      <h4>Kanıt İzlenebilirliği (Provenance)</h4>
      <ul class="kv-list">${evidenceHtml}</ul>
    `;
  } catch (err) {
    panel.innerHTML = `<div class="alert alert-error">${escapeHtml(String(err))}</div>`;
  }
}

function populateNodeSelectors(): void {
  const startSel = el<HTMLSelectElement>("start-node-select");
  const endSel = el<HTMLSelectElement>("end-node-select");
  const nodes = state.dataset?.nodes ?? [];

  const optionsHtml = nodes
    .map(
      (n) =>
        `<option value="${escapeHtml(n.id)}">${escapeHtml(n.id)}${n.label ? ` (${escapeHtml(n.label)})` : ""}</option>`
    )
    .join("");

  startSel.innerHTML = optionsHtml;
  endSel.innerHTML = optionsHtml;

  if (nodes.some((n) => n.id === "N_HUB") && nodes.some((n) => n.id === "N_DEST_A")) {
    startSel.value = "N_HUB";
    endSel.value = "N_DEST_A";
  } else if (nodes.length >= 2) {
    startSel.value = nodes[0].id;
    endSel.value = nodes[nodes.length - 1].id;
  }
  updateExportLinks();
}

function resetRouteAnalysisPanels(): void {
  state.lastAltReport = null;
  state.selectedAltRank = null;
  state.lastWhatIfReport = null;
  el<HTMLDivElement>("route-result-box").textContent =
    'Başlangıç/hedef seçip "Rota Hesapla" düğmesine basın. Çıktılar yalnızca modellenmiş karar desteğidir; operasyonel/yasal onay değildir.';
  el<HTMLDivElement>("alt-routes-box").textContent =
    'K-en kısa döngüsüz aday rotaları ve Pareto ödünleşimlerini (uzunluk, puan, maliyet) görmek için "Pareto Alternatif Rotalar" düğmesine basın.';
  el<HTMLDivElement>("whatif-result-box").textContent =
    'Engelli segmentler için simüle edilmiş hipotetik mühendislik iyileştirmelerini ve açılan koridorları görmek için "What-If İyileştirme Simülasyonu" düğmesine basın. Eksik alanlar uydurulmaz, null kalır.';
}

async function runRouteQuery(): Promise<void> {
  const startNode = el<HTMLSelectElement>("start-node-select").value;
  const endNode = el<HTMLSelectElement>("end-node-select").value;
  const mode = el<HTMLSelectElement>("route-mode-select").value as RouteMode;
  const box = el<HTMLDivElement>("route-result-box");
  box.textContent = "Rota hesaplanıyor...";

  try {
    const res = await postRoute({
      dataset_id: state.activeDatasetId,
      profile_id: state.activeProfileId,
      start_node: startNode,
      end_node: endNode,
      mode,
    });
    state.lastRoute = res;
    state.selectedAltRank = null;
    renderGraph();
    if (state.lastAltReport) {
      renderAlternativeRoutes();
    }

    box.innerHTML = `
      <div>${routeStatusBadge(res.status)}
      ${res.segment_ids.length > 0 ? `<strong>Segmentler:</strong> ${escapeHtml(res.segment_ids.join(" → "))}` : ""}</div>
      ${res.length_m !== null ? `<div><strong>Toplam Uzunluk:</strong> ${res.length_m.toFixed(1)} m · <strong>Modellenmiş Maliyet:</strong> ${res.cost?.toFixed(2)}</div>` : ""}
      <p style="margin:0.4rem 0;">${escapeHtml(res.explanation ?? "")}</p>
      <div><strong>Hariç Tutulanlar:</strong> engelli=[${escapeHtml(res.exclusion_summary.blocked_segment_ids.join(", "))}], bilinmeyen=[${escapeHtml(res.exclusion_summary.unknown_segment_ids.join(", "))}]</div>
      <div><small>${escapeHtml(res.scope_disclaimer)}</small></div>
      ${res.warnings.length ? `<ul class="kv-list">${res.warnings.map((w) => `<li>${escapeHtml(w)}</li>`).join("")}</ul>` : ""}
    `;
    await loadRouteAudits();
  } catch (err) {
    const msg = err instanceof ApiError ? `API Hatası (${err.status}): ${err.message}` : String(err);
    box.innerHTML = `<div class="alert alert-error">${escapeHtml(msg)}</div>`;
  }
}

function renderAlternativeRoutes(): void {
  const box = el<HTMLDivElement>("alt-routes-box");
  const report = state.lastAltReport;
  if (!report) return;

  const frontBadge =
    report.pareto_front_ranks.length > 0
      ? `<span class="badge badge-pareto">Pareto Cephesi: #${escapeHtml(report.pareto_front_ranks.join(", #"))}</span>`
      : "";

  if (report.candidates.length === 0) {
    box.innerHTML = `
      <div>${routeStatusBadge(report.status)} ${frontBadge}</div>
      <p style="margin:0.4rem 0;">Bu başlangıç-hedef çifti için uygun alternatif aday rota bulunamadı.</p>
      <small>${escapeHtml(report.scope_disclaimer)}</small>
    `;
    return;
  }

  const list = document.createElement("div");
  list.className = "candidate-list";

  for (const cand of report.candidates) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `candidate-btn${state.selectedAltRank === cand.rank ? " is-selected" : ""}`;

    const paretoHtml = cand.is_pareto_optimal
      ? `<span class="badge badge-pareto">Pareto-Optimal</span>`
      : `<span class="badge badge-dominated">Baskılanmış</span>`;
    const uncHtml = cand.has_uncertainty
      ? `<span class="badge badge-unknown">Belirsizlik İçerir</span>`
      : "";
    const minScoreTxt =
      cand.min_segment_score !== null ? cand.min_segment_score.toFixed(1) : "null";
    const meanScoreTxt =
      cand.mean_segment_score !== null ? cand.mean_segment_score.toFixed(1) : "null";

    btn.innerHTML = `
      <div class="candidate-header">
        <strong>Aday #${cand.rank}</strong>
        ${paretoHtml}
        ${uncHtml}
      </div>
      <div><strong>Segmentler:</strong> ${escapeHtml(cand.segment_ids.join(" → "))}</div>
      <div class="candidate-meta">
        Uzunluk: ${cand.length_m.toFixed(1)} m · Maliyet: ${cand.cost.toFixed(2)} ·
        Min Skor: ${minScoreTxt} · Ort. Skor: ${meanScoreTxt}
      </div>
      <div class="candidate-meta">${escapeHtml(cand.tradeoff_note)}</div>
    `;

    btn.addEventListener("click", () => {
      state.selectedAltRank = cand.rank;
      state.lastRoute = {
        start_node: report.start_node,
        end_node: report.end_node,
        profile_id: report.profile_id,
        mode: report.mode,
        status: "found",
        segment_ids: [...cand.segment_ids],
        length_m: cand.length_m,
        cost: cand.cost,
        warnings: cand.has_uncertainty
          ? ["Seçilen Pareto aday rotası belirsiz veya doğrulanmamış segment içeriyor."]
          : [],
        exclusion_summary: {
          blocked_segment_ids: [],
          unknown_segment_ids: [],
          reasons_by_segment: {},
        },
        explanation: `Pareto Aday #${cand.rank}: ${cand.tradeoff_note}`,
        scope_disclaimer: report.scope_disclaimer,
        rule_version: state.segments[0]?.assessment?.rule_version ?? "0.1.0-exp",
      };
      renderGraph();
      renderAlternativeRoutes();
    });

    list.appendChild(btn);
  }

  box.innerHTML = `
    <div>
      ${routeStatusBadge(report.status)}
      ${frontBadge}
      <span class="badge ${report.is_synthetic ? "badge-synthetic" : "badge-imported"}">${report.is_synthetic ? "sentetik" : "içe aktarılan"}</span>
    </div>
    <p class="hint-text" style="margin:0.35rem 0 0;">Bir aday rotaya tıklayarak SVG grafikte segmentleri vurgulayın.</p>
  `;
  box.appendChild(list);

  const disclaimerEl = document.createElement("small");
  disclaimerEl.textContent = report.scope_disclaimer;
  box.appendChild(disclaimerEl);
}

async function runAlternativeRoutes(): Promise<void> {
  const startNode = el<HTMLSelectElement>("start-node-select").value;
  const endNode = el<HTMLSelectElement>("end-node-select").value;
  const mode = el<HTMLSelectElement>("route-mode-select").value as RouteMode;
  const box = el<HTMLDivElement>("alt-routes-box");
  box.textContent = "Pareto alternatif rotalar hesaplanıyor...";

  try {
    const report = await postRouteAlternatives({
      dataset_id: state.activeDatasetId,
      profile_id: state.activeProfileId,
      start_node: startNode,
      end_node: endNode,
      max_candidates: 5,
      mode,
    });
    state.lastAltReport = report;
    state.selectedAltRank = null;
    renderAlternativeRoutes();
  } catch (err) {
    const msg = err instanceof ApiError ? `API Hatası (${err.status}): ${err.message}` : String(err);
    box.innerHTML = `<div class="alert alert-error">${escapeHtml(msg)}</div>`;
  }
}

function renderCorridorWhatIf(): void {
  const box = el<HTMLDivElement>("whatif-result-box");
  const report = state.lastWhatIfReport;
  if (!report) return;

  const baseLen =
    report.baseline_route.length_m !== null
      ? `${report.baseline_route.length_m.toFixed(1)} m`
      : "null";
  const baseCost =
    report.baseline_route.cost !== null ? report.baseline_route.cost.toFixed(2) : "null";
  const remLen =
    report.remediated_route.length_m !== null
      ? `${report.remediated_route.length_m.toFixed(1)} m`
      : "null";
  const remCost =
    report.remediated_route.cost !== null
      ? report.remediated_route.cost.toFixed(2)
      : "null";

  const lenRed =
    report.length_reduction_m !== null
      ? `${report.length_reduction_m.toFixed(1)} m`
      : "null";
  const costRed =
    report.cost_reduction !== null ? report.cost_reduction.toFixed(2) : "null";

  const plansHtml =
    report.segment_plans.length === 0
      ? "<p>Bu koridorda iyileştirme gerektiren engelli/bilinmeyen segment bulunmadı.</p>"
      : report.segment_plans
          .map((plan) => {
            const oScore = plan.original_score !== null ? plan.original_score.toFixed(1) : "null";
            const pScore = plan.projected_score !== null ? plan.projected_score.toFixed(1) : "null";
            const actionsHtml =
              plan.actions.length === 0
                ? "<li>Ek müdahale yok</li>"
                : plan.actions
                    .map(
                      (a) =>
                        `<li><strong>${escapeHtml(a.action_type)}</strong> (<code>${escapeHtml(formatNullableValue(a.current_value))}</code> → <code>${escapeHtml(formatNullableValue(a.target_value))}</code>): ${escapeHtml(a.delta_description)}</li>`
                    )
                    .join("");
            return `
              <div class="whatif-plan-item">
                <div>
                  <strong>${escapeHtml(plan.segment_id)}</strong>:
                  ${statusBadge(plan.original_status)} (${oScore}) →
                  ${statusBadge(plan.projected_status)} (${pScore})
                  ${plan.requires_field_measurement ? `<span class="badge badge-unknown">Saha Ölçümü Gerekli</span>` : ""}
                </div>
                <ul class="kv-list" style="margin-bottom:0.15rem;">${actionsHtml}</ul>
              </div>
            `;
          })
          .join("");

  box.innerHTML = `
    <div>
      <span class="badge badge-sim">SİMÜLE HİPOTETİK SENARYO</span>
      <strong>${escapeHtml(report.start_node)} → ${escapeHtml(report.end_node)}</strong>
    </div>
    <div class="whatif-compare-grid">
      <div class="whatif-subbox">
        <strong>Baz Rota</strong>
        <div>${routeStatusBadge(report.baseline_route.status)}</div>
        <div>Segmentler: ${escapeHtml(report.baseline_route.segment_ids.join(" → ") || "-")}</div>
        <div>Uzunluk: ${baseLen} · Maliyet: ${baseCost}</div>
      </div>
      <div class="whatif-subbox">
        <strong>Simüle İyileşmiş Rota</strong>
        <div>${routeStatusBadge(report.remediated_route.status)}</div>
        <div>Segmentler: ${escapeHtml(report.remediated_route.segment_ids.join(" → ") || "-")}</div>
        <div>Uzunluk: ${remLen} · Maliyet: ${remCost}</div>
      </div>
    </div>
    <div>
      <strong>Açılan Segmentler:</strong> ${escapeHtml(report.unlocked_segments.join(", ") || "Yok")} ·
      <strong>Mesafe Kazancı:</strong> ${lenRed} ·
      <strong>Maliyet Kazancı:</strong> ${costRed}
    </div>
    ${
      report.remediated_route.status === "found" &&
      report.remediated_route.segment_ids.length > 0
        ? `<div style="margin:0.45rem 0;"><button id="preview-whatif-route-btn" type="button" class="btn-outline">Simüle Rotayı Grafikte Önizle</button></div>`
        : ""
    }
    <div style="margin-top:0.45rem;">${plansHtml}</div>
    <small>${escapeHtml(report.disclaimer)}</small>
  `;

  const previewBtn = document.getElementById("preview-whatif-route-btn");
  if (previewBtn) {
    previewBtn.addEventListener("click", () => {
      state.lastRoute = report.remediated_route;
      state.selectedAltRank = null;
      renderGraph();
      if (state.lastAltReport) {
        renderAlternativeRoutes();
      }
    });
  }
}

async function runCorridorWhatIf(): Promise<void> {
  const startNode = el<HTMLSelectElement>("start-node-select").value;
  const endNode = el<HTMLSelectElement>("end-node-select").value;
  const box = el<HTMLDivElement>("whatif-result-box");
  box.textContent = "What-If koridor simülasyonu çalıştırılıyor...";

  try {
    const report = await postRouteWhatIf({
      dataset_id: state.activeDatasetId,
      profile_id: state.activeProfileId,
      start_node: startNode,
      end_node: endNode,
    });
    state.lastWhatIfReport = report;
    renderCorridorWhatIf();
  } catch (err) {
    const msg = err instanceof ApiError ? `API Hatası (${err.status}): ${err.message}` : String(err);
    box.innerHTML = `<div class="alert alert-error">${escapeHtml(msg)}</div>`;
  }
}

function renderReadinessMatrix(): void {
  const box = el<HTMLDivElement>("matrix-box");
  const matrix = state.matrix;
  if (!matrix) {
    box.textContent = "Matris verisi henüz yüklenmedi.";
    return;
  }

  const provenanceBadge = matrix.is_synthetic
    ? `<span class="badge badge-synthetic">SENTETİK VERİ SETİ</span>`
    : `<span class="badge badge-imported">İÇE AKTARILAN (${escapeHtml(matrix.license_id)})</span>`;

  const cardsHtml = matrix.summaries
    .map((s) => {
      const isActive = s.profile_id === state.activeProfileId;
      const meanTxt = s.mean_score_0_100 !== null ? s.mean_score_0_100.toFixed(1) : "null";
      const covPct = Math.round(s.mean_coverage_0_1 * 100);
      return `
        <div class="matrix-summary-card${isActive ? " is-active" : ""}">
          <div>
            <span class="badge badge-synthetic">${escapeHtml(s.profile_source_type.toUpperCase())}</span>
            <strong>${escapeHtml(s.profile_name)}</strong>
          </div>
          <div class="matrix-cell-meta"><code>${escapeHtml(s.profile_id)}</code></div>
          <div class="progress-track" aria-label="Uyumlu uzunluk yüzdesi">
            <div class="progress-fill" style="width:${Math.max(0, Math.min(100, s.compatible_length_pct))}%"></div>
          </div>
          <div>
            <strong>Uyumlu Uzunluk:</strong> ${s.compatible_length_m.toFixed(1)} / ${s.total_length_m.toFixed(1)} m (${s.compatible_length_pct.toFixed(1)}%)
          </div>
          <div>
            <span class="badge badge-compatible">Uyumlu: ${s.compatible_count}</span>
            <span class="badge badge-blocked">Engelli: ${s.blocked_count}</span>
            <span class="badge badge-unknown">Bilinmeyen: ${s.unknown_count}</span>
          </div>
          <div class="matrix-cell-meta">
            Ort. Skor: <strong>${meanTxt}</strong> · Ort. Kapsam: <strong>%${covPct}</strong> · Toplam: ${s.total_segments} segment
          </div>
        </div>
      `;
    })
    .join("");

  const profileHeadersHtml = matrix.profile_ids
    .map(
      (pid) =>
        `<th class="${pid === state.activeProfileId ? "matrix-col-active" : ""}">${escapeHtml(pid)}</th>`
    )
    .join("");

  box.innerHTML = `
    <div style="margin-bottom:0.55rem;">
      ${provenanceBadge}
      <strong>Kural Sürümü:</strong> <code>${escapeHtml(matrix.rule_version)}</code> ·
      <strong>Atıf:</strong> ${escapeHtml(matrix.attribution)}
    </div>
    <div class="matrix-summary-grid">${cardsHtml}</div>
    <div class="matrix-table-wrapper">
      <table class="matrix-table" aria-label="Segment Bazlı Çoklu Profil Matrisi">
        <thead>
          <tr>
            <th>Segment</th>
            <th>Bağlantı</th>
            <th>Uzunluk</th>
            <th>Kaynak</th>
            ${profileHeadersHtml}
          </tr>
        </thead>
        <tbody id="matrix-table-body"></tbody>
      </table>
    </div>
    <p class="hint-text" style="margin-bottom:0;">${escapeHtml(matrix.scope_disclaimer)}</p>
  `;

  const tbody = el<HTMLTableSectionElement>("matrix-table-body");
  for (const row of matrix.segment_matrix) {
    const tr = document.createElement("tr");
    tr.tabIndex = 0;
    if (state.selectedSegmentId === row.segment_id) {
      tr.classList.add("is-selected");
    }

    const cellsHtml = matrix.profile_ids
      .map((pid) => {
        const cell = row.cells_by_profile[pid];
        if (!cell) return "<td>-</td>";
        const scoreTxt = cell.score_0_100 !== null ? cell.score_0_100.toFixed(1) : "null";
        const blockers =
          cell.blocking_criteria.length > 0
            ? `engel: ${cell.blocking_criteria.join(", ")}`
            : "";
        const unknowns =
          cell.unknown_criteria.length > 0
            ? `eksik: ${cell.unknown_criteria.join(", ")}`
            : "";
        const notes = [blockers, unknowns].filter(Boolean).join(" · ");
        return `
          <td class="${pid === state.activeProfileId ? "matrix-col-active" : ""}">
            ${statusBadge(cell.status)}
            <div class="matrix-cell-meta">Skor: ${scoreTxt} · Kapsam: %${Math.round(cell.coverage_0_1 * 100)}</div>
            ${notes ? `<div class="matrix-cell-meta">${escapeHtml(notes)}</div>` : ""}
          </td>
        `;
      })
      .join("");

    tr.innerHTML = `
      <td><strong>${escapeHtml(row.segment_id)}</strong>${row.segment_name ? `<div class="matrix-cell-meta">${escapeHtml(row.segment_name)}</div>` : ""}</td>
      <td>${escapeHtml(row.from_node)} → ${escapeHtml(row.to_node)}</td>
      <td>${row.length_m.toFixed(1)} m</td>
      <td><code>${escapeHtml(row.source_type)}</code></td>
      ${cellsHtml}
    `;

    const activateRow = () => {
      void selectSegment(row.segment_id);
    };
    tr.addEventListener("click", activateRow);
    tr.addEventListener("keydown", (ev: KeyboardEvent) => {
      if (ev.key === "Enter" || ev.key === " ") {
        ev.preventDefault();
        activateRow();
      }
    });
    tbody.appendChild(tr);
  }
}

async function loadReadinessMatrix(): Promise<void> {
  const box = el<HTMLDivElement>("matrix-box");
  box.textContent = "Çoklu profil hazırlık matrisi yükleniyor...";
  try {
    state.matrix = await fetchReadinessMatrix(state.activeDatasetId);
    renderReadinessMatrix();
  } catch (err) {
    const msg = err instanceof ApiError ? `Matris hatası (${err.status}): ${err.message}` : String(err);
    box.innerHTML = `<div class="alert alert-error">${escapeHtml(msg)}</div>`;
  }
}

function renderRouteAudits(): void {
  const box = el<HTMLDivElement>("audit-log-box");
  if (state.audits.length === 0) {
    box.innerHTML =
      "<p style='margin:0;'>Henüz kayıtlı rota denetim kaydı yok. \"Rota Hesapla\" çalıştırıldığında kayıtlar burada listelenir.</p>";
    return;
  }

  const rowsHtml = state.audits
    .map((a) => {
      const synBadge = a.is_synthetic
        ? `<span class="badge badge-synthetic">SENTETİK</span>`
        : `<span class="badge badge-imported">İÇE AKTARILAN</span>`;
      const lenTxt = a.length_m !== null ? `${a.length_m.toFixed(1)} m` : "null";
      const costTxt = a.cost !== null ? a.cost.toFixed(2) : "null";
      return `
        <tr>
          <td><strong>#${a.audit_id}</strong><div class="matrix-cell-meta">${escapeHtml(a.recorded_at)}</div></td>
          <td>${synBadge} <code>${escapeHtml(a.dataset_id)}</code></td>
          <td><code>${escapeHtml(a.profile_id)}</code></td>
          <td>${escapeHtml(a.start_node)} → ${escapeHtml(a.end_node)}<div class="matrix-cell-meta">${escapeHtml(a.mode)}</div></td>
          <td>${routeStatusBadge(a.status)}</td>
          <td>${escapeHtml(a.segment_ids.join(" → ") || "-")}</td>
          <td>${lenTxt} / ${costTxt}</td>
          <td><code>${escapeHtml(a.rule_version)}</code></td>
        </tr>
      `;
    })
    .join("");

  box.innerHTML = `
    <div class="audit-table-wrapper">
      <table class="audit-table" aria-label="SQLite Rota Denetim Geçmişi">
        <thead>
          <tr>
            <th>Kayıt</th>
            <th>Veri Seti</th>
            <th>Profil</th>
            <th>Başlangıç → Hedef</th>
            <th>Durum</th>
            <th>Segmentler</th>
            <th>Uzunluk / Maliyet</th>
            <th>Kural</th>
          </tr>
        </thead>
        <tbody>${rowsHtml}</tbody>
      </table>
    </div>
  `;
}

async function loadRouteAudits(): Promise<void> {
  const box = el<HTMLDivElement>("audit-log-box");
  try {
    state.audits = await fetchRouteAudits(25);
    renderRouteAudits();
  } catch (err) {
    const msg = err instanceof ApiError ? `Denetim geçmişi hatası (${err.status}): ${err.message}` : String(err);
    box.innerHTML = `<div class="alert alert-error">${escapeHtml(msg)}</div>`;
  }
}

async function handleCustomProfileSubmit(ev: SubmitEvent): Promise<void> {
  ev.preventDefault();
  const feedback = el<HTMLDivElement>("custom-profile-feedback");
  const submitBtn = el<HTMLButtonElement>("cp-submit-btn");

  const id = el<HTMLInputElement>("cp-id").value.trim();
  const name = el<HTMLInputElement>("cp-name").value.trim();
  const widthM = Number(el<HTMLInputElement>("cp-width").value);
  const marginM = Number(el<HTMLInputElement>("cp-margin").value);
  const slopePct = Number(el<HTMLInputElement>("cp-slope").value);
  const stepM = Number(el<HTMLInputElement>("cp-step").value);
  const requireNetwork = el<HTMLInputElement>("cp-network").checked;
  const netMinRaw = Number(el<HTMLInputElement>("cp-net-min").value);

  const showFeedback = (kind: "ok" | "error", msg: string) => {
    feedback.classList.remove("hidden");
    feedback.innerHTML = `<div class="alert alert-${kind}">${escapeHtml(msg)}</div>`;
  };

  if (!id || !name) {
    showFeedback("error", "Profil kimliği (ID) ve profil adı boş bırakılamaz.");
    return;
  }
  if (!Number.isFinite(widthM) || widthM <= 0) {
    showFeedback("error", "Genişlik 0'dan büyük geçerli bir sayı olmalıdır.");
    return;
  }
  if (!Number.isFinite(marginM) || marginM < 0) {
    showFeedback("error", "Yan güvenlik payı >= 0 olmalıdır.");
    return;
  }
  if (!Number.isFinite(slopePct) || slopePct < 0) {
    showFeedback("error", "Azami eğim >= 0 olmalıdır.");
    return;
  }
  if (!Number.isFinite(stepM) || stepM < 0) {
    showFeedback("error", "Azami basamak >= 0 olmalıdır.");
    return;
  }
  if (requireNetwork && (!Number.isFinite(netMinRaw) || netMinRaw < 0 || netMinRaw > 100)) {
    showFeedback("error", "Ağ kapsaması zorunlu iken minimum ağ puanı 0–100 aralığında olmalıdır.");
    return;
  }

  const payload: CustomProfileCreatePayload = {
    id,
    name,
    width_m: widthM,
    clearance_margin_m: marginM,
    max_abs_slope_pct: slopePct,
    max_step_m: stepM,
    require_network: requireNetwork,
    minimum_network_rating: requireNetwork ? netMinRaw : null,
    source_type: "hypothetical",
    provenance:
      "RobotReady web paneli üzerinden tanımlanan özel hipotetik profil (üretici şartnamesi değildir)",
  };

  submitBtn.disabled = true;
  try {
    const created = await postCustomProfile(payload);
    const profiles = await fetchProfiles();
    state.profiles = profiles.some((p) => p.id === created.id)
      ? profiles
      : [...profiles, created];
    renderProfileOptions(created.id);
    updateExportLinks();
    showFeedback(
      "ok",
      `Özel hipotetik profil kaydedildi ve seçildi: ${created.name} (${created.id}).`
    );
    await Promise.all([loadDatasetAndAssessments(false), loadReadinessMatrix()]);
  } catch (err) {
    const msg =
      err instanceof ApiError
        ? `Profil oluşturulamadı (${err.status}): ${err.message}`
        : String(err);
    showFeedback("error", msg);
  } finally {
    submitBtn.disabled = false;
  }
}

async function loadDatasetAndAssessments(resetNodes: boolean): Promise<void> {
  showGlobalError(null);
  state.lastRoute = null;
  resetRouteAnalysisPanels();

  const [dataset, segResp] = await Promise.all([
    fetchDataset(state.activeDatasetId),
    fetchSegmentsWithAssessments(state.activeDatasetId, state.activeProfileId),
  ]);
  state.dataset = dataset;
  state.segments = segResp.segments;

  renderProvenanceBanner();
  renderProfileSummary();
  if (resetNodes) {
    populateNodeSelectors();
  } else {
    updateExportLinks();
  }
  renderSegmentTable();
  renderGraph();

  if (state.segments.length > 0) {
    const keepCurrent = state.segments.some(
      (s) => s.segment.id === state.selectedSegmentId
    );
    const nextSegId = keepCurrent
      ? state.selectedSegmentId!
      : state.segments[0].segment.id;
    await selectSegment(nextSegId);
  }
}

async function loadVisionPanelStatus(): Promise<void> {
  const box = el<HTMLDivElement>("vision-status-box");
  const modeSelect = el<HTMLSelectElement>("vision-mode-select");
  try {
    const [st, compliance] = await Promise.all([
      fetchVisionStatus(),
      fetchVisionCompliance().catch(() => null),
    ]);
    state.visionStatus = st;
    state.visionCompliance = compliance;

    const real = st.real_provider;
    const badge = real.available
      ? `<span class="badge badge-compatible">GERÇEK MODEL HAZIR</span>`
      : `<span class="badge badge-unknown">GERÇEK MODEL YOK</span>`;
    if (!real.available) {
      modeSelect.value = "mock";
    }

    let complianceHtml = "";
    if (compliance) {
      const rc = compliance.real_provider_compliance;
      const pp = compliance.privacy_policy;
      const commBadge = rc.commercial_deployment_allowed
        ? `<span class="badge badge-compatible">TİCARİ İZİNLİ</span>`
        : `<span class="badge badge-blocked">TİCARİ KULLANIMA UYGUN DEĞİL</span>`;
      complianceHtml = `
        <hr class="panel-divider" style="margin:0.45rem 0;" />
        <div>${commBadge} <strong>Araştırma Değerlendirmesi:</strong> ${rc.research_eval_allowed ? "İzinli" : "İzinli Değil"}</div>
        <div><small>${escapeHtml(rc.action_required_for_commercial)}</small></div>
        <div><small>Dış bulut yüklemesi: ${String(pp.external_cloud_upload)} · KVKK/PII ipucu sınıfları: ${escapeHtml(pp.flagged_cue_classes.join(", "))}</small></div>
      `;
    }

    box.innerHTML = `
      <div>${badge} <strong>${escapeHtml(real.model_id)}</strong></div>
      <div><small>Lisans: ${escapeHtml(real.weight_license)}</small></div>
      <div><small>Ham yüklemeler diske kaydedilmez (persists_raw_uploads=${String(st.persists_raw_uploads)})</small></div>
      ${complianceHtml}
    `;
  } catch (err) {
    box.textContent = `Görüntü durumu alınamadı: ${String(err)}`;
  }
}

async function runVisionAnalyze(): Promise<void> {
  const fileInput = el<HTMLInputElement>("vision-file-input");
  const mode = el<HTMLSelectElement>("vision-mode-select").value as "real" | "mock";
  const box = el<HTMLDivElement>("vision-result-box");
  const file = fileInput.files?.[0];
  if (!file) {
    box.innerHTML = `<div class="alert alert-error">Lütfen JPEG, PNG veya WEBP formatında bir görsel seçin.</div>`;
    return;
  }

  box.textContent = "Görsel analiz ediliyor...";
  try {
    const res = await postVisionAnalyze(file, mode);
    const modeBadge = res.is_mock
      ? `<span class="badge badge-unknown">SİMÜLE MOCK ÇIKTI (GERÇEK MODEL DEĞİL)</span>`
      : `<span class="badge badge-compatible">GERÇEK MODEL ÇIKARIMI (${res.inference_time_ms} ms)</span>`;
    const classesHtml = res.detected_classes
      .map(
        (d) =>
          `<li><strong>${escapeHtml(d.label)}:</strong> %${(d.pixel_fraction * 100).toFixed(1)} piksel${d.mean_confidence !== null ? ` (güven: ${d.mean_confidence.toFixed(2)})` : ""}</li>`
      )
      .join("");

    box.innerHTML = `
      <div>${modeBadge}</div>
      <div><strong>Model:</strong> ${escapeHtml(res.model_id)} · <strong>Boyut:</strong> ${res.image_width}×${res.image_height} (${escapeHtml(res.image_format)})</div>
      <div><strong>Metrik Ölçümler:</strong> width_m=<code>null</code>, slope_pct=<code>null</code>, step_m=<code>null</code> (tek görselden metrik ölçüm null kalır)</div>
      <ul class="kv-list">${classesHtml}</ul>
      <small>${escapeHtml(res.uncertainty_note)}</small>
    `;
  } catch (err) {
    const msg = err instanceof ApiError ? `Hata (${err.status}): ${err.message}` : String(err);
    box.innerHTML = `<div class="alert alert-error">${escapeHtml(msg)}</div>`;
  }
}

async function bootstrap(): Promise<void> {
  try {
    const [datasets, profiles] = await Promise.all([
      fetchDatasets(),
      fetchProfiles(),
    ]);
    state.datasets = datasets;
    state.profiles = profiles;

    const dsSelect = el<HTMLSelectElement>("dataset-select");
    dsSelect.innerHTML = datasets
      .map(
        (d) =>
          `<option value="${escapeHtml(d.dataset_id)}">${d.is_synthetic ? "[SENTETİK] " : "[İÇE AKTARILAN] "}${escapeHtml(d.name)}</option>`
      )
      .join("");
    if (datasets.length > 0) {
      state.activeDatasetId = datasets[0].dataset_id;
      dsSelect.value = state.activeDatasetId;
    }

    const profSelect = el<HTMLSelectElement>("profile-select");
    renderProfileOptions(profiles[0]?.id ?? state.activeProfileId);

    dsSelect.addEventListener("change", () => {
      state.activeDatasetId = dsSelect.value;
      void Promise.all([loadDatasetAndAssessments(true), loadReadinessMatrix()]);
    });

    profSelect.addEventListener("change", () => {
      state.activeProfileId = profSelect.value;
      updateExportLinks();
      void loadDatasetAndAssessments(false).then(() => {
        if (state.matrix) {
          renderReadinessMatrix();
        }
      });
    });

    const onRouteSelectorChange = () => {
      renderGraph();
      updateExportLinks();
    };
    el<HTMLSelectElement>("start-node-select").addEventListener("change", onRouteSelectorChange);
    el<HTMLSelectElement>("end-node-select").addEventListener("change", onRouteSelectorChange);
    el<HTMLSelectElement>("route-mode-select").addEventListener("change", updateExportLinks);

    el<HTMLButtonElement>("plan-route-btn").addEventListener("click", () => {
      void runRouteQuery();
    });
    el<HTMLButtonElement>("alt-routes-btn").addEventListener("click", () => {
      void runAlternativeRoutes();
    });
    el<HTMLButtonElement>("whatif-route-btn").addEventListener("click", () => {
      void runCorridorWhatIf();
    });
    el<HTMLButtonElement>("vision-analyze-btn").addEventListener("click", () => {
      void runVisionAnalyze();
    });
    el<HTMLButtonElement>("refresh-audits-btn").addEventListener("click", () => {
      void loadRouteAudits();
    });

    const cpNetwork = el<HTMLInputElement>("cp-network");
    const cpNetMin = el<HTMLInputElement>("cp-net-min");
    cpNetMin.disabled = !cpNetwork.checked;
    cpNetwork.addEventListener("change", () => {
      cpNetMin.disabled = !cpNetwork.checked;
    });

    el<HTMLFormElement>("custom-profile-form").addEventListener("submit", (ev) => {
      void handleCustomProfileSubmit(ev);
    });

    await Promise.all([
      loadDatasetAndAssessments(true),
      loadVisionPanelStatus(),
      loadReadinessMatrix(),
      loadRouteAudits(),
    ]);
  } catch (err) {
    showGlobalError(`Başlangıç verileri yüklenemedi: ${String(err)}`);
  }
}

void bootstrap();
