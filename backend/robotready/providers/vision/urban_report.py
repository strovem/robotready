"""Summarize paired TP, FP and FN counts. Bootstrap whole images together."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from .urban_eval import (CITY_ID, CITY_REV, CITY_SHA, DATA_SHA, MODEL_ID,
                         MODEL_REVISION, SHA256, SOURCE, TARGETS)


def ratio(a, b):
    return float(a / b) if b else None


def summarize(counts):
    tp, fp, fn = counts.sum(axis=0).tolist()
    negatives = (counts[:, 0] + counts[:, 2]) == 0
    return dict(tp=tp, fp=fp, fn=fn, precision=ratio(tp, tp+fp), recall=ratio(tp, tp+fn),
                iou=ratio(tp, tp+fp+fn), positive_images=int((~negatives).sum()),
                negative_images=int(negatives.sum()),
                negative_images_with_any_prediction=int((counts[negatives, 1] > 0).sum()))


def compare(rows, target):
    arrays = {}
    for name in ("ade", "city"):
        a = np.asarray([row[name][target] for row in rows])
        if a.shape != (len(rows), 3) or a.dtype.kind not in "iu" or (a < 0).any():
            raise ValueError("Expected nonnegative integer TP, FP and FN")
        arrays[name] = a
    ade, city = arrays.values()
    if not np.array_equal(ade[:, 0]+ade[:, 2], city[:, 0]+city[:, 2]):
        raise ValueError("Mismatched labels")
    result = {name: summarize(a) for name, a in arrays.items()}
    rng = np.random.default_rng(2026)
    indices = rng.integers(len(rows), size=(2000, len(rows)))
    samples = []
    for counts in arrays.values():
        totals = counts[indices].sum(axis=1)
        samples.append(totals[:, 0] / np.maximum(totals.sum(axis=1), 1))
        if not totals.sum(axis=1).all():
            raise ValueError("Bootstrap replicate without any support")
    result["city_minus_ade_iou"] = result["city"]["iou"] - result["ade"]["iou"]
    result["paired_image_percentiles_2_5_97_5"] = np.quantile(
        samples[1]-samples[0], [.025, .975]).tolist()
    return result


def report(path):
    data = path.read_bytes()
    rows = [json.loads(line) for line in data.splitlines()]
    if len(rows) != 470 or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Expected 470 unique labeled road or sidewalk frames")
    if any(not any(r["ade"][key][0]+r["ade"][key][2] for key in TARGETS) for r in rows):
        raise ValueError("Image is outside the targeted subset")
    comparisons = {k: compare(rows, k) for k in TARGETS}
    for k, n in (("sidewalk", 311), ("road", 407)):
        if comparisons[k]["ade"]["positive_images"] != n:
            raise ValueError("Unexpected class support")
    models = {}
    for name, model, revision, sha in (("ade", MODEL_ID, MODEL_REVISION, SHA256["model_quantized.onnx"]),
                                        ("city", CITY_ID, CITY_REV, CITY_SHA)):
        ms = [r[name]["ms"] for r in rows]
        if not np.isfinite(ms).all() or min(ms) < 0:
            raise ValueError("Invalid inference duration")
        models[name] = dict(model_id=model, revision=revision, sha256=sha,
                            median_ms=float(np.median(ms)), p95_ms=float(np.percentile(ms, 95)))
    return dict(images=len(rows), source=SOURCE, dataset_sha256=DATA_SHA,
                paired_counts_sha256=hashlib.sha256(data).hexdigest(), models=models,
                protocol={"input": [512, 512], "grid": [128, 128], "threads": 2,
                          "runtime": "ONNX CPU", "labels": TARGETS, "void": 0,
                          "resamples": 2000, "seed": 2026, "sampling_unit": "image"},
                selection="All ADE20K validation frames with sidewalk or road labels. Void ignored.",
                scope="Noncommercial research. In-domain for ADE. Not field accuracy.",
                comparisons=comparisons)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("counts", type=Path)
    print(json.dumps(report(parser.parse_args().counts), indent=2, allow_nan=False))
