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

export type ProfileSourceType = "hypothetical" | "documented";

export interface RobotProfile {
  id: string;
  name: string;
  description: string | null;
  width_m: number;
  clearance_margin_m: number;
  max_abs_slope_pct: number;
  max_step_m: number;
  require_network: boolean;
  minimum_network_rating: number | null;
  minimum_surface_rating: number;
  incompatible_surfaces: string[];
  source_type: ProfileSourceType;
  provenance: string;
  profile_version: string;
}

export interface CustomProfileCreatePayload {
  id: string;
  name: string;
  description?: string | null;
  width_m: number;
  clearance_margin_m: number;
  max_abs_slope_pct: number;
  max_step_m: number;
  require_network?: boolean;
  minimum_network_rating?: number | null;
  minimum_surface_rating?: number;
  incompatible_surfaces?: string[];
  source_type?: ProfileSourceType;
  provenance?: string;
  profile_version?: string;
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

export interface RemediationAction {
  segment_id: string;
  action_type: string;
  current_value: string | number | boolean | null;
  target_value: string | number | boolean | null;
  delta_description: string;
}

export interface SegmentRemediationPlan {
  segment_id: string;
  profile_id: string;
  original_status: AssessmentStatus;
  projected_status: AssessmentStatus;
  original_score: number | null;
  projected_score: number | null;
  actions: RemediationAction[];
  requires_field_measurement: boolean;
}

export interface CorridorImprovementReport {
  start_node: string;
  end_node: string;
  profile_id: string;
  baseline_route: RouteResult;
  remediated_route: RouteResult;
  segment_plans: SegmentRemediationPlan[];
  unlocked_segments: string[];
  length_reduction_m: number | null;
  cost_reduction: number | null;
  disclaimer: string;
}

export interface CandidateRouteOption {
  rank: number;
  segment_ids: string[];
  node_path: string[];
  length_m: number;
  cost: number;
  min_segment_score: number | null;
  mean_segment_score: number | null;
  has_uncertainty: boolean;
  is_pareto_optimal: boolean;
  tradeoff_note: string;
}

export interface AlternativeRoutesReport {
  dataset_id: string;
  is_synthetic: boolean;
  start_node: string;
  end_node: string;
  profile_id: string;
  mode: RouteMode;
  status: RouteStatus;
  candidates: CandidateRouteOption[];
  pareto_front_ranks: number[];
  scope_disclaimer: string;
}

export interface SegmentProfileAssessmentCell {
  profile_id: string;
  status: AssessmentStatus;
  score_0_100: number | null;
  coverage_0_1: number;
  hard_checks_complete: boolean;
  uncertainty_exposed: boolean;
  blocking_criteria: string[];
  unknown_criteria: string[];
}

export interface SegmentCompatibilityRow {
  segment_id: string;
  segment_name: string | null;
  from_node: string;
  to_node: string;
  length_m: number;
  directed: boolean;
  source_type: SourceType;
  statuses_by_profile: Record<string, AssessmentStatus>;
  scores_by_profile: Record<string, number | null>;
  cells_by_profile: Record<string, SegmentProfileAssessmentCell>;
}

export interface ProfileReadinessSummary {
  profile_id: string;
  profile_name: string;
  profile_source_type: ProfileSourceType;
  total_segments: number;
  compatible_count: number;
  blocked_count: number;
  unknown_count: number;
  compatible_length_m: number;
  total_length_m: number;
  compatible_length_pct: number;
  mean_score_0_100: number | null;
  mean_coverage_0_1: number;
}

export interface ProfileReadinessMatrix {
  dataset_id: string;
  dataset_mode: DatasetMode;
  is_synthetic: boolean;
  attribution: string;
  license_id: string;
  profile_ids: string[];
  summaries: ProfileReadinessSummary[];
  segment_matrix: SegmentCompatibilityRow[];
  rule_version: string;
  scope_disclaimer: string;
}

export interface RouteAuditRecord {
  audit_id: number;
  recorded_at: string;
  dataset_id: string;
  is_synthetic: boolean;
  profile_id: string;
  start_node: string;
  end_node: string;
  mode: RouteMode;
  status: RouteStatus;
  segment_ids: string[];
  length_m: number | null;
  cost: number | null;
  rule_version: string;
}

export interface VisionLicenseComplianceReport {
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
  real_provider_compliance: VisionLicenseComplianceReport;
  mock_provider_compliance: VisionLicenseComplianceReport;
  privacy_policy: VisionPrivacyPolicy;
}

