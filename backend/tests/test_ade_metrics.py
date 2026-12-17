import numpy as np
import pytest
from robotready.providers.vision.benchmark import confusion
from robotready.providers.vision.evaluate_ade import class_metrics, evaluate


def test_support_void_and_false_positives():
    m = confusion(np.array([0, 1, 1, 2]), np.array([2, 0, 2, 0]))
    a, b, c, d = class_metrics([m, m], dict(enumerate("abcd")))
    assert a["labeled_images"] == 2 and a["true_pixels"] == 4
    assert a["iou"] == pytest.approx(1/3)
    assert a["recall"] == a["precision"] == .5
    assert b["precision"] is None and b["recall"] == 0
    assert c["recall"] is None and c["precision"] == 0 and c["predicted_pixels"] == 2
    assert d["iou"] is None


@pytest.mark.parametrize("bad", [-1, 150, 0.5])
def test_invalid_predictions(bad):
    with pytest.raises(ValueError):
        confusion(np.array([1]), np.array([bad]))


def test_reject_unpinned_data(tmp_path):
    path = tmp_path / "sample.parquet"
    path.write_bytes(b"not the expected dataset")
    with pytest.raises(ValueError, match="pinned"):
        evaluate(path)
