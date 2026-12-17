"""Linux CPU smoke benchmark. ADE raw labels 1..150, void 0."""
import json
import sys
from time import perf_counter
import numpy as np
from PIL import Image
from .setup_model import SAMPLES_DIR, _download_file
from .segformer_onnx import MODEL_REVISION, SegFormerONNXProvider

SOURCE = "https://huggingface.co/datasets/hf-internal-testing/fixtures_ade20k/resolve/850d349e5038f291284e7999fcacbedc0922534b"


def confusion(target, prediction):
    if (target.shape != prediction.shape or not target.size
            or target.dtype.kind not in "iu" or prediction.dtype.kind not in "iu"
            or target.min() < 0 or prediction.min() < 0
            or target.max() > 150 or prediction.max() >= 150):
        raise ValueError("Expected aligned ADE masks")
    valid = target != 0
    idx = (target[valid].astype(int)-1)*150 + prediction[valid].astype(int)
    return np.bincount(idx, minlength=22500).reshape(150, 150)


def metrics(matrix):
    tp = matrix.diagonal()
    actual, predicted = matrix.sum(1), matrix.sum(0)
    union = actual + predicted - tp
    if not union.any():
        raise ValueError("No labeled pixels")

    def macro(d):
        return float(np.mean(tp[d > 0]/d[d > 0]))

    return dict(pixels=int(actual.sum()), accuracy=float(tp.sum()/actual.sum()),
                mean_iou=macro(union), macro_precision=macro(predicted), macro_recall=macro(actual))


def peak_kib():
    if not sys.platform.startswith("linux"):
        return None
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss


if __name__ == "__main__":
    provider = SegFormerONNXProvider()
    if reason := provider.diagnostic():
        raise SystemExit(reason)
    matrix = np.zeros((150, 150), dtype=int)
    times = []
    for n in (1, 2):
        path = SAMPLES_DIR / f"ADE_val_{n:08}.png"
        _download_file(f"{SOURCE}/{path.name}", path)
        img = Image.open(SAMPLES_DIR / f"ade_val_{n:08}.jpg").convert("RGB")
        truth = Image.open(path)
        if truth.size != img.size or truth.mode != "L":
            raise ValueError("Unexpected reference mask")
        start = perf_counter()
        pred = provider.predict(img)[0].astype("uint8")
        times.append(round(1000*(perf_counter()-start), 2))
        mask = Image.fromarray(pred).resize(truth.size, Image.Resampling.NEAREST)
        matrix += confusion(np.asarray(truth), np.asarray(mask))
    print(json.dumps(dict(revision=MODEL_REVISION, images=2, source=SOURCE, predict_ms=times,
                          peak_process_kib=peak_kib(),
                          **metrics(matrix)), indent=2))
