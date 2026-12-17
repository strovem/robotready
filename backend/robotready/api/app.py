"""FastAPI HTTP transport layer for RobotReady (Milestones M2–M3+).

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
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from robotready.core.profiles import get_default_profiles, get_profile_by_id
from robotready.core.route import evaluate_dataset_segments, plan_route
from robotready.core.score import RULE_VERSION, evaluate_segment
from robotready.models import (
    DatasetMode,
    Evidence,
    PedestrianNetworkDataset,
    RobotProfile,
    RouteMode,
    RouteResult,
    ScoreResult,
    Segment,
    SourceType,
)
from robotready.providers.geo.geojson_importer import (
    import_geojson_pedestrian_network,
    load_sample_geojson_dataset,
)
from robotready.providers.geo.osm_importer import load_imported_osm_dataset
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


class GeoJSONImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    description: str = Field(default="User-imported permitted GeoJSON pedestrian network")
    license_id: str = Field(min_length=1)
    attribution: str = Field(min_length=1)
    geojson: dict[str, Any]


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

    def _get_dataset_or_404(dataset_id: str) -> PedestrianNetworkDataset:
        datasets = _all_datasets()
        if dataset_id not in datasets:
            raise HTTPException(
                status_code=404,
                detail=f"Dataset '{dataset_id}' not found. Available: {sorted(datasets)}",
            )
        return datasets[dataset_id]

    def _get_profile_or_404(profile_id: str) -> RobotProfile:
        try:
            return get_profile_by_id(profile_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/health")
    def health() -> dict[str, object]:
        datasets = _all_datasets()
        profiles = get_default_profiles()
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
        return {"profiles": get_default_profiles()}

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

        seg = next((s for s in dataset.segments if s.id == segment_id), None)
        if seg is None:
            raise HTTPException(
                status_code=404,
                detail=f"Segment '{segment_id}' not found in dataset '{dataset_id}'",
            )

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
