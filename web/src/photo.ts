import type { VisionAnalysisResult } from "./types.js";
import { requestJson } from "./api.js";

type Match = { segment_id: string; distance_m: number };
export type Nearby = {
  location_available?: boolean;
  count: number;
  candidates: Match[];
};
export type Photo = {
  page: number;
  title: string;
  url: string;
  date: string;
  author: string;
  license: string;
  licenseUrl: string;
  lat: number;
  lon: number;
  nearby: Nearby;
  vision: {
    model: string;
    revision: string;
    timestamp: string;
    license: string;
    uncertainty: string;
    objects: { label: string; score: number }[];
  };
};

export function matchPhoto(dataset: string, file: File) {
  const body = new FormData();
  body.append("file", file);
  return requestJson<Nearby>(
    "/v1/map/photo-nearby?" + new URLSearchParams({ dataset_id: dataset }),
    { method: "POST", body },
  );
}

// No filenames, GPS, raw image bytes or overlay data survive a panel change.
export function summary(r: VisionAnalysisResult) {
  const {
    model_id,
    model_revision,
    inferred_at,
    weight_license,
    boxes,
    detected_classes,
    uncertainty_note,
  } = r;
  return {
    model_id,
    model_revision,
    inferred_at,
    weight_license,
    uncertainty_note,
    detections: boxes.map((b) => b.label + " " + b.score.toFixed(2)),
    classes: detected_classes.map(
      (d) => d.label + " %" + (100 * d.pixel_fraction).toFixed(1),
    ),
  };
}
export const notes = new Map<string, ReturnType<typeof summary>>();
