export type SourceType =
  | "synthetic"
  | "osm"
  | "licensed_imagery"
  | "user_image"
  | "manual"
  | "other";

export type EvidenceStatus = "observed" | "estimated" | "unknown";
export type AssessmentStatus = "compatible" | "blocked" | "unknown";
export type RouteMode = "strict" | "exploration_unverified";
export type RouteStatus = "found" | "no_path" | "invalid_input";
export type DatasetMode = "synthetic" | "imported" | "mixed";

export interface Evidence {
  id: string;
  source_type: SourceType;
  source_reference: string;
  license_id: string;
  observed_at: string | null;
  ingested_at: string;
  method: string;
  confidence: number | null;
  confidence_basis: string | null;
  status: EvidenceStatus;
  notes: string | null;
}

export interface Measurement {
  value: number | null;
  unit: "m" | "pct" | "rating_0_100" | "dimensionless";
  evidence_ids: string[];
  uncertainty_interval: [number, number] | null;
  method: string;
  status: EvidenceStatus;
}

export interface GeoJSONLineString {
  type: "LineString";
  coordinates: [number, number][];
}

export interface Segment {
  infrastructure_tags?: Record<string, string>;
  id: string;
  name: string | null;
  from_node: string;
  to_node: string;
  geometry: GeoJSONLineString;
  length_m: number;
  directed: boolean;
  direction_uncertain: boolean;
  pedestrian_allowed: boolean | null;
  hard_blocked_obstruction: boolean | null;
  surface_type: string | null;
  width_m: Measurement | null;
  slope_pct: Measurement | null;
  step_m: Measurement | null;
  surface_rating_0_100: Measurement | null;
  obstacle_rating_0_100: Measurement | null;
  crossing_rating_0_100: Measurement | null;
  network_rating_0_100: Measurement | null;
  evidence_refs: string[];
  source_type: SourceType;
  notes: string | null;
}

export interface GraphNode {
  id: string;
  coordinates: [number, number];
  label: string | null;
}

export interface PedestrianNetworkDataset {
  dataset_id: string;
  name: string;
  description: string;
  dataset_mode: DatasetMode;
  is_synthetic: boolean;
  attribution: string;
  license_id: string;
  created_at: string;
  nodes: GraphNode[];
  evidence: Evidence[];
  segments: Segment[];
}

export interface DatasetSummary {
  dataset_id: string;
  name: string;
  description: string;
  dataset_mode: DatasetMode;
  is_synthetic: boolean;
  attribution: string;
  license_id: string;
  node_count: number;
  segment_count: number;
}

export interface RobotProfile {
  height_m: number | null;
  length_m: number | null;
  turning_radius_m: number | null;
  ground_clearance_m: number | null;
  battery_wh: number | null;
  mobility?: "wheeled" | "quadruped" | "tracked" | "custom" | null;
  payload_category: string | null;
  id: string;
  name: string;
  description: string | null;
  width_m: number;
  clearance_margin_m: number;
  max_abs_slope_pct: number;
  max_step_m: number;
  require_network: boolean;
  minimum_network_rating: number | null;
  require_surface_rating: boolean;
  minimum_surface_rating: number;
  incompatible_surfaces: string[];
  source_type: "hypothetical" | "documented";
  provenance: string;
  profile_version: string;
}

export interface CriterionIssue {
  criterion: string;
  status: AssessmentStatus;
  is_hard_check: boolean;
  reason: string;
  evidence_ids: string[];
  uncertainty_note: string | null;
}

export interface ScoreResult {
  segment_id: string;
  profile_id: string;
  status: AssessmentStatus;
  issues: CriterionIssue[];
  criterion_scores: Record<string, number | null>;
  score_0_100: number | null;
  coverage_0_1: number;
  is_partial_coverage: boolean;
  hard_checks_complete: boolean;
  uncertainty_exposed: boolean;
  rule_version: string;
  source_types: SourceType[];
  evaluated_at: string;
}

export interface SegmentWithAssessment {
  segment: Segment;
  assessment: ScoreResult | null;
}

export interface SegmentsListResponse {
  dataset_id: string;
  dataset_mode: DatasetMode;
  is_synthetic: boolean;
  attribution: string;
  license_id: string;
  profile_id: string | null;
  segments: SegmentWithAssessment[];
}

export interface SegmentAssessmentResponse {
  dataset_id: string;
  dataset_mode: DatasetMode;
  is_synthetic: boolean;
  attribution: string;
  license_id: string;
  segment: Segment;
  assessment: ScoreResult;
  evidence: Evidence[];
}

export interface ExcludedSegmentSummary {
  blocked_segment_ids: string[];
  unknown_segment_ids: string[];
  reasons_by_segment: Record<string, string>;
}

export interface RouteResult {
  start_node: string;
  end_node: string;
  profile_id: string;
  mode: RouteMode;
  status: RouteStatus;
  segment_ids: string[];
  length_m: number | null;
  cost: number | null;
  warnings: string[];
  exclusion_summary: ExcludedSegmentSummary;
  explanation: string | null;
  scope_disclaimer: string;
  rule_version: string;
}

export interface VisionProviderInfo {
  reason?: string | null;
  provider_name: string;
  available: boolean;
  is_mock: boolean;
  model_id: string;
  model_revision: string | null;
  weight_license: string;
  upstream_model_id?: string;
  upstream_revision?: string;
  note?: string;
}

export interface VisionStatusResponse {
  public_demo: boolean;
  detector_provider: VisionProviderInfo;
  depth_provider: VisionProviderInfo;
  real_provider: VisionProviderInfo;
  mock_provider: VisionProviderInfo;
  max_upload_bytes: number;
  persists_raw_uploads: boolean;
}

export interface DetectedClassSummary {
  label: string;
  pixel_fraction: number;
  mean_confidence: number | null;
}

export interface VisionAnalysisResult {
  boxes: { label:string; score:number; motion:string }[];
  overlay_png: string | null;
  inferred_at: string;
  provider_name: string;
  is_mock: boolean;
  model_id: string;
  model_revision: string | null;
  weight_license: string;
  image_width: number;
  image_height: number;
  image_format: string;
  inference_time_ms: number;
  detected_classes: DetectedClassSummary[];
  pedestrian_surface_cues: string[];
  potential_obstacle_cues: string[];
  uncertainty_note: string;
  derived_evidence: Evidence[];
  metric_dimensions_extracted: {
    width_m: null;
    slope_pct: null;
    step_m: null;
  };
  raw_persisted: boolean;
}

export interface OSMBboxImportPayload {
  dataset_id: string;
  name: string;
  min_lon: number;
  min_lat: number;
  max_lon: number;
  max_lat: number;
  split_edges?: boolean;
}

export interface LicenseComplianceReport {
  provider_name: string;
  model_id: string;
  weight_license: string;
  is_mock: boolean;
  research_eval_allowed: boolean;
  commercial_deployment_allowed: boolean;
  action_required_for_commercial: string;
}

export interface VisionPrivacyPolicy {
  persists_raw_uploads: boolean;
  max_upload_bytes: number;
  external_cloud_upload: boolean;
  flagged_cue_classes: string[];
}

export interface VisionComplianceResponse {
  public_demo: boolean;
  research_enabled: boolean;
  real_provider_compliance: LicenseComplianceReport;
  detector_provider_compliance: LicenseComplianceReport;
  depth_provider_compliance: LicenseComplianceReport;
  mock_provider_compliance: LicenseComplianceReport;
  privacy_policy: VisionPrivacyPolicy;
}

export interface PrivacyAuditSummary {
  contains_personal_or_vehicle_cues: boolean;
  flagged_classes: string[];
  flagged_pixel_fraction: number;
  raw_persisted: boolean;
  privacy_recommendation: string;
}
