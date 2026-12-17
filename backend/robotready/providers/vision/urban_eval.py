"""Paired non-commercial sidewalk/road evaluation, no image output."""
import argparse
import hashlib
import json
import os
from io import BytesIO
from pathlib import Path
from time import perf_counter

import numpy as np
from PIL import Image

from .segformer_onnx import (DEFAULT_ONNX_PATH, MODEL_ID, MODEL_REVISION,
                             SegFormerONNXProvider)
from .assets import SHA256

SOURCE = ("https://huggingface.co/datasets/zhoubolei/scene_parse_150/resolve/"
          "e660d866a1351c70bcf07925d2600b60bd6e3bc3/scene_parsing/validation/0000.parquet")
DATA_SHA = "79742deaf2661c4740a75d7c26dd361b50209240f6f25aecd29883b96099f879"
CITY_ID = "Xenova/segformer-b0-finetuned-cityscapes-512-1024"
CITY_REV = "18b12204d4c787afb8df24e49efc36a20d9f16d0"
CITY_SHA = "68a8a153251d347c0a29f44c64ddb5814fcd524fa5ab98b543ab88afea1de37e"
TARGETS = {"sidewalk": 12, "road": 7}


def verify(path, digest):
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
            raise ValueError(f"Unexpected digest for {path.name}")


def counts(truth, prediction, actual_id, pred_id):
    if prediction.shape != truth.shape:
        raise ValueError("Shape mismatch")
    actual = truth == actual_id
    predicted = (prediction == pred_id) & (truth != 0)
    return [int((actual & predicted).sum()), int((~actual & predicted).sum()),
            int((actual & ~predicted).sum())]


def run(root, output):
    import onnxruntime as ort
    import pyarrow.parquet as pq

    if os.getenv("ROBOTREADY_ALLOW_RESEARCH", "1") != "1" or os.getenv("ROBOTREADY_PUBLIC_DEMO") == "1":
        raise ValueError("Research disabled")
    data = root / "val.parquet"
    verify(data, DATA_SHA)
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    sessions = {}
    for name, path, digest, classes, ids in (
        ("ade", DEFAULT_ONNX_PATH, SHA256["model_quantized.onnx"], 150, (11, 6)),
        ("city", root/"city.onnx", CITY_SHA, 19, (1, 0)),
    ):
        verify(path, digest)
        session = ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])
        sessions[name] = (session, classes, dict(zip(TARGETS, ids, strict=True)))
    rows = pq.read_table(data).to_pylist()
    seen = set()
    with output.open("x", encoding="utf-8") as out:
        for row in rows:
            key = Path(row["image"]["path"]).stem
            if key != Path(row["annotation"]["path"]).stem or key in seen:
                raise ValueError("Invalid image pair")
            seen.add(key)
            with Image.open(BytesIO(row["annotation"]["bytes"])) as mask:
                if mask.mode != "L":
                    raise ValueError("Expected class IDs")
                truth = np.array(mask)
            if not ((truth == 12) | (truth == 7)).any():
                continue
            image = Image.open(BytesIO(row["image"]["bytes"])).convert("RGB")
            if image.size != truth.shape[::-1] or truth.max() > 150:
                raise ValueError("Invalid mask")
            sample = {"id": key}
            for name, (session, classes, ids) in sessions.items():
                start = perf_counter()
                tensor = SegFormerONNXProvider._preprocess(image)
                logits = session.run(None, {session.get_inputs()[0].name: tensor})[0]
                if logits.shape != (1, classes, 128, 128) or not np.isfinite(logits).all():
                    raise ValueError("Invalid model output")
                pred = logits[0].argmax(0).astype("uint8")
                resized = Image.fromarray(pred).resize(image.size, Image.Resampling.NEAREST)
                elapsed = round((perf_counter()-start)*1000, 2)
                sample[name] = {k: counts(truth, np.asarray(resized), v, ids[k])
                                for k, v in TARGETS.items()}
                sample[name]["ms"] = elapsed
            print(json.dumps(sample), file=out, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("assets", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.assets, args.output)
