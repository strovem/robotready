"""FastAPI HTTP transport layer for RobotReady (Milestones M2–M3+).

All assessment and routing decisions delegate directly to the deterministic
core (`profiles`, `score`, `route`) without duplicating decision logic.
Vision inference separates real model execution (`SegFormerONNXProvider`) from
explicitly labeled simulated test stubs (`MockVisionProvider`).
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .limits import RequestLimits
from robotready.core.compare import (
    MultiProfileRouteComparison,
    compare_profiles_on_route,
)
from robotready.core.pareto import (
    AlternativeRoutesReport,
    ProfileReadinessMatrix,
    compute_profile_readiness_matrix,
    find_alternative_routes,
)
from robotready.core.custom_profiles import (
    OSMBboxImportRequest,
    import_osm_bbox_to_dataset,
)
from robotready.core.energy import EnergyScenario, estimate
from robotready.core.profiles import get_default_profiles
from robotready.core.route import evaluate_dataset_segments, plan_route
from robotready.core.score import RULE_VERSION, evaluate_segment
from robotready.core.whatif import (
    CorridorImprovementReport,
    SegmentRemediationPlan,
    plan_segment_remediation,
    simulate_corridor_interventions,
)
from robotready.models import (
    DatasetMode, DatasetSummary,
    Evidence,
    PedestrianNetworkDataset,
    ProfileSourceType,
    RobotProfile,
    RouteMode,
    RouteResult,
    RouteStatus,
    ScoreResult,
    Segment,
    SourceType,
)
from robotready.providers.geo.exporter import (
    export_assessed_geojson,
    generate_markdown_audit_report,
)
from robotready.providers.geo.geojson_importer import (
    import_geojson_pedestrian_network,
    load_sample_geojson_dataset,
)
from robotready.providers.geo.osm_importer import (
    OSMProviderUnavailableError,
    load_imported_osm_dataset,
)
from robotready.providers.geo import atlas, photo
from robotready.providers.geo.synthetic import load_synthetic_dataset
from robotready.providers.storage.sqlite_store import (
    RobotReadySQLiteStore,
    RouteAuditRecord,
)
from robotready.providers.vision.base import (
    MAX_UPLOAD_BYTES,
    InvalidImageInputError,
    VisionAnalysisResult,
    VisionProvider,
    VisionProviderUnavailableError,
)
from threading import Lock
from functools import lru_cache
from robotready.providers.geo.area import AreaIndex
from robotready.core.gaps import GapReport, diagnose
from robotready.core.intelligence import Review, review
from robotready.providers.vision.combined import CombinedAnalysis, combine
from robotready.providers.vision.detector import Detector
from robotready.providers.vision.depth import DepthProvider
from robotready.providers.vision.mock_provider import MockVisionProvider
from robotready.providers.vision.privacy import (
    PERSONAL_AND_VEHICLE_CUE_LABELS,
    LicenseComplianceReport,
    PrivacyAuditSummary,
    audit_vision_privacy,
    check_vision_license_compliance,
)
from robotready.providers.vision.segformer_onnx import SegFormerONNXProvider


class SegmentWithAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    segment: Segment
    assessment: ScoreResult | None = None


class SegmentAssessmentResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_id: str
    dataset_mode: DatasetMode
    is_synthetic: bool
    attribution: str
    license_id: str
    segment: Segment
    assessment: ScoreResult
    evidence: list[Evidence]


class RouteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start_node: str = Field(min_length=1)
    end_node: str = Field(min_length=1)
    profile_id: str = Field(min_length=1)
    mode: RouteMode = RouteMode.STRICT
    dataset_id: str = Field(default="synthetic_urban_grid_v0_1", min_length=1)


class ReviewedRouteRequest(RouteRequest):
    reviews: dict[str, Review] = Field(min_length=1, max_length=32)


class RouteWhatIfRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start_node: str = Field(min_length=1)
    end_node: str = Field(min_length=1)
    profile_id: str = Field(min_length=1)
    dataset_id: str = Field(default="synthetic_urban_grid_v0_1", min_length=1)
    target_segment_ids: list[str] | None = None


class AlternativeRoutesRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start_node: str = Field(min_length=1)
    end_node: str = Field(min_length=1)
    profile_id: str = Field(min_length=1)
    dataset_id: str = Field(default="synthetic_urban_grid_v0_1", min_length=1)
    ranking: Literal["balanced", "distance", "risk", "coverage"] = "balanced"
    uncertainty_penalty: float = Field(default=0, ge=0, le=100)
    energy_scenario: EnergyScenario | None = None
    wh_per_km: float | None = Field(default=None, gt=0, le=1e6)
    max_candidates: int = Field(default=5, ge=1, le=50)
    mode: RouteMode = RouteMode.STRICT

    @model_validator(mode="after")
    def check_energy(self):
        estimate(0, self.wh_per_km, None, self.energy_scenario)
        return self


class RouteCompareRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    start_node: str = Field(min_length=1)
    end_node: str = Field(min_length=1)
    profile_ids: list[str] = Field(min_length=2, max_length=8)
    dataset_id: str = Field(default="synthetic_urban_grid_v0_1", min_length=1)
    mode: RouteMode = RouteMode.STRICT
    ranking: Literal["balanced", "distance", "risk", "coverage"] = "balanced"
    uncertainty_penalty: float = Field(default=0.0, ge=0.0, le=100.0)
    max_candidates: int = Field(default=3, ge=1, le=10)
    wh_per_km: float | None = Field(default=None, gt=0, le=1e6)
    wh_per_km_by_profile: dict[str, float] | None = None
    energy_scenario: EnergyScenario | None = None
    observations: dict[str, Review] = Field(default_factory=dict, max_length=32)


class GeoJSONImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    description: str = Field(default="User-imported permitted GeoJSON pedestrian network")
    license_id: str = Field(min_length=1)
    attribution: str = Field(min_length=1)
    geojson: dict[str, Any]


class ProfileCreatePayload(RobotProfile):
    source_type: ProfileSourceType = ProfileSourceType.HYPOTHETICAL
    provenance: str = Field(
        default="User-defined hypothetical profile via RobotReady API/UI",
        min_length=1,
    )


class VisionPrivacyPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")

    persists_raw_uploads: bool = False
    max_upload_bytes: int
    external_cloud_upload: bool = False
    flagged_cue_classes: list[str]


class VisionComplianceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    public_demo: bool
    research_enabled: bool
    real_provider_compliance: LicenseComplianceReport
    detector_provider_compliance: LicenseComplianceReport
    depth_provider_compliance: LicenseComplianceReport
    mock_provider_compliance: LicenseComplianceReport
    privacy_policy: VisionPrivacyPolicy


def load_available_datasets() -> dict[str, PedestrianNetworkDataset]:
    """Load synthetic fixture plus any available local GeoJSON / cached OSM datasets."""
    datasets: dict[str, PedestrianNetworkDataset] = {}

    synthetic_ds = load_synthetic_dataset()
    datasets[synthetic_ds.dataset_id] = synthetic_ds

    try:
        geojson_ds = load_sample_geojson_dataset()
        datasets[geojson_ds.dataset_id] = geojson_ds
    except FileNotFoundError:
        pass

    osm_ds = load_imported_osm_dataset()
    if osm_ds is not None:
        datasets[osm_ds.dataset_id] = osm_ds

    return datasets


WEB_DIST = Path(__file__).resolve().parents[3] / "web" / "dist"


def create_app(
    vision_provider: VisionProvider | None = None,
    store: RobotReadySQLiteStore | None = None,
    *, inventory=None, panorama_trial: bool = False, surface_trial: bool = False, street_context=None,
    street_notes: bool = False,
) -> FastAPI:
    """Construct the RobotReady FastAPI application."""
    real_vision: VisionProvider = (
        vision_provider if vision_provider is not None else SegFormerONNXProvider()
    )
    mock_vision = MockVisionProvider()
    providers = {"real": real_vision, "mock": mock_vision, "depth": DepthProvider(), "detector": Detector()}
    public = os.getenv("ROBOTREADY_PUBLIC_DEMO") == "1"
    shared = {k.strip() for k in os.getenv("ROBOTREADY_PUBLIC_DATASETS", "").split(",") if k.strip()}
    db_path = ":memory:" if public and not shared else os.getenv("ROBOTREADY_DB_PATH", ":memory:")
    sqlite_store = (
        store
        if store is not None
        else RobotReadySQLiteStore(db_path)
    )

    app = FastAPI(
        title="RobotReady Decision-Support API",
        version="0.1.0",
        description=(
            "Manufacturer-independent urban pedestrian readiness decision-support API. "
            "Modelled outputs only; not deployment-ready or a safety guarantee."
        ),
    )

    allow_research = not public and os.getenv("ROBOTREADY_ALLOW_RESEARCH", "1") == "1"

    def enabled(mode: str) -> bool:
        return not public and (mode != "real" or allow_research)

    def describe(mode: str):
        provider = providers[mode]
        if enabled(mode):
            return provider.status_info()
        return dict(available=False, is_mock=provider.is_mock, provider_name=provider.provider_name,
                    model_id=provider.provider_name, model_revision=None,
                    weight_license="disabled", reason="read_only_demo" if public else "research_disabled")

    app.add_middleware(RequestLimits, public=public)
    show_inventory = inventory is not None and not public
    if show_inventory:
        from .lake import register_inventory
        register_inventory(app, inventory)
    cities = atlas.catalog()
    local_layer = bool(not public and os.getenv("ROBOTREADY_LAKE") and os.getenv("ROBOTREADY_LOCAL_PREVIEW") == "1")
    if local_layer:
        from .lake import register
        register(app, Path(os.environ["ROBOTREADY_LAKE"]).resolve(), lambda key: _get_profile_or_404(key),
                 street_context, street_notes and panorama_trial and surface_trial)
    builtins = load_available_datasets()

    builtin_catalog = {key: DatasetSummary.from_dataset(ds) for key, ds in builtins.items()}

    def _catalog():
        summaries = sqlite_store.catalog(shared if public else None)
        return {**{ds.dataset_id: ds for ds in summaries}, **builtin_catalog}

    def _get_dataset_or_404(dataset_id: str) -> PedestrianNetworkDataset:
        if dataset_id in cities:
            return atlas.load_city(dataset_id)
        if public and dataset_id not in builtins and dataset_id not in shared:
            raise HTTPException(404, "Dataset not found")
        dataset = builtins.get(dataset_id) or sqlite_store.load_dataset(dataset_id)
        if dataset is None:
            raise HTTPException(404, "Dataset not found")
        return dataset

    @lru_cache(maxsize=4)
    def area_index(dataset_id: str):
        return AreaIndex(_get_dataset_or_404(dataset_id))

    @app.get("/v1/map/cities")
    def map_cities():
        return cities

    @app.get("/v1/map/context")
    def map_context(dataset_id: str):
        if dataset_id not in cities:
            raise HTTPException(404, "Unknown city")
        return FileResponse(atlas.ROOT / (dataset_id + ".context.json"))

    @app.get("/v1/map/network")
    def map_network(dataset_id: str, profile_id: str, west: float = -180,
                    south: float = -90, east: float = 180, north: float = 90):
        profile = _get_profile_or_404(profile_id)
        index = area_index(dataset_id)
        ds = index.dataset
        try:
            segments = list(index.select(west, south, east, north, 5001))
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        if len(segments) > 5000:
            raise HTTPException(422, "Daha küçük bir alan seçin (en fazla 5000 kesim).")
        refs = {e.id: e for e in ds.evidence}
        return dict(dataset_id=dataset_id, profile_id=profile_id, synthetic=ds.is_synthetic, local_layer=local_layer,
                    attribution=ds.attribution, license=ds.license_id,
                    segments=[atlas.map_record(s, evaluate_segment(s, profile, evidence_by_id=refs))
                              for s in segments])

    @app.get("/v1/area")
    def area(west: float, south: float, east: float, north: float,
             dataset_id: str = "synthetic_urban_grid_v0_1",
             profile_id: str = "narrow_robot_v1", limit: int = Query(500, ge=1, le=2000)):
        index = area_index(dataset_id)
        ds = index.dataset
        profile = _get_profile_or_404(profile_id)
        try:
            items = list(index.select(west, south, east, north, limit+1))
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        refs = {e.id: e for e in ds.evidence}
        return dict(dataset_id=ds.dataset_id, is_synthetic=ds.is_synthetic,
                    license_id=ds.license_id, attribution=ds.attribution,
                    selection="WGS84 envelope intersection", truncated=len(items)>limit,
                    segments=[SegmentWithAssessment(segment=seg, assessment=evaluate_segment(
                        seg, profile, evidence_by_id=refs)) for seg in items[:limit]])

    profiles_by_id = {p.id: p for p in get_default_profiles()}
    profile_storage = "read_only" if public else (
        "session" if sqlite_store.db_path == ":memory:" else "sqlite")
    local_limit = 32 - len(profiles_by_id)
    if not public:
        for stored_profile in sqlite_store.local_profiles(local_limit):
            profiles_by_id.setdefault(stored_profile.id, stored_profile)
    profile_lock = Lock()

    def _get_profile_or_404(profile_id: str) -> RobotProfile:
        if profile_id not in profiles_by_id:
            raise HTTPException(404, "Unknown profile")
        return profiles_by_id[profile_id]

    @app.post("/v1/profiles", status_code=201)
    def add_profile(payload: ProfileCreatePayload) -> RobotProfile:
        profile = RobotProfile.model_validate(payload.model_dump())
        if not re.fullmatch(r"[\w.-]{1,128}", profile.id) or profile.id in {"__proto__", "constructor", "prototype"}:
            raise HTTPException(422, "Invalid local profile ID")
        if profile.source_type != "hypothetical":
            raise HTTPException(422, "Only hypothetical profiles may be added locally")
        with profile_lock:
            if profile.id in profiles_by_id:
                raise HTTPException(409, "Profile ID already exists")
            if len(profiles_by_id) >= 32:
                raise HTTPException(409, "Local profile limit reached")
            try:
                inserted = sqlite_store.add_profile(profile, local_limit)
            except ValueError as exc:
                raise HTTPException(413, str(exc)) from exc
            if not inserted:
                raise HTTPException(409, "Profile ID exists or local profile limit reached")
            profiles_by_id[profile.id] = profile
        return profile

    def _get_segment_or_404(
        dataset: PedestrianNetworkDataset, segment_id: str
    ) -> Segment:
        seg = next((s for s in dataset.segments if s.id == segment_id), None)
        if seg is None:
            raise HTTPException(
                status_code=404,
                detail=f"Segment '{segment_id}' not found in dataset '{dataset.dataset_id}'",
            )
        return seg

    @app.get("/health")
    def health() -> dict[str, object]:
        ids = sqlite_store.dataset_ids(shared if public else None)
        profiles = list(profiles_by_id.values())
        ready = {mode: p.provider_name for mode, p in providers.items()
                 if enabled(mode) and not p.is_mock and p.is_available()}
        return {
            "status": "ok",
            "rule_version": RULE_VERSION,
            "datasets_available": list(dict.fromkeys([*ids, *builtins])),
            "profiles_available": [p.id for p in profiles],
            "vision_provider": ready.get("real", "unavailable"),
            "vision_real_available": "real" in ready,
            "available_vision_modes": list(ready),
            "vision_uploads_enabled": not public,
            "profile_storage": profile_storage,
        }

    @app.get("/v1/profiles")
    def list_profiles() -> dict[str, object]:
        return {"profiles": list(profiles_by_id.values()), "profile_storage": profile_storage,
                **({"surface_trial": True} if surface_trial and panorama_trial and local_layer else {}),
                **({"panorama_trial": True} if panorama_trial and local_layer else {}),
                **({"filename_inventory": True} if show_inventory else {})}

    @app.get("/v1/datasets")
    def list_datasets() -> dict[str, list[DatasetSummary]]:
        return {"datasets": list(_catalog().values())}

    @app.post("/v1/datasets/import-geojson", response_model=DatasetSummary)
    def import_geojson_dataset(request: GeoJSONImportRequest) -> DatasetSummary:
        try:
            dataset = import_geojson_pedestrian_network(
                request.geojson,
                dataset_id=request.dataset_id,
                name=request.name,
                description=request.description,
                source_type=SourceType.MANUAL,
                source_reference=f"api://geojson-import/{request.dataset_id}",
                license_id=request.license_id,
                attribution=request.attribution,
                dataset_mode=DatasetMode.IMPORTED,
                is_synthetic=False,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        if dataset.dataset_id in builtins or dataset.dataset_id in cities:
            raise HTTPException(409, "Reserved dataset ID")
        sqlite_store.save_dataset(dataset)
        area_index.cache_clear()
        return DatasetSummary.from_dataset(dataset)

    @app.post("/v1/datasets/import-osm-bbox", response_model=DatasetSummary)
    def import_osm_bbox_dataset(request: OSMBboxImportRequest) -> DatasetSummary:
        if request.dataset_id in builtins or request.dataset_id in cities:
            raise HTTPException(409, "Reserved dataset ID")
        try:
            dataset = import_osm_bbox_to_dataset(request)
        except OSMProviderUnavailableError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        sqlite_store.save_dataset(dataset)
        area_index.cache_clear()
        return DatasetSummary.from_dataset(dataset)

    @app.get("/v1/dataset", response_model=PedestrianNetworkDataset)
    def get_dataset(
        dataset_id: str = Query(default="synthetic_urban_grid_v0_1"),
    ) -> PedestrianNetworkDataset:
        return _get_dataset_or_404(dataset_id)

    @app.get("/v1/segments")
    def list_segments(
        dataset_id: str = Query(default="synthetic_urban_grid_v0_1"),
        profile_id: str | None = Query(default=None),
    ) -> dict[str, object]:
        dataset = _get_dataset_or_404(dataset_id)
        assessments: dict[str, ScoreResult] = {}
        if profile_id is not None:
            profile = _get_profile_or_404(profile_id)
            assessments = evaluate_dataset_segments(dataset, profile)

        items = [
            SegmentWithAssessment(
                segment=seg,
                assessment=assessments.get(seg.id),
            )
            for seg in dataset.segments
        ]
        return {
            "dataset_id": dataset.dataset_id,
            "dataset_mode": dataset.dataset_mode.value,
            "is_synthetic": dataset.is_synthetic,
            "attribution": dataset.attribution,
            "license_id": dataset.license_id,
            "profile_id": profile_id,
            "segments": items,
        }

    @app.post("/v1/segments/{segment_id}/review")
    def review_segment(segment_id: str, request: Review,
                       dataset_id: str = "synthetic_urban_grid_v0_1",
                       profile_id: str = "narrow_robot_v1"):
        ds = _get_dataset_or_404(dataset_id)
        try:
            return review(_get_segment_or_404(ds, segment_id),
                          _get_profile_or_404(profile_id), ds.evidence, request)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.get(
        "/v1/segments/{segment_id}/assessment",
        response_model=SegmentAssessmentResponse,
    )
    def assess_segment(
        segment_id: str,
        profile_id: str = Query(default="narrow_robot_v1"),
        dataset_id: str = Query(default="synthetic_urban_grid_v0_1"),
    ) -> SegmentAssessmentResponse:
        dataset = _get_dataset_or_404(dataset_id)
        profile = _get_profile_or_404(profile_id)
        seg = _get_segment_or_404(dataset, segment_id)

        evidence_by_id = {ev.id: ev for ev in dataset.evidence}
        score_result = evaluate_segment(seg, profile, evidence_by_id=evidence_by_id)
        referenced_ids = seg.all_measurement_evidence_ids()
        segment_evidence = [
            ev for ev in dataset.evidence if ev.id in referenced_ids
        ]

        return SegmentAssessmentResponse(
            dataset_id=dataset.dataset_id,
            dataset_mode=dataset.dataset_mode,
            is_synthetic=dataset.is_synthetic,
            attribution=dataset.attribution,
            license_id=dataset.license_id,
            segment=seg,
            assessment=score_result,
            evidence=segment_evidence,
        )

    @app.get(
        "/v1/segments/{segment_id}/whatif",
        response_model=SegmentRemediationPlan,
    )
    def whatif_segment(
        segment_id: str,
        profile_id: str = Query(default="narrow_robot_v1"),
        dataset_id: str = Query(default="synthetic_urban_grid_v0_1"),
    ) -> SegmentRemediationPlan:
        dataset = _get_dataset_or_404(dataset_id)
        profile = _get_profile_or_404(profile_id)
        seg = _get_segment_or_404(dataset, segment_id)
        evidence_by_id = {ev.id: ev for ev in dataset.evidence}
        return plan_segment_remediation(seg, profile, evidence_by_id=evidence_by_id)

    @app.post("/v1/routes", response_model=RouteResult)
    def compute_route(request: RouteRequest) -> RouteResult:
        dataset = _get_dataset_or_404(request.dataset_id)
        profile = _get_profile_or_404(request.profile_id)
        result = plan_route(
            dataset,
            start_node=request.start_node,
            end_node=request.end_node,
            profile=profile,
            mode=request.mode,
        )
        if not public:
            sqlite_store.record_route_audit(dataset, result)
        return result

    @app.get("/v1/routes/evidence-gaps")
    def evidence_gaps(dataset_id: str, profile_id: str, start_node: str, end_node: str) -> GapReport:
        dataset = _get_dataset_or_404(dataset_id)
        profile = _get_profile_or_404(profile_id)
        try:
            return diagnose(dataset, profile, start_node, end_node)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.post("/v1/routes/review")
    def reviewed_route(request: ReviewedRouteRequest):
        ds = _get_dataset_or_404(request.dataset_id)
        profile = _get_profile_or_404(request.profile_id)
        scores = evaluate_dataset_segments(ds, profile)
        reports = {}
        try:
            for key, payload in request.reviews.items():
                reports[key] = review(_get_segment_or_404(ds, key), profile, ds.evidence, payload)
                scores[key] = reports[key]["assessment"]
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        result = plan_route(ds, request.start_node, request.end_node, profile,
                            request.mode, assessments=scores)
        result.warnings.append("Temporary evidence scenario. No changes to dataset or baseline route.")
        return dict(dataset_id=ds.dataset_id, is_synthetic=ds.is_synthetic, attribution=ds.attribution,
                    license_id=ds.license_id, route=result, reviews=reports)

    @app.post("/v1/routes/whatif", response_model=CorridorImprovementReport)
    def whatif_route(request: RouteWhatIfRequest) -> CorridorImprovementReport:
        dataset = _get_dataset_or_404(request.dataset_id)
        profile = _get_profile_or_404(request.profile_id)
        try:
            return simulate_corridor_interventions(
                dataset,
                start_node=request.start_node,
                end_node=request.end_node,
                profile=profile,
                target_segment_ids=request.target_segment_ids,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/v1/routes/alternatives", response_model=AlternativeRoutesReport)
    def alternative_routes(request: AlternativeRoutesRequest) -> AlternativeRoutesReport:
        dataset = _get_dataset_or_404(request.dataset_id)
        profile = _get_profile_or_404(request.profile_id)
        if public and request.max_candidates > 5:
            raise HTTPException(422, "Demo supports up to five alternatives")
        return find_alternative_routes(
            dataset,
            start_node=request.start_node,
            end_node=request.end_node,
            profile=profile,
            max_candidates=request.max_candidates,
            wh_per_km=request.wh_per_km,
            energy_scenario=request.energy_scenario,
            ranking=request.ranking,
            uncertainty_penalty=request.uncertainty_penalty,
            mode=request.mode,
        )

    @app.post(
        "/v1/routes/compare",
        response_model=MultiProfileRouteComparison,
        response_model_by_alias=True,
    )
    def compare_routes(request: RouteCompareRequest) -> MultiProfileRouteComparison:
        if public and request.max_candidates > 5:
            raise HTTPException(422, "Demo supports up to five alternatives")
        if len(set(request.profile_ids)) != len(request.profile_ids):
            raise HTTPException(422, "Duplicate profile IDs are not allowed")
        dataset = _get_dataset_or_404(request.dataset_id)
        profiles = [_get_profile_or_404(pid) for pid in request.profile_ids]
        try:
            return compare_profiles_on_route(
                dataset,
                request.start_node,
                request.end_node,
                profiles,
                observations_by_segment=request.observations,
                mode=request.mode,
                ranking=request.ranking,
                uncertainty_penalty=request.uncertainty_penalty,
                max_candidates=request.max_candidates,
                wh_per_km=request.wh_per_km,
                wh_per_km_by_profile=request.wh_per_km_by_profile,
                energy_scenario=request.energy_scenario,
            )
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.get("/v1/matrix", response_model=ProfileReadinessMatrix)
    def profile_readiness_matrix(
        dataset_id: str = Query(default="synthetic_urban_grid_v0_1"),
        profile_ids: list[str] | None = Query(default=None),
    ) -> ProfileReadinessMatrix:
        dataset = _get_dataset_or_404(dataset_id)
        if profile_ids and len(profile_ids) > 32:
            raise HTTPException(422, "Too many profiles")
        profiles = (
            [_get_profile_or_404(pid) for pid in profile_ids]
            if profile_ids is not None
            else list(profiles_by_id.values())
        )
        try:
            return compute_profile_readiness_matrix(dataset, profiles=profiles)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/v1/export/geojson")
    def export_geojson(
        dataset_id: str = Query(default="synthetic_urban_grid_v0_1"),
        profile_id: str = Query(default="narrow_robot_v1"),
        start_node: str | None = Query(default=None),
        end_node: str | None = Query(default=None),
        mode: RouteMode = Query(default=RouteMode.STRICT),
    ) -> dict[str, Any]:
        dataset = _get_dataset_or_404(dataset_id)
        profile = _get_profile_or_404(profile_id)
        has_start = start_node is not None and bool(start_node.strip())
        has_end = end_node is not None and bool(end_node.strip())
        if has_start != has_end:
            raise HTTPException(
                status_code=400,
                detail="Both start_node and end_node must be provided together to highlight a route.",
            )
        route: RouteResult | None = None
        if has_start and has_end:
            assert start_node is not None and end_node is not None
            route = plan_route(
                dataset,
                start_node=start_node.strip(),
                end_node=end_node.strip(),
                profile=profile,
                mode=mode,
            )
            if route.status == RouteStatus.INVALID_INPUT:
                raise HTTPException(
                    status_code=400,
                    detail=route.explanation or "Invalid start_node or end_node for route.",
                )
        return export_assessed_geojson(dataset, profile, route=route)

    @app.get("/v1/export/report")
    def export_markdown_report(
        dataset_id: str = Query(default="synthetic_urban_grid_v0_1"),
        profile_id: str | None = Query(default=None),
        start_node: str | None = Query(default=None),
        end_node: str | None = Query(default=None),
        mode: RouteMode = Query(default=RouteMode.STRICT),
    ) -> Response:
        dataset = _get_dataset_or_404(dataset_id)
        selected_profile = (
            _get_profile_or_404(profile_id) if profile_id is not None else None
        )
        has_start = start_node is not None and bool(start_node.strip())
        has_end = end_node is not None and bool(end_node.strip())
        if has_start != has_end:
            raise HTTPException(
                status_code=400,
                detail="Both start_node and end_node must be provided together to include a route summary.",
            )
        route: RouteResult | None = None
        if has_start and has_end:
            assert start_node is not None and end_node is not None
            route_profile = (
                selected_profile
                if selected_profile is not None
                else _get_profile_or_404("narrow_robot_v1")
            )
            route = plan_route(
                dataset,
                start_node=start_node.strip(),
                end_node=end_node.strip(),
                profile=route_profile,
                mode=mode,
            )
            if route.status == RouteStatus.INVALID_INPUT:
                raise HTTPException(
                    status_code=400,
                    detail=route.explanation or "Invalid start_node or end_node for route.",
                )
        profiles_arg = (
            [selected_profile] if selected_profile is not None else list(profiles_by_id.values())
        )
        markdown = generate_markdown_audit_report(
            dataset,
            profiles=profiles_arg,
            route=route,
        )
        safe_id = "".join(
            ch if ch.isalnum() or ch in "-_." else "_" for ch in dataset.dataset_id
        )
        return Response(
            content=markdown,
            media_type="text/markdown",
            headers={
                "Content-Disposition": f'inline; filename="{safe_id}_audit_report.md"'
            },
        )

    @app.get("/v1/audit/routes")
    def list_route_audits(
        limit: int = Query(default=50, ge=1, le=500),
    ) -> dict[str, list[RouteAuditRecord]]:
        return {"audits": sqlite_store.list_route_audits(limit=limit)}

    @app.get("/v1/vision/evaluation", response_class=FileResponse)
    def vision_evaluation() -> FileResponse:
        path = Path(__file__).resolve().parents[3] / "data/manifests/urban_eval.json"
        if not path.is_file():
            raise HTTPException(404, "No evaluation report installed")
        return FileResponse(path, media_type="application/json")

    @app.get("/v1/vision/status")
    def vision_status() -> dict[str, object]:
        return {
            "public_demo": public,
            "real_provider": describe("real"),
            "mock_provider": describe("mock"),
            "detector_provider": describe("detector"),
            "depth_provider": describe("depth"),
            "max_upload_bytes": MAX_UPLOAD_BYTES,
            "persists_raw_uploads": False,
        }

    @app.get("/v1/vision/compliance", response_model=VisionComplianceResponse)
    def vision_compliance() -> VisionComplianceResponse:
        return VisionComplianceResponse(
            public_demo=public,
            research_enabled=allow_research,
            real_provider_compliance=check_vision_license_compliance(describe("real")),
            detector_provider_compliance=check_vision_license_compliance(describe("detector")),
            depth_provider_compliance=check_vision_license_compliance(describe("depth")),
            mock_provider_compliance=check_vision_license_compliance(describe("mock")),
            privacy_policy=VisionPrivacyPolicy(
                persists_raw_uploads=False,
                max_upload_bytes=MAX_UPLOAD_BYTES,
                external_cloud_upload=False,
                flagged_cue_classes=sorted(PERSONAL_AND_VEHICLE_CUE_LABELS),
            ),
        )

    @app.post("/v1/vision/audit-privacy", response_model=PrivacyAuditSummary)
    def vision_audit_privacy(result: VisionAnalysisResult) -> PrivacyAuditSummary:
        return audit_vision_privacy(result)

    def read_image(file: UploadFile) -> bytes:
        raw_bytes = file.file.read(MAX_UPLOAD_BYTES + 1)
        if len(raw_bytes) > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=413,
                detail=f"Uploaded image exceeds max allowed size of {MAX_UPLOAD_BYTES} bytes.",
            )

        return raw_bytes

    @app.get("/v1/map/photo-archive")
    def photo_archive(dataset_id: str):
        if dataset_id not in cities:
            raise HTTPException(404, "Unknown city")
        path = atlas.ROOT / (dataset_id + ".photos.json")
        return FileResponse(path) if path.is_file() else []

    @app.post("/v1/map/photo-nearby")
    def photo_nearby(dataset_id: str, file: UploadFile = File(...)):
        if public:
            raise HTTPException(403, "Read-only demo")
        if dataset_id not in cities:
            raise HTTPException(404, "Unknown city")
        raw = read_image(file)
        try:
            position = photo.gps_position(raw)
            if position is None:
                return dict(location_available=False, assigned=False, candidates=[], count=0)
            return dict(location_available=True, **photo.nearby(area_index(dataset_id), *position))
        except (InvalidImageInputError, ValueError, ArithmeticError, TypeError, OSError, SyntaxError, IndexError) as exc:
            raise HTTPException(422, "Fotoğraf veya GPS bilgisi geçersiz ya da kapsam dışında.") from exc

    @app.post("/v1/vision/combined")
    def combined_vision(file: UploadFile = File(...)) -> CombinedAnalysis:
        if public:
            raise HTTPException(403, "Model disabled by server policy")
        try:
            return combine(read_image(file), providers, enabled)
        except InvalidImageInputError as exc:
            msg = str(exc)
            status_code = 415 if "Unsupported image format" in msg else 400
            raise HTTPException(status_code=status_code, detail=msg) from exc
        except VisionProviderUnavailableError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.post("/v1/vision/analyze", response_model=VisionAnalysisResult)
    def analyze_vision(
        file: UploadFile = File(...),
        previous: UploadFile | None = File(default=None),
        mode: Literal["real", "mock", "depth", "detector"] = Query(default="real"),
    ) -> VisionAnalysisResult:
        if not enabled(mode):
            raise HTTPException(403, "Model disabled by server policy")
        raw_bytes = read_image(file)
        provider = providers[mode]
        try:
            if previous is not None:
                if mode != "detector":
                    raise HTTPException(422, "Previous frame only supported in detector mode")
                prior = previous.file.read(MAX_UPLOAD_BYTES + 1)
                if len(prior) > MAX_UPLOAD_BYTES:
                    raise HTTPException(413, "Previous image exceeds limit")
                return provider.analyze_image_bytes(raw_bytes, previous=prior)
            return provider.analyze_image_bytes(
                raw_bytes,
                source_reference="upload://in-memory",
                license_id="user-provided",
            )
        except InvalidImageInputError as exc:
            msg = str(exc)
            status_code = 415 if "Unsupported image format" in msg else 400
            raise HTTPException(status_code=status_code, detail=msg) from exc
        except VisionProviderUnavailableError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    assets_dir = WEB_DIST / "assets"
    assets_mounted = assets_dir.is_dir()
    if assets_mounted:
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="dashboard-assets")

    def dashboard_file(name: str) -> FileResponse:
        required = ("map.html","assets/map.js","assets/atlas/tr.json","index.html", "styles.css", "assets/main.js")
        if not assets_mounted or not all((WEB_DIST / item).is_file() for item in required):
            raise HTTPException(
                503,
                "Panel eksik. web klasöründe npm ci ve npm run build komutlarını "
                "çalıştırıp sunucuyu yeniden başlatın.",
            )
        return FileResponse(WEB_DIST / name)

    @app.get("/", include_in_schema=False)
    def serve_dashboard() -> FileResponse:
        return dashboard_file("map.html")

    @app.get("/studio", include_in_schema=False)
    def serve_lab() -> FileResponse:
        return dashboard_file("index.html")

    @app.get("/styles.css", include_in_schema=False)
    def serve_dashboard_css() -> FileResponse:
        return dashboard_file("styles.css")

    return app


app = create_app()
