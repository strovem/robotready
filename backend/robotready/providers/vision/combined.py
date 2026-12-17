"""Group correlated predictions without turning them into physical measurements."""
import logging
from typing import Literal

from pydantic import BaseModel

from .spatial import BoxCoverage, box_coverage
from .base import (InvalidImageInputError, VisionAnalysisResult,
                   VisionProviderUnavailableError, validate_image_bytes)

Mode = Literal["real", "detector", "depth"]


class CombinedAnalysis(BaseModel):
    results: dict[Mode, VisionAnalysisResult]
    skipped: dict[Mode, str]
    box_coverage: list[BoxCoverage] | None
    surface_cues: list[str]
    obstacle_cues: list[str]


def combine(raw, providers, enabled) -> CombinedAnalysis:
    validate_image_bytes(raw)
    results, skipped = {}, {}
    for mode in ("real", "detector", "depth"):
        if not enabled(mode):
            skipped[mode] = "disabled"
            continue
        provider = providers[mode]
        if provider.is_mock:
            skipped[mode] = "simulation_excluded"
            continue
        try:
            prediction = provider.analyze_image_bytes(
                raw, source_reference="upload://in-memory", license_id="user-provided"
            )
            if prediction.is_mock:
                skipped[mode] = "simulation_excluded"
            else:
                results[mode] = prediction
        except InvalidImageInputError:
            raise
        except VisionProviderUnavailableError:
            skipped[mode] = "unavailable"
        except Exception as exc:
            logging.getLogger(__name__).warning("Inference failed %s %s", mode, type(exc).__name__)
            skipped[mode] = "inference_failed"

    if not results:
        raise VisionProviderUnavailableError("No real model produced a result")
    coverage = None
    if "real" in results and "detector" in results:
        grid = results["real"]._surface_grid
        if grid is not None:
            coverage = box_coverage(grid, results["detector"].boxes)
    return CombinedAnalysis(
        box_coverage=coverage,
        results=results, skipped=skipped,
        surface_cues=sorted({c for r in results.values() for c in r.pedestrian_surface_cues}),
        obstacle_cues=sorted({c for r in results.values() for c in r.potential_obstacle_cues}),
    )
