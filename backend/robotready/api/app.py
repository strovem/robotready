"""FastAPI HTTP transport layer for RobotReady (Milestones M2–M8).

All assessment and routing decisions delegate directly to the deterministic
core (`profiles`, `score`, `route`) without duplicating decision logic.
Vision inference separates real model execution (`SegFormerONNXProvider`) from
explicitly labeled simulated test stubs (`MockVisionProvider`).
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from robotready.core.custom_profiles import (
    CustomProfileCreateRequest,
    OSMBboxImportRequest,
    import_osm_bbox_to_dataset,
)
from robotready.core.pareto import (
    AlternativeRoutesReport,
    ProfileReadinessMatrix,
    compute_profile_readiness_matrix,
    find_alternative_routes,
)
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
    DatasetMode,
    Evidence,
    PedestrianNetworkDataset,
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
from robotready.providers.vision.mock_provider import MockVisionProvider
from robotready.providers.vision.privacy import (
    PERSONAL_AND_VEHICLE_CUE_LABELS,
    LicenseComplianceReport,
    PrivacyAuditSummary,
    audit_vision_privacy,
    check_vision_license_compliance,
)
from robotready.providers.vision.segformer_onnx import SegFormerONNXProvider


class DatasetSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_id: str
    name: str
    description: str
    dataset_mode: DatasetMode
    is_synthetic: bool
    attribution: str
    license_id: str
    node_count: int
    segment_count: int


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
    max_candidates: int = Field(default=5, ge=1, le=50)
    mode: RouteMode = RouteMode.STRICT


class GeoJSONImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    description: str = Field(default="User-imported permitted GeoJSON pedestrian network")
    license_id: str = Field(min_length=1)
    attribution: str = Field(min_length=1)
    geojson: dict[str, Any]


class VisionPrivacyPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")

    persists_raw_uploads: bool
    max_upload_bytes: int
    external_cloud_upload: bool
    flagged_cue_classes: list[str]


class VisionComplianceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    real_provider_compliance: LicenseComplianceReport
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


def create_app(
    vision_provider: VisionProvider | None = None,
    store: RobotReadySQLiteStore | None = None,
) -> FastAPI:
    """Construct the RobotReady FastAPI application."""
    real_vision: VisionProvider = (
        vision_provider if vision_provider is not None else SegFormerONNXProvider()
    )
    mock_vision = MockVisionProvider()
    sqlite_store = (
        store
        if store is not None
        else RobotReadySQLiteStore(os.environ.get("ROBOTREADY_DB_PATH", ":memory:"))
    )

    app = FastAPI(
        title="RobotReady Decision-Support API",
        version="0.1.0",
        description=(
            "Manufacturer-independent urban pedestrian readiness decision-support API. "
            "Modelled outputs only; not deployment-ready or a safety guarantee."
        ),
    )

    def _all_datasets() -> dict[str, PedestrianNetworkDataset]:
        datasets = load_available_datasets()
        for persisted in sqlite_store.list_datasets():
            datasets[persisted.dataset_id] = persisted
        return datasets

    def _all_profiles() -> list[RobotProfile]:
        profiles_by_id: dict[str, RobotProfile] = {
            profile.id: profile for profile in get_default_profiles()
        }
        for persisted in sqlite_store.list_profiles():
            profiles_by_id[persisted.id] = persisted
        return list(profiles_by_id.values())

    def _get_dataset_or_404(dataset_id: str) -> PedestrianNetworkDataset:
        datasets = _all_datasets()
        if dataset_id not in datasets:
            raise HTTPException(
                status_code=404,
                detail=f"Dataset '{dataset_id}' not found. Available: {sorted(datasets)}",
            )
        return datasets[dataset_id]

    def _get_profile_or_404(profile_id: str) -> RobotProfile:
        profiles_by_id = {profile.id: profile for profile in _all_profiles()}
        if profile_id not in profiles_by_id:
            available = ", ".join(sorted(profiles_by_id))
            raise HTTPException(
                status_code=404,
                detail=f"Unknown robot profile '{profile_id}'. Available profiles: {available}",
            )
        return profiles_by_id[profile_id]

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
        datasets = _all_datasets()
        profiles = _all_profiles()
        return {
            "status": "ok",
            "rule_version": RULE_VERSION,
            "datasets_available": list(datasets.keys()),
            "profiles_available": [p.id for p in profiles],
            "vision_provider": (
                real_vision.provider_name if real_vision.is_available() else "unavailable"
            ),
            "vision_real_available": real_vision.is_available(),
        }

    @app.get("/v1/profiles")
    def list_profiles() -> dict[str, list[RobotProfile]]:
        return {"profiles": _all_profiles()}

    @app.post("/v1/profiles", response_model=RobotProfile)
    def create_profile(request: CustomProfileCreateRequest) -> RobotProfile:
        existing_ids = {profile.id for profile in _all_profiles()}
        if request.id in existing_ids:
            raise HTTPException(
                status_code=409,
                detail=f"Robot profile '{request.id}' already exists.",
            )
        profile = request.to_robot_profile()
        sqlite_store.save_profile(profile)
        return profile

    @app.get("/v1/datasets")
    def list_datasets() -> dict[str, list[DatasetSummary]]:
        datasets = _all_datasets()
        summaries = [
            DatasetSummary(
                dataset_id=ds.dataset_id,
                name=ds.name,
                description=ds.description,
                dataset_mode=ds.dataset_mode,
                is_synthetic=ds.is_synthetic,
                attribution=ds.attribution,
                license_id=ds.license_id,
                node_count=len(ds.nodes),
                segment_count=len(ds.segments),
            )
            for ds in datasets.values()
        ]
        return {"datasets": summaries}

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

        sqlite_store.save_dataset(dataset)
        return DatasetSummary(
            dataset_id=dataset.dataset_id,
            name=dataset.name,
            description=dataset.description,
            dataset_mode=dataset.dataset_mode,
            is_synthetic=dataset.is_synthetic,
            attribution=dataset.attribution,
            license_id=dataset.license_id,
            node_count=len(dataset.nodes),
            segment_count=len(dataset.segments),
        )

    @app.post("/v1/datasets/import-osm-bbox", response_model=DatasetSummary)
    def import_osm_bbox_dataset(request: OSMBboxImportRequest) -> DatasetSummary:
        try:
            dataset = import_osm_bbox_to_dataset(request)
        except OSMProviderUnavailableError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        sqlite_store.save_dataset(dataset)
        return DatasetSummary(
            dataset_id=dataset.dataset_id,
            name=dataset.name,
            description=dataset.description,
            dataset_mode=dataset.dataset_mode,
            is_synthetic=dataset.is_synthetic,
            attribution=dataset.attribution,
            license_id=dataset.license_id,
            node_count=len(dataset.nodes),
            segment_count=len(dataset.segments),
        )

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
        sqlite_store.record_route_audit(dataset, result)
        return result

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
        return find_alternative_routes(
            dataset,
            start_node=request.start_node,
            end_node=request.end_node,
            profile=profile,
            max_candidates=request.max_candidates,
            mode=request.mode,
        )

    @app.get("/v1/matrix", response_model=ProfileReadinessMatrix)
    def profile_readiness_matrix(
        dataset_id: str = Query(default="synthetic_urban_grid_v0_1"),
        profile_ids: list[str] | None = Query(default=None),
    ) -> ProfileReadinessMatrix:
        dataset = _get_dataset_or_404(dataset_id)
        profiles = (
            [_get_profile_or_404(pid) for pid in profile_ids]
            if profile_ids is not None
            else _all_profiles()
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
            [selected_profile] if selected_profile is not None else _all_profiles()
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

    @app.get("/v1/vision/status")
    def vision_status() -> dict[str, object]:
        return {
            "real_provider": real_vision.status_info(),
            "mock_provider": mock_vision.status_info(),
            "max_upload_bytes": MAX_UPLOAD_BYTES,
            "persists_raw_uploads": False,
        }

    @app.get("/v1/vision/compliance", response_model=VisionComplianceResponse)
    def vision_compliance() -> VisionComplianceResponse:
        return VisionComplianceResponse(
            real_provider_compliance=check_vision_license_compliance(
                real_vision.status_info()
            ),
            mock_provider_compliance=check_vision_license_compliance(
                mock_vision.status_info()
            ),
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

    @app.post("/v1/vision/analyze", response_model=VisionAnalysisResult)
    async def analyze_vision(
        file: UploadFile = File(...),
        mode: Literal["real", "mock"] = Query(default="real"),
    ) -> VisionAnalysisResult:
        raw_bytes = await file.read(MAX_UPLOAD_BYTES + 1)
        if len(raw_bytes) > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=413,
                detail=f"Uploaded image exceeds max allowed size of {MAX_UPLOAD_BYTES} bytes.",
            )

        provider = mock_vision if mode == "mock" else real_vision
        try:
            return provider.analyze_image_bytes(
                raw_bytes,
                source_reference=f"upload://{file.filename or 'in-memory'}",
                license_id="user-provided",
            )
        except InvalidImageInputError as exc:
            msg = str(exc)
            status_code = 415 if "Unsupported image format" in msg else 400
            raise HTTPException(status_code=status_code, detail=msg) from exc
        except VisionProviderUnavailableError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    web_dist = Path(__file__).resolve().parents[3] / "web" / "dist"
    assets_dir = web_dist / "assets"
    if web_dist.exists() and assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="dashboard-assets")

        @app.get("/", include_in_schema=False)
        def serve_dashboard() -> FileResponse:
            return FileResponse(web_dist / "index.html")

        @app.get("/styles.css", include_in_schema=False)
        def serve_dashboard_css() -> FileResponse:
            return FileResponse(web_dist / "styles.css")

    return app


app = create_app()
