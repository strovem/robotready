"""Offline CPU smoke test. No downloads, uploads, user inputs or accuracy claims."""
import json
import os
from io import BytesIO

from PIL import Image, ImageDraw

from .depth import DepthProvider
from .detector import Detector
from .segformer_onnx import SegFormerONNXProvider


def pattern() -> bytes:
    image = Image.new("RGB", (320, 240), "#699ac4")
    draw = ImageDraw.Draw(image)
    draw.polygon([(130, 90), (190, 90), (310, 240), (10, 240)], fill="#444444")
    draw.rectangle((70, 45, 95, 175), fill="#ffb320")
    buf = BytesIO()
    image.save(buf, "PNG")
    return buf.getvalue()


def probe(provider, raw):
    result = {"provider": provider.provider_name}
    try:
        info = provider.status_info()
        result.update(model=info["model_id"], revision=info["model_revision"])
        if not info["available"]:
            return dict(result, status="unavailable", reason=info["reason"])
        prediction = provider.analyze_image_bytes(raw, source_reference="synthetic://smoke",
                                                  license_id="generated-test")
        if prediction.is_mock or not prediction.overlay_png:
            return dict(result, status="failed", reason="missing real overlay")
        return dict(result, status="ok", inference_ms=round(prediction.inference_time_ms, 1))
    except Exception as exc:
        return dict(result, status="failed", reason=type(exc).__name__)


def check():
    raw = pattern()
    public = os.getenv("ROBOTREADY_PUBLIC_DEMO") == "1"
    research = os.getenv("ROBOTREADY_ALLOW_RESEARCH", "1") == "1"
    for cls in (SegFormerONNXProvider, Detector, DepthProvider):
        if public or (cls is SegFormerONNXProvider and not research):
            yield {"provider": cls.provider_name, "status": "disabled"}
        else:
            yield probe(cls(), raw)


if __name__ == "__main__":
    results = list(check())
    print(json.dumps({"input": "synthetic PNG, runtime only", "models": results}, indent=2))
    raise SystemExit(int(any(r["status"] in ("failed", "unavailable") for r in results)))
