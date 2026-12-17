"""Optional relative depth. The visualization has no metric scale."""
import hashlib
import time
from datetime import datetime, timezone
from threading import Lock
from uuid import uuid4

import numpy as np
from PIL import Image
from robotready.models import Evidence
from .assets import SHA256
from .base import VisionAnalysisResult, VisionProviderUnavailableError, validate_image_bytes, png
from .segformer_onnx import DEFAULT_WEIGHTS_DIR, IMAGENET_MEAN, IMAGENET_STD

MODEL = "onnx-community/depth-anything-v2-small"
REV = "4472b7362082ad9968fee890ca0f1e5aca36b93d"
PATH = DEFAULT_WEIGHTS_DIR / "depth.onnx"


class DepthProvider:
    provider_name = "relative_depth"
    is_mock = False

    def __init__(self):
        self.lock = Lock()
        self.session = None

    def diagnostic(self):
        with self.lock:
            if self.session is not None:
                return None
            if not PATH.is_file():
                return "missing depth.onnx"
            try:
                import onnxruntime as ort
                with PATH.open("rb") as stream:
                    if hashlib.file_digest(stream, "sha256").hexdigest() != SHA256[PATH.name]:
                        return "invalid depth checkpoint"
                opts = ort.SessionOptions()
                opts.intra_op_num_threads = 2
                self.session = ort.InferenceSession(str(PATH), opts, providers=["CPUExecutionProvider"])
            except Exception:
                return "Depth CPU initialization failed"
            return None

    def is_available(self):
        return self.diagnostic() is None

    def status_info(self):
        return dict(provider_name=self.provider_name, available=self.is_available(), reason=self.diagnostic(),
                    is_mock=False, model_id=MODEL, model_revision=REV, weight_license="Apache-2.0")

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
