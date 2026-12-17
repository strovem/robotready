"""Vision provider interfaces, upload validation, and evidence contracts (M3).

Rules enforced here:
- Restrict uploaded images by byte size (<= 5 MB), format (JPEG/PNG/WEBP), and
  pixel dimensions (32..4096).
- Do not persist raw uploaded images to disk by default (`raw_persisted=False`).
- Never extrapolate exact metric dimensions (width_m, slope_pct, step_m) from
  a single monocular image; those always remain None (null).
- Keep simulated test mocks strictly separated from actual model inference.
"""

from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
from typing import Any, Protocol, Literal

from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, ConfigDict, Field, PrivateAttr

from robotready.models import Evidence

MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
MIN_IMAGE_DIM = 32
MAX_IMAGE_DIM = 4096


class VisionProviderUnavailableError(RuntimeError):
    """Raised when the configured real vision model or weights are unavailable."""


class InvalidImageInputError(ValueError):
    """Raised when uploaded image bytes fail size, format, or integrity checks."""


class DetectedClassSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str
    pixel_fraction: float = Field(ge=0.0, le=1.0)
    mean_confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class ObjectBox(BaseModel):
    label: str
    score: float = Field(ge=0, le=1)
    xyxy: tuple[float, float, float, float]
    motion: Literal["unknown", "apparent_motion", "no_resolved_motion"] = "unknown"


class VisionAnalysisResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider_name: str
    is_mock: bool
    model_id: str
    model_revision: str | None = None
    weight_license: str
    image_width: int
    image_height: int
    image_format: str
    inferred_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    overlay_png: str | None = None
    # Per-result semantic grid, never serialized or shared across requests.
    _surface_grid: Any = PrivateAttr(default=None)
    inference_time_ms: float = Field(ge=0.0)
    boxes: list[ObjectBox] = Field(default_factory=list)
    detected_classes: list[DetectedClassSummary]
    pedestrian_surface_cues: list[str]
    potential_obstacle_cues: list[str]
    uncertainty_note: str
    derived_evidence: list[Evidence]
    metric_dimensions_extracted: dict[str, None] = Field(
        default_factory=lambda: {"width_m": None, "slope_pct": None, "step_m": None}
    )
    raw_persisted: bool = False


class VisionProvider(Protocol):
    """Interchangeable image inference provider protocol."""

    provider_name: str
    is_mock: bool

    def is_available(self) -> bool: ...

    def status_info(self) -> dict[str, Any]: ...

    def analyze_image_bytes(
        self,
        raw_bytes: bytes,
        *,
        source_reference: str = "upload://in-memory",
        license_id: str = "user-provided",
    ) -> VisionAnalysisResult: ...


def validate_image_bytes(raw_bytes: bytes) -> tuple[Image.Image, int, int, str]:
    """Validate uploaded image size, format, and dimensions in memory."""
    if not raw_bytes:
        raise InvalidImageInputError("Empty image payload.")
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise InvalidImageInputError(
            f"Image size {len(raw_bytes)} bytes exceeds limit of {MAX_UPLOAD_BYTES} bytes."
        )

    try:
        with Image.open(BytesIO(raw_bytes)) as probe:
            img_format = (probe.format or "").upper()
            probe.verify()
    except (Image.DecompressionBombError, UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        raise InvalidImageInputError(f"Invalid or corrupted image file: {exc}") from exc

    if img_format not in ALLOWED_IMAGE_FORMATS:
        raise InvalidImageInputError(
            f"Unsupported image format '{img_format}'. Allowed: {sorted(ALLOWED_IMAGE_FORMATS)}"
        )

    with Image.open(BytesIO(raw_bytes)) as img:
        width, height = img.size
        if not (MIN_IMAGE_DIM <= width <= MAX_IMAGE_DIM) or not (
            MIN_IMAGE_DIM <= height <= MAX_IMAGE_DIM
        ):
            raise InvalidImageInputError(
                f"Image dimensions {width}x{height} outside allowed range [{MIN_IMAGE_DIM}, {MAX_IMAGE_DIM}]."
            )
        try:
            rgb_image = img.convert("RGB")
        except (OSError, ValueError) as exc:
            raise InvalidImageInputError("Corrupt image data") from exc
        return rgb_image, width, height, img_format


def png(image: Image.Image) -> str:
    import base64
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode("ascii")
