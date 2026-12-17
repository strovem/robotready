import { evaluationPanel } from "./evaluation.js";
import { studio } from "./studio.js";
import { editProfile } from "./editor.js";
import {
  ApiError, requestJson,
  fetchDataset,
  fetchDatasets,
  fetchProfiles,
  fetchSegmentAssessment,
  fetchSegmentsWithAssessments,
  fetchVisionCompliance,
  fetchVisionStatus,
  postImportOsmBbox,
  postRoute,
  postVisionAnalyze,
} from "./api.js";
import { renderLocalGeometryGraph } from "./graph_renderer.js";
import type {
  AssessmentStatus,
  DatasetSummary,
  Measurement,
  PedestrianNetworkDataset,
  RobotProfile,
  RouteMode,
  RouteResult,
  SegmentWithAssessment,
  VisionStatusResponse, VisionAnalysisResult,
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
  visionStatus: VisionStatusResponse | null;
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
  visionStatus: null,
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
    .replaceAll('"', "&quot;");
}

function statusBadge(status: AssessmentStatus): string {
  const labels: Record<AssessmentStatus, string> = {
    compatible: "compatible (uyumlu)",
    blocked: "blocked (engelli)",
    unknown: "unknown (bilinmiyor)",
  };
  return `<span class="badge badge-${status}">${labels[status]}</span>`;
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

function renderProfileSummary(): void {
  const profile = state.profiles.find((p) => p.id === state.activeProfileId);
  const box = el<HTMLDivElement>("profile-summary");
  if (!profile) {
    box.textContent = "Profil seçilmedi.";
    return;
  }
  editProfile(profile, created => {
    state.profiles.push(created);
    const select = el<HTMLSelectElement>("profile-select");
    select.add(new Option("[hipotetik] " + created.name, created.id));
    select.value = created.id;
    select.dispatchEvent(new Event("change"));
  });
  const reqWidth = (profile.width_m + 2 * profile.clearance_margin_m).toFixed(2);
  box.innerHTML = `
    <div><span class="badge badge-synthetic">${escapeHtml(profile.source_type.toUpperCase())}</span> <strong>${escapeHtml(profile.name)}</strong></div>
    <ul class="kv-list">
      <li><strong>Gerekli Net Genişlik:</strong> ${reqWidth} m (${profile.width_m} m + 2×${profile.clearance_margin_m} m)</li>
      <li><strong>Azami Eğim:</strong> %${profile.max_abs_slope_pct}</li>
      <li><strong>Azami Basamak:</strong> ${profile.max_step_m} m</li>
      <li><strong>Ağ Zorunluluğu:</strong> ${profile.require_network ? `Evet (min ${profile.minimum_network_rating ?? "null"})` : "Hayır"}</li>
      <li><strong>Batarya kapasitesi</strong> ${profile.battery_wh === null ? "Bilinmiyor" : profile.battery_wh + " Wh"}</li>
      <li><strong>Yüzey eşiği</strong> ${profile.require_surface_rating ? "Zorunlu · en az " + profile.minimum_surface_rating + "/100" : "Yalnızca iyileştirme hedefi"}</li>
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

let preview: string[] | null = null;
const refreshStudio = studio(() => state.selectedSegmentId, ids => {
  preview = ids;
  renderGraph();
});

let zoom = 1, x = 0, y = 0;

function navigate(move: string) {
  if (move === "in") zoom = Math.min(8, zoom * 2);
  if (move === "out") zoom = Math.max(1, zoom / 2);
  if (move === "reset") zoom = 1;
  const limit = (1-1/zoom)/2;
  const bound = (v:number) => Math.min(limit, Math.max(-limit,v));
  x = bound(x + (move === "east" ? 1 : move === "west" ? -1 : 0)/(4*zoom));
  y = bound(y + (move === "south" ? 1 : move === "north" ? -1 : 0)/(4*zoom));
  el("zoom").textContent = zoom + "×";
  document.querySelector("#graph-container svg")?.setAttribute("viewBox",
    [760*(limit+x),460*(limit+y),760/zoom,460/zoom].join(" "));
}

function renderGraph(): void {
  const container = el<HTMLDivElement>("graph-container");
  const startSel = el<HTMLSelectElement>("start-node-select");
  const endSel = el<HTMLSelectElement>("end-node-select");
  const routeSegs = new Set(preview ?? state.lastRoute?.segment_ids ?? []);

  renderLocalGeometryGraph(container, {
    coverage: el<HTMLInputElement>("coverage").checked,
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
  navigate("keep");
}

async function selectSegment(segmentId: string): Promise<void> {
  el("review-result").replaceChildren();
  state.selectedSegmentId = segmentId;
  renderSegmentTable();
  renderGraph();

  const panel = el<HTMLDivElement>("segment-detail-panel");
  panel.innerHTML = "<p>Segment değerlendirmesi yükleniyor...</p>";
  try {
    const detail = await fetchSegmentAssessment(
      segmentId,
      state.activeDatasetId,
      state.activeProfileId
    );
    if (state.selectedSegmentId !== segmentId || detail.dataset_id !== state.activeDatasetId ||
        detail.assessment.profile_id !== state.activeProfileId) return;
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
        ${seg.notes ? `<li><strong>Kaynak notları</strong> ${escapeHtml(seg.notes)}</li>` : ""}
        ${Object.entries(seg.infrastructure_tags ?? {}).map(([k,v]) => `<li>${escapeHtml(k)} · ${escapeHtml(String(v))}</li>`).join("")}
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
}

async function runRouteQuery(): Promise<void> {
  const context = state.dataset;
  const startNode = el<HTMLSelectElement>("start-node-select").value;
  const endNode = el<HTMLSelectElement>("end-node-select").value;
  const mode = el<HTMLSelectElement>("route-mode-select").value as RouteMode;
  const box = el<HTMLDivElement>("route-result-box");
  refreshStudio();
  box.textContent = "Rota hesaplanıyor...";

  try {
    const res = await postRoute({
      dataset_id: state.activeDatasetId,
      profile_id: state.activeProfileId,
      start_node: startNode,
      end_node: endNode,
      mode,
    });
    if (context !== state.dataset || res.profile_id !== state.activeProfileId ||
        startNode !== el<HTMLSelectElement>("start-node-select").value ||
        endNode !== el<HTMLSelectElement>("end-node-select").value ||
        mode !== el<HTMLSelectElement>("route-mode-select").value) return;
    state.lastRoute = res;
    renderGraph();

    const statusBadgeClass =
      res.status === "found"
        ? "badge-compatible"
        : res.status === "no_path"
          ? "badge-blocked"
          : "badge-unknown";

    box.innerHTML = `
      <div><span class="badge ${statusBadgeClass}">${escapeHtml(res.status.toUpperCase())}</span>
      ${res.segment_ids.length > 0 ? `<strong>Segmentler:</strong> ${escapeHtml(res.segment_ids.join(" → "))}` : ""}</div>
      ${res.length_m !== null ? `<div><strong>Toplam Uzunluk:</strong> ${res.length_m.toFixed(1)} m · <strong>Modellenmiş Maliyet:</strong> ${res.cost?.toFixed(2)}</div>` : ""}
      <p style="margin:0.4rem 0;">${escapeHtml(res.explanation ?? "")}</p>
      <div><strong>Hariç Tutulanlar:</strong> engelli=[${escapeHtml(res.exclusion_summary.blocked_segment_ids.join(", "))}], bilinmeyen=[${escapeHtml(res.exclusion_summary.unknown_segment_ids.join(", "))}]</div>
      <div><small>${escapeHtml(res.scope_disclaimer)}</small></div>
      ${res.warnings.length ? `<ul class="kv-list">${res.warnings.map((w) => `<li>${escapeHtml(w)}</li>`).join("")}</ul>` : ""}
    `;
  } catch (err) {
    const msg = err instanceof ApiError ? `API Hatası (${err.status}): ${err.message}` : String(err);
    box.innerHTML = `<div class="alert alert-error">${escapeHtml(msg)}</div>`;
  }
}

async function loadDatasetAndAssessments(resetNodes: boolean): Promise<void> {
  showGlobalError(null);
  state.lastRoute = null;
  const [dataset, segResp] = await Promise.all([
    fetchDataset(state.activeDatasetId),
    fetchSegmentsWithAssessments(state.activeDatasetId, state.activeProfileId),
  ]);
  if (dataset.dataset_id !== state.activeDatasetId || segResp.profile_id !== state.activeProfileId) return;
  state.dataset = dataset;
  state.segments = segResp.segments;

  renderProvenanceBanner();
  renderProfileSummary();
  if (resetNodes) {
    navigate("reset");
    populateNodeSelectors();
  }
  refreshStudio();
  el("route-result-box").replaceChildren();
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
    if (st.public_demo) {
      el("profile-editor").parentElement!.hidden = true;
      el("audits").hidden = true;
      el("vision-analyze-btn").hidden = true;
      modeSelect.disabled = true;
      el<HTMLInputElement>("vision-file-input").disabled = true;
      box.textContent = "Salt okunur demo · Görsel yükleme ve profil oluşturma kapalı.";
      return;
    }
    el("import-panel").hidden = false;
    const real = st.real_provider;
    modeSelect.querySelector<HTMLOptionElement>('option[value="combined"]')!.disabled =
      !real.available && !st.detector_provider.available && !st.depth_provider.available;
    modeSelect.options[1].disabled = !st.depth_provider.available;
    modeSelect.options[2].disabled = !st.detector_provider.available;
    modeSelect.onchange = () => {
      visionRequest++;
      el("frame-control").hidden = modeSelect.value !== "detector";
      el("vision-result-box").replaceChildren();
    };
    const badge = real.available
      ? `<span class="badge badge-compatible">SEGFORMER HAZIR</span>`
      : `<span class="badge badge-unknown">SEGFORMER YOK</span>`;
    const researchDisabled = real.reason === "research_disabled";
    if (!real.available) {
      modeSelect.options[0].text = "SegFormer kullanılamıyor";
      modeSelect.options[0].disabled = true;
      if (st.detector_provider.available || st.depth_provider.available) {
        modeSelect.value = st.detector_provider.available ? "detector" : "depth";
        modeSelect.dispatchEvent(new Event("change"));
      } else {
        modeSelect.value = "mock";
        modeSelect.dispatchEvent(new Event("change"));
      }
    }
    const complianceNote = compliance
      ? `<div><small>Ticari uyumluluk — SegFormer: ${compliance.real_provider_compliance.commercial_deployment_allowed ? "İzinli" : "Ticari kullanım kısıtlı"} · YOLOS/Depth: ${compliance.detector_provider_compliance.commercial_deployment_allowed || compliance.depth_provider_compliance.commercial_deployment_allowed ? "Apache-2.0" : "Kısıtlı/Kapalı"} · KVKK: harici yükleme yok</small></div>`
      : "";
    box.innerHTML = `
      <div>${badge} <strong>${escapeHtml(real.model_id)}</strong></div>
      ${real.available ? "" : researchDisabled ? "<p>Araştırma ağırlıkları sunucu ayarıyla kapalı.</p>" : `<p>${escapeHtml(real.reason ?? "Model yüklenemedi")} · Sunucuda vision bağımlılıklarını ve araştırma modelini kurun (setup_model --weights-only).</p>`}
      <div><small>Lisans: ${escapeHtml(real.weight_license)}</small></div>
      <div>YOLOS · ${st.detector_provider.available ? "Hazır" : escapeHtml(st.detector_provider.reason ?? "Kullanılamıyor")} · Apache-2.0</div>
      <div>Depth Anything · ${st.depth_provider.available ? "Hazır" : escapeHtml(st.depth_provider.reason ?? "Kullanılamıyor")} · Apache-2.0</div>
      ${!real.available && !st.detector_provider.available && !st.depth_provider.available
        ? "<p><strong>Yalnızca simülasyon kullanılabilir.</strong> Gerçek model çalışmıyor.</p>" : ""}
      ${!st.detector_provider.available || !st.depth_provider.available
        ? "<p>Windows paketinde Modeller-Kontrol.cmd ile durumu kontrol edin. YOLOS ve Depth Anything kurulumu için Modeller-Kur.cmd dosyasını çalıştırıp paneli yeniden başlatın.</p>" : ""}
      ${complianceNote}
      <div><small>Ham yüklemeler kalıcı saklanmaz (persists_raw_uploads=${String(st.persists_raw_uploads)})</small></div>
    `;
  } catch (err) {
    box.textContent = `Görüntü durumu alınamadı: ${String(err)}`;
  }
}

type RealMode = "real" | "depth" | "detector";
interface Combined {
  results: Partial<Record<RealMode, VisionAnalysisResult>>;
  skipped: Record<string, string>;
  box_coverage: {box_index:number; label:string; sidewalk:number; road:number; steps:number}[] | null;
  obstacle_cues: string[];
  surface_cues: string[];
}

let visionRequest = 0;
async function runVisionAnalyze(): Promise<void> {
  const fileInput = el<HTMLInputElement>("vision-file-input");
  const mode = el<HTMLSelectElement>("vision-mode-select").value as RealMode | "mock" | "combined";
  const box = el<HTMLDivElement>("vision-result-box");
  const file = fileInput.files?.[0];
  const id = state.selectedSegmentId;
  const dataset = state.dataset;
  if (!file) {
    box.innerHTML = `<div class="alert alert-error">Lütfen JPEG, PNG veya WEBP formatında bir görsel seçin.</div>`;
    return;
  }

  const request = ++visionRequest;
  box.textContent = "Görsel analiz ediliyor...";
  try {
    const previous = mode === "detector" ? el<HTMLInputElement>("previous-frame").files?.[0] : undefined;
    const form = new FormData();
    form.append("file", file);
    const combined = mode === "combined" ? await requestJson<Combined>("/v1/vision/combined", {
      method: "POST", body: form
    }) : null;
    const results = mode === "combined" ? combined!.results :
      { [mode]: await postVisionAnalyze(file, mode, previous) };
    if (request !== visionRequest) return;
    const cards = Object.entries(results).map(([key, res]) => {
      const modeBadge = res.is_mock
        ? `<span class="badge badge-unknown">SİMÜLE MOCK ÇIKTI (GERÇEK MODEL DEĞİL)</span>`
        : `<span class="badge badge-compatible">GERÇEK MODEL ÇIKARIMI</span>`;
      const classesHtml = res.detected_classes
        .map(
          (d) =>
            `<li><strong>${escapeHtml(d.label)}:</strong> %${(d.pixel_fraction * 100).toFixed(1)} piksel${d.mean_confidence !== null ? ` (güven: ${d.mean_confidence.toFixed(2)})` : ""}</li>`
        )
        .join("");

      return `
        <div>${modeBadge} · ${res.inference_time_ms.toFixed(0)} ms</div>
        ${res.overlay_png ? `<figure><img style="max-width:100%" src="data:image/png;base64,${res.overlay_png}" alt="Model çıktısı"><figcaption>${key === "depth" ? "Göreli derinlik" : key === "detector" ? "Turuncu kutular · olası engeller" : "Mavi kaldırım · mor taşıt yolu · sarı basamak · gri diğer yüzey · turuncu olası engel"}</figcaption></figure>` : ""}
        <small style="overflow-wrap:anywhere">${escapeHtml(res.weight_license)} · ${escapeHtml(res.inferred_at)} · ${escapeHtml(res.model_revision ?? "Simülasyon")}</small>
        <div><strong>Model:</strong> ${escapeHtml(res.model_id)} · <strong>Boyut:</strong> ${res.image_width}×${res.image_height} (${escapeHtml(res.image_format)})</div>
        <div><strong>Metrik Ölçümler:</strong> width_m=<code>null</code>, slope_pct=<code>null</code>, step_m=<code>null</code></div>
        <ul class="kv-list">${classesHtml}${res.boxes.map(b => `<li>${escapeHtml(b.label)} · ${b.score.toFixed(2)} · ${b.motion === "apparent_motion" ? "Görünür hareket" : b.motion === "no_resolved_motion" ? "Hareket ayırt edilemedi" : "Hareket bilinmiyor"}</li>`).join("")}</ul>
        <small>${escapeHtml(res.uncertainty_note)}</small>
      `;
    });
    const predictions = Object.values(results);
    const cues = (items: string[]) => items.length ? escapeHtml(items.join(", ")) : "İpucu yok";
    const skipped = combined ? Object.entries(combined.skipped).map(([k,v]) =>
      escapeHtml(k + " (" + v + ")")).join(", ") : "";
    const percent = (fraction:number) => (100*fraction).toLocaleString("tr-TR", {maximumFractionDigits:1}) + "%";
    const coverage = combined?.box_coverage;
    const overlap = !coverage ? "Yüzey ve nesne sonuçları birlikte gerekli." :
      !coverage.length ? "Nesne kutusu algılanmadı." : coverage.map(row =>
        `<div>#${row.box_index+1} ${escapeHtml(row.label)} · Kaldırım ${percent(row.sidewalk)} · Taşıt yolu ${percent(row.road)} · Basamak ${percent(row.steps)}</div>`
      ).join("");
    box.innerHTML = combined ? `
      <strong>Birleşik analiz · ${cards.length}/3 model</strong>
      <p>Yüzey adayları · ${cues(combined.surface_cues)}<br>Olası engeller · ${cues(combined.obstacle_cues)}</p>
      ${skipped ? "<p>Sonuç alınamadı · " + skipped + "</p>" : ""}
      <section><strong>Nesne kutusundaki yüzey payları</strong>
        ${overlap}
        <small>Oranlar görüntüdeki kutu alanına aittir. Nesne zemini gizleyebilir. Sıfır değer geçişin açık olduğunu göstermez.</small>
      </section>
      <p>Aynı kareden gelen bulgular bağımsız doğrulama sağlamaz. Geçiş genişliği ve engelin yolu kapatıp kapatmadığı bilinmiyor.</p>
      ${cards.join("<hr>")}` : cards.join("");
    if (predictions.length && predictions.every(r => !r.is_mock) && dataset && !dataset.is_synthetic && id) {
      const associate = document.createElement("button");
      const summary = document.createElement("p");
      associate.textContent = "Görsel " + id + " segmentine ait · geçici rota incelemesi yap";
      associate.onclick = async () => {
        if (dataset !== state.dataset || id !== state.selectedSegmentId) {
          summary.textContent = "Seçim değişti. Eşleştirme için görseli yeniden analiz edin.";
          return;
        }
        const payload = {
          dataset_id:dataset.dataset_id, profile_id:state.activeProfileId,
          start_node:el<HTMLSelectElement>("start-node-select").value,
          end_node:el<HTMLSelectElement>("end-node-select").value,
          reviews:{[id]:{vision:predictions.map(res => ({model_id:res.model_id,model_revision:res.model_revision,
            evidence:res.derived_evidence[0], obstacle_cues:res.potential_obstacle_cues,
            surface_cues:res.pedestrian_surface_cues}))}}
        };
        try {
          const result = await requestJson<{route:RouteResult;reviews:Record<string,{
            decision:string;recommendations:string[]}>}>("/v1/routes/review", {
              method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)
            });
          const review = result.reviews[id];
          summary.textContent = [dataset.name, payload.profile_id, id, review.decision,
            "Katı senaryo", payload.start_node+" → "+payload.end_node, result.route.status,
            result.route.segment_ids.join(" → "), ...review.recommendations,
            "Konum kullanıcı beyanıdır. Temel veriler değişmedi."].join(" · ");
        } catch (err) { summary.textContent=String(err); }
      };
      box.append(associate, summary);
    }
  } catch (err) {
    if (request !== visionRequest) return;
    const msg = err instanceof ApiError ? `Hata (${err.status}): ${err.message}` : String(err);
    box.innerHTML = `<div class="alert alert-error">${escapeHtml(msg)}</div>`;
  }
}

async function bootstrap(): Promise<void> {
  evaluationPanel();
  try {
    const [datasets, profileResponse] = await Promise.all([
      fetchDatasets(),
      fetchProfiles(),
    ]);
    state.datasets = datasets;
    const {profiles, profile_storage} = profileResponse;
    state.profiles = profiles;
    el("profile-storage").textContent = profile_storage === "sqlite"
      ? "Yeni profiller yapılandırılan yerel SQLite dosyasında saklanır."
      : "Profiller bu sunucu oturumunda tutulur. Kapatmadan önce JSON kopyasını indirin.";

    const dsSelect = el<HTMLSelectElement>("dataset-select");
    dsSelect.innerHTML = datasets
      .map(
        (d) =>
          `<option value="${escapeHtml(d.dataset_id)}">${d.is_synthetic ? "[SENTETİK] " : "[İÇE AKTARILAN] "}${escapeHtml(d.name)}</option>`
      )
      .join("");
    if (datasets.length > 0) {
      state.activeDatasetId = datasets.find(d => d.dataset_id === "synthetic_urban_grid_v0_1")?.dataset_id ?? datasets[0].dataset_id;
      dsSelect.value = state.activeDatasetId;
    }

    const profSelect = el<HTMLSelectElement>("profile-select");
    profSelect.innerHTML = profiles
      .map(
        (p) =>
          `<option value="${escapeHtml(p.id)}">[${escapeHtml(p.source_type)}] ${escapeHtml(p.name)}</option>`
      )
      .join("");
    if (profiles.length > 0) {
      state.activeProfileId = profiles[0].id;
      profSelect.value = state.activeProfileId;
    }

    dsSelect.addEventListener("change", () => {
      state.activeDatasetId = dsSelect.value;
      void loadDatasetAndAssessments(true);
    });

    profSelect.addEventListener("change", () => {
      state.activeProfileId = profSelect.value;
      void loadDatasetAndAssessments(false);
    });

    document.querySelectorAll<HTMLButtonElement>("#navigation button").forEach(button => {
      button.onclick = () => navigate(button.dataset.move!);
    });
    const form = el<HTMLFormElement>("geo-import");
    form.onsubmit = async event => {
      event.preventDefault();
      const fields = new FormData(form);
      const file = fields.get("file") as File;
      const message = el("geo-message");
      try {
        if (file.size > 5*1024*1024) throw Error("Dosya 5 MB sınırını aşıyor");
        const imported = await requestJson<DatasetSummary>("/v1/datasets/import-geojson", {
          method:"POST",headers:{"Content-Type":"application/json"},
          body:JSON.stringify({dataset_id:"geo_"+Date.now(), name:fields.get("name"),
            attribution:fields.get("attribution"),license_id:fields.get("license_id"),
            geojson:JSON.parse(await file.text())})
        });
        state.datasets.push(imported);
        dsSelect.add(new Option("[İÇE AKTARILAN] "+imported.name, imported.dataset_id));
        dsSelect.value = imported.dataset_id;
        dsSelect.dispatchEvent(new Event("change"));
        message.textContent = imported.segment_count+" segment yüklendi.";
      } catch (err) {message.textContent=String(err);}
    };
    const osmForm = el<HTMLFormElement>("osm-bbox-import");
    osmForm.onsubmit = async (event) => {
      event.preventDefault();
      const fields = new FormData(osmForm);
      const message = el("osm-message");
      message.textContent = "OSM mikro-bölge indiriliyor...";
      try {
        const imported = await postImportOsmBbox({
          dataset_id: String(fields.get("dataset_id") ?? "").trim(),
          name: String(fields.get("name") ?? "").trim(),
          min_lon: Number(fields.get("min_lon")),
          min_lat: Number(fields.get("min_lat")),
          max_lon: Number(fields.get("max_lon")),
          max_lat: Number(fields.get("max_lat")),
        });
        state.datasets.push(imported);
        dsSelect.add(new Option("[İÇE AKTARILAN] " + imported.name, imported.dataset_id));
        dsSelect.value = imported.dataset_id;
        dsSelect.dispatchEvent(new Event("change"));
        message.textContent = `${imported.segment_count} OSM segmenti (${imported.license_id}) yüklendi.`;
      } catch (err) {
        message.textContent = String(err);
      }
    };
    el("coverage").onchange = renderGraph;
    for (const id of ["start-node-select","end-node-select","route-mode-select"]) {
      el(id).onchange = () => {
        state.lastRoute = null;
        el("route-result-box").replaceChildren();
        refreshStudio();
      };
    }
    el<HTMLButtonElement>("plan-route-btn").addEventListener("click", () => {
      void runRouteQuery();
    });
    for (const input of ["vision-file-input", "previous-frame"]) {
      el(input).addEventListener("change", () => {
        visionRequest++;
        el("vision-result-box").replaceChildren();
      });
    }
    el<HTMLButtonElement>("vision-analyze-btn").addEventListener("click", () => {
      void runVisionAnalyze();
    });

    await Promise.all([loadDatasetAndAssessments(true), loadVisionPanelStatus()]);
  } catch (err) {
    showGlobalError(`Başlangıç verileri yüklenemedi: ${String(err)}`);
  }
}

void bootstrap();
