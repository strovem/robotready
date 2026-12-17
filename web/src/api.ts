import type {
  DatasetSummary,
  PedestrianNetworkDataset,
  RobotProfile,
  RouteMode,
  RouteResult,
  SegmentAssessmentResponse,
  SegmentsListResponse,
  VisionAnalysisResult,
  VisionStatusResponse,
} from "./types.js";

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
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

export async function fetchVisionStatus(): Promise<VisionStatusResponse> {
  return requestJson<VisionStatusResponse>("/v1/vision/status");
}

export async function postVisionAnalyze(
  file: File,
  mode: "real" | "mock" | "depth" | "detector",
  previous?: File
): Promise<VisionAnalysisResult> {
  const form = new FormData();
  form.append("file", file);
  if (previous) form.append("previous", previous);
  const q = new URLSearchParams({ mode });
  return requestJson<VisionAnalysisResult>(`/v1/vision/analyze?${q.toString()}`, {
    method: "POST",
    body: form,
  });
}
