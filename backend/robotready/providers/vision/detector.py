"""COCO obstacle candidates and optional fixed-view displacement screening."""
from datetime import datetime, timezone
from math import hypot
from time import perf_counter
from uuid import uuid4

import numpy as np
from PIL import Image, ImageDraw

from robotready.models import Evidence
from .base import (InvalidImageInputError, ObjectBox, VisionAnalysisResult,
                   VisionProviderUnavailableError, png, validate_image_bytes)
from .runtime import ApacheOnnxProvider
from .segformer_onnx import DEFAULT_WEIGHTS_DIR, IMAGENET_MEAN, IMAGENET_STD

LABELS = {1:"person", 2:"bicycle", 3:"car", 4:"motorcycle", 6:"bus", 8:"truck",
          11:"fire hydrant", 13:"stop sign", 14:"parking meter", 15:"bench", 18:"dog",
          28:"umbrella", 33:"suitcase", 62:"chair"}


def overlap(a, b):
    x, y, u, v = a.xyxy
    l, t, r, d = b.xyxy
    intersection = max(0, min(u,r)-max(x,l))*max(0, min(v,d)-max(y,t))
    return intersection / max(1e-10, (u-x)*(v-y)+(r-l)*(d-t)-intersection)


def movement(previous, current):
    """No extrapolation across missing, small or ambiguous matches."""
    def matches(box, candidates):
        return [other for other in candidates if other.label == box.label and overlap(box, other) >= .3]

    for box in current:
        prior = matches(box, previous)
        if len(prior) != 1 or len(matches(prior[0], current)) != 1:
            continue
        x, y, u, v = box.xyxy
        l, t, r, d = prior[0].xyxy
        size = hypot(u-x, v-y)
        if size < .05:
            continue
        shift = hypot(x+u-l-r, y+v-t-d) / (2*size)
        if shift > .12:
            box.motion = "apparent_motion"
        elif shift < .03:
            box.motion = "no_resolved_motion"


class Detector(ApacheOnnxProvider):
    provider_name = "yolos_tiny"
    model_id = "Xenova/yolos-tiny"
    revision = "4c9a10a995f309a4183e74e0f5e9963418e7462d"
    path = DEFAULT_WEIGHTS_DIR / "yolos.onnx"

    def detect(self, img):
        scale = min(512/min(img.size), 1333/max(img.size))
        size = tuple(max(16, int(n*scale)//16*16) for n in img.size)
        arr = np.asarray(img.resize(size, Image.Resampling.BILINEAR), dtype=np.float32)/255
        tensor = ((arr-IMAGENET_MEAN)/IMAGENET_STD).transpose(2,0,1)[None]
        logits, coords = self.session.run(["logits","pred_boxes"], {"pixel_values":tensor})
        probs = np.exp(logits[0]-logits[0].max(axis=-1, keepdims=True))
        probs /= probs.sum(axis=-1, keepdims=True)
        boxes = []
        for row, (cx,cy,w,h) in zip(probs, coords[0]):
            label = int(row.argmax())
            if label not in LABELS or row[label] < .5:
                continue
            xyxy = np.clip([cx-w/2, cy-h/2, cx+w/2, cy+h/2], 0, 1)
            if xyxy[2] > xyxy[0] and xyxy[3] > xyxy[1]:
                boxes.append(ObjectBox(label=LABELS[label], score=float(row[label]), xyxy=tuple(xyxy)))
        return boxes

    def analyze_image_bytes(self, raw_bytes, *, previous=None,
                            source_reference="upload://in-memory", license_id="user-provided"):
        img, w, h, fmt = validate_image_bytes(raw_bytes)
        if reason := self.diagnostic():
            raise VisionProviderUnavailableError(reason)
        start = perf_counter()
        boxes = self.detect(img)
        if previous is not None:
            old, ow, oh, _ = validate_image_bytes(previous)
            if (ow, oh) != (w, h):
                raise InvalidImageInputError("Fixed camera frames must have matching dimensions")
            movement(self.detect(old), boxes)
        duration = (perf_counter()-start)*1000
        img.thumbnail((900,900))
        draw = ImageDraw.Draw(img)
        for index, box in enumerate(boxes, 1):
            rect = tuple(n*img.size[i%2] for i,n in enumerate(box.xyxy))
            draw.rectangle(rect, outline="#ff7524", width=3)
            draw.text(rect[:2], f"#{index} {box.label} {box.score:.2f}", fill="white", stroke_width=2, stroke_fill="black")
        note = ("COCO kutuları olası engellerdir. Puanlar kalibre edilmemiştir. "
                "İki karede görünen hareket kamera, eşleşme ve algılama hatalarından etkilenir. "
                "Hareket gözlenmemesi sabitlik kanıtı sağlamaz. Mesafe ve hız bilinmiyor.")
        ev = Evidence(id=uuid4().hex, source_type="user_image" if source_reference.startswith("upload://") else "licensed_imagery",
                      source_reference=source_reference, license_id=license_id, observed_at=None,
                      ingested_at=datetime.now(timezone.utc), method=f"{self.model_id}@{self.revision}:frames={1+int(previous is not None)}",
                      status="estimated", notes=note)
        return VisionAnalysisResult(provider_name=self.provider_name, is_mock=False, model_id=self.model_id,
            model_revision=self.revision, weight_license="Apache-2.0", image_width=w, image_height=h,
            image_format=fmt, inference_time_ms=duration, boxes=boxes, detected_classes=[],
            pedestrian_surface_cues=[], potential_obstacle_cues=[b.label for b in boxes],
            uncertainty_note=note, derived_evidence=[ev], overlay_png=png(img))
