import type {
  AlternativeRoutesReport,
  CorridorImprovementReport,
  CustomProfileCreatePayload,
  DatasetSummary,
  PedestrianNetworkDataset,
  ProfileReadinessMatrix,
  RobotProfile,
  RouteAuditRecord,
  RouteMode,
  RouteResult,
  SegmentAssessmentResponse,
  SegmentRemediationPlan,
  SegmentsListResponse,
  VisionAnalysisResult,
  VisionComplianceResponse,
  VisionStatusResponse,
} from "./types.js";

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, init);
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    try {
      const body = (await response.json()) as { detail?: unknown };
      if (body && body.detail !== undefined) {
        detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
      }
    } catch {
      // ignore non-JSON error body
    }
    throw new ApiError(response.status, detail);
  }
  return (await response.json()) as T;
}

export async function fetchProfiles(): Promise<RobotProfile[]> {
  const data = await requestJson<{ profiles: RobotProfile[] }>("/v1/profiles");
  return data.profiles;
}

export async function postCustomProfile(
  payload: CustomProfileCreatePayload
): Promise<RobotProfile> {
  return requestJson<RobotProfile>("/v1/profiles", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function fetchDatasets(): Promise<DatasetSummary[]> {
  const data = await requestJson<{ datasets: DatasetSummary[] }>("/v1/datasets");
  return data.datasets;
}

export async function fetchDataset(datasetId: string): Promise<PedestrianNetworkDataset> {
  const q = new URLSearchParams({ dataset_id: datasetId });
  return requestJson<PedestrianNetworkDataset>(`/v1/dataset?${q.toString()}`);
}

export async function fetchSegmentsWithAssessments(
  datasetId: string,
  profileId: string
): Promise<SegmentsListResponse> {
  const q = new URLSearchParams({ dataset_id: datasetId, profile_id: profileId });
  return requestJson<SegmentsListResponse>(`/v1/segments?${q.toString()}`);
}

export async function fetchSegmentAssessment(
  segmentId: string,
  datasetId: string,
  profileId: string
): Promise<SegmentAssessmentResponse> {
  const q = new URLSearchParams({ dataset_id: datasetId, profile_id: profileId });
  return requestJson<SegmentAssessmentResponse>(
    `/v1/segments/${encodeURIComponent(segmentId)}/assessment?${q.toString()}`
  );
}

export async function fetchSegmentWhatIf(
  segmentId: string,
  datasetId: string,
  profileId: string
): Promise<SegmentRemediationPlan> {
  const q = new URLSearchParams({ dataset_id: datasetId, profile_id: profileId });
  return requestJson<SegmentRemediationPlan>(
    `/v1/segments/${encodeURIComponent(segmentId)}/whatif?${q.toString()}`
  );
}

export async function postRoute(params: {
  dataset_id: string;
  profile_id: string;
  start_node: string;
  end_node: string;
  mode: RouteMode;
}): Promise<RouteResult> {
  return requestJson<RouteResult>("/v1/routes", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(params),
  });
}

export async function postRouteWhatIf(params: {
  dataset_id: string;
  profile_id: string;
  start_node: string;
  end_node: string;
  target_segment_ids?: string[] | null;
}): Promise<CorridorImprovementReport> {
  return requestJson<CorridorImprovementReport>("/v1/routes/whatif", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(params),
  });
}

export async function postRouteAlternatives(params: {
  dataset_id: string;
  profile_id: string;
  start_node: string;
  end_node: string;
  max_candidates?: number;
  mode?: RouteMode;
}): Promise<AlternativeRoutesReport> {
  return requestJson<AlternativeRoutesReport>("/v1/routes/alternatives", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(params),
  });
}

export async function fetchReadinessMatrix(
  datasetId: string,
  profileIds?: string[]
): Promise<ProfileReadinessMatrix> {
  const q = new URLSearchParams({ dataset_id: datasetId });
  if (profileIds && profileIds.length > 0) {
    for (const pid of profileIds) {
      q.append("profile_ids", pid);
    }
  }
  return requestJson<ProfileReadinessMatrix>(`/v1/matrix?${q.toString()}`);
}

export async function fetchRouteAudits(limit = 50): Promise<RouteAuditRecord[]> {
  const safeLimit = Math.max(1, Math.min(500, Math.trunc(limit)));
  const q = new URLSearchParams({ limit: String(safeLimit) });
  const data = await requestJson<{ audits: RouteAuditRecord[] }>(
    `/v1/audit/routes?${q.toString()}`
  );
  return data.audits;
}

export interface ExportUrlParams {
  datasetId: string;
  profileId?: string | null;
  startNode?: string | null;
  endNode?: string | null;
  mode?: RouteMode;
}

function appendExportQueryParams(q: URLSearchParams, params: ExportUrlParams): void {
  if (params.profileId && params.profileId.trim()) {
    q.set("profile_id", params.profileId.trim());
  }
  const start = params.startNode?.trim() ?? "";
  const end = params.endNode?.trim() ?? "";
  if (start && end && start !== end) {
    q.set("start_node", start);
    q.set("end_node", end);
    if (params.mode) {
      q.set("mode", params.mode);
    }
  }
}

export function buildExportGeoJsonUrl(params: ExportUrlParams): string {
  const q = new URLSearchParams({ dataset_id: params.datasetId });
  appendExportQueryParams(q, params);
  return `/v1/export/geojson?${q.toString()}`;
}

export function buildExportReportUrl(params: ExportUrlParams): string {
  const q = new URLSearchParams({ dataset_id: params.datasetId });
  appendExportQueryParams(q, params);
  return `/v1/export/report?${q.toString()}`;
}

export async function fetchVisionStatus(): Promise<VisionStatusResponse> {
  return requestJson<VisionStatusResponse>("/v1/vision/status");
}

export async function fetchVisionCompliance(): Promise<VisionComplianceResponse | null> {
  try {
    return await requestJson<VisionComplianceResponse>("/v1/vision/compliance");
  } catch (err) {
    if (
      err instanceof ApiError &&
      (err.status === 404 || err.status === 501 || err.status === 503)
    ) {
      return null;
    }
    throw err;
  }
}

export async function postVisionAnalyze(
  file: File,
  mode: "real" | "mock"
): Promise<VisionAnalysisResult> {
  const form = new FormData();
  form.append("file", file);
  const q = new URLSearchParams({ mode });
  return requestJson<VisionAnalysisResult>(`/v1/vision/analyze?${q.toString()}`, {
    method: "POST",
    body: form,
  });
}

