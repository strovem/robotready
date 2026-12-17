"""Noncommercial ADE validation subset. Use only with authorized local data."""
import argparse
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
from time import perf_counter

import numpy as np
from PIL import Image

from .benchmark import confusion, metrics, peak_kib
from .segformer_onnx import MODEL_ID, MODEL_REVISION, SegFormerONNXProvider

SOURCE = ("https://huggingface.co/datasets/nielsr/ade20k-demo/resolve/"
          "3db6eb804cda8476ff3f419abdd5357e94b55e4c/data/validation-00000-of-00001.parquet")
DIGEST = "e4bbd567ac1e5da73c55ce4efa8f32e6dcdde3b94084a34bb53eba524429159c"


def class_metrics(matrices, labels):
    matrix = np.sum(matrices, axis=0)
    rows = []
    for i, label in sorted(labels.items()):
        tp = int(matrix[i, i])
        truth = int(matrix[i].sum())
        predicted = int(matrix[:, i].sum())
        union = truth + predicted - tp
        rows.append(dict(label=label, ade_id=i+1, true_pixels=truth,
                         labeled_images=sum(bool(m[i].any()) for m in matrices),
                         predicted_pixels=predicted, true_positive_pixels=tp,
                         iou=tp/union if union else None,
                         precision=tp/predicted if predicted else None,
                         recall=tp/truth if truth else None))
    return rows


def evaluate(path):
    if os.getenv("ROBOTREADY_PUBLIC_DEMO") == "1" or os.getenv("ROBOTREADY_ALLOW_RESEARCH", "1") != "1":
        raise ValueError("Research disabled")
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != DIGEST:
            raise ValueError("Expected pinned ADE validation subset")
        import pyarrow.parquet as pq
        stream.seek(0)
        rows = pq.read_table(stream).to_pylist()
    provider = SegFormerONNXProvider()
    if reason := provider.diagnostic():
        raise ValueError(reason)
    matrices, samples = [], []
    for index, row in enumerate(rows):
        with Image.open(BytesIO(row["image"]["bytes"])) as source:
            image = source.convert("RGB")
        with Image.open(BytesIO(row["label"]["bytes"])) as mask:
            if mask.mode != "L" or mask.size != image.size:
                raise ValueError("Expected aligned grayscale reference")
            truth = np.array(mask)
        start = perf_counter()
        ids, _, labels, _ = provider.predict(image)
        elapsed = (perf_counter()-start)*1000
        pred = Image.fromarray(ids.astype("uint8")).resize(image.size, Image.Resampling.NEAREST)
        matrix = confusion(truth, np.asarray(pred))
        matrices.append(matrix)
        samples.append(dict(row=index, predict_ms=round(elapsed, 2), **metrics(matrix)))
    return dict(model=MODEL_ID, revision=MODEL_REVISION, source=SOURCE, sha256=DIGEST,
                limitations="Noncommercial convenience sample. Includes both original fixtures. No field validation.",
                images=len(rows), samples=samples, peak_process_kib=peak_kib(),
                **metrics(np.sum(matrices, axis=0)), classes=class_metrics(matrices, labels))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("parquet", type=Path)
    args = parser.parse_args()
    print(json.dumps(evaluate(args.parquet), indent=2, allow_nan=False))
