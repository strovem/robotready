"""Optional relative depth. The visualization has no metric scale."""
import time
from datetime import datetime, timezone
from uuid import uuid4

import numpy as np
from PIL import Image
from robotready.models import Evidence
from .runtime import ApacheOnnxProvider
from .base import VisionAnalysisResult, VisionProviderUnavailableError, validate_image_bytes, png
from .segformer_onnx import DEFAULT_WEIGHTS_DIR, IMAGENET_MEAN, IMAGENET_STD

MODEL = "onnx-community/depth-anything-v2-small"
REV = "4472b7362082ad9968fee890ca0f1e5aca36b93d"
PATH = DEFAULT_WEIGHTS_DIR / "depth.onnx"


class DepthProvider(ApacheOnnxProvider):
    provider_name = "relative_depth"
    is_mock = False

    path, model_id, revision = PATH, MODEL, REV

    def analyze_image_bytes(self, raw_bytes, *, source_reference="upload://in-memory", license_id="user-provided"):
        img, w, h, fmt = validate_image_bytes(raw_bytes)
        if reason := self.diagnostic():
            raise VisionProviderUnavailableError(reason)
        start = time.perf_counter()
        # Bound attention memory even on extreme aspect ratios.
        size = tuple(max(14, round(37 * n / max(w, h)) * 14) for n in (w, h))
        arr = np.asarray(img.resize(size, Image.Resampling.BICUBIC), dtype=np.float32) / 255
        tensor = ((arr - IMAGENET_MEAN) / IMAGENET_STD).transpose(2, 0, 1)[None]
        depth = self.session.run(None, {self.session.get_inputs()[0].name: tensor})[0].squeeze()
        if not np.isfinite(depth).all() or np.ptp(depth) == 0:
            raise VisionProviderUnavailableError("No relative depth contrast")
        gray = Image.fromarray(((depth-depth.min()) * (255 / np.ptp(depth))).astype("uint8"))
        note = "Göreli derinlik • görüntü içinde normalize edilir. Metrik ölçek ve güven değeri yok."
        ev = Evidence(id=uuid4().hex, source_type="user_image" if source_reference.startswith("upload://") else "licensed_imagery",
                      source_reference=source_reference, license_id=license_id, observed_at=None,
                      ingested_at=datetime.now(timezone.utc), method=f"relative_depth:{MODEL}@{REV}",
                      status="estimated", notes=note)
        return VisionAnalysisResult(provider_name=self.provider_name, is_mock=False, model_id=MODEL,
            model_revision=REV, weight_license="Apache-2.0", image_width=w, image_height=h,
            image_format=fmt, inference_time_ms=1000*(time.perf_counter()-start),
            detected_classes=[], pedestrian_surface_cues=[], potential_obstacle_cues=[],
            uncertainty_note=note, derived_evidence=[ev], overlay_png=png(gray))
