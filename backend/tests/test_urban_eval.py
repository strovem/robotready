import numpy as np
import pytest
from robotready.providers.vision.urban_eval import counts, verify
from robotready.providers.vision.urban_report import compare, report, summarize


def test_void_and_label_space():
    truth = np.array([0, 7, 12, 12, 13])
    assert counts(truth, np.array([1, 1, 0, 1, 2]), 12, 1) == [1, 1, 1]
    assert counts(truth, np.array([11, 6, 11, 6, 12]), 12, 11) == [1, 0, 1]
    with pytest.raises(ValueError):
        counts(truth, np.array([1]), 12, 1)


def test_negatives_and_missing_support():
    m = summarize(np.array([[0, 0, 0], [0, 2, 0]]))
    assert m["negative_images_with_any_prediction"] == 1
    assert m["recall"] is None and m["iou"] == 0


def test_paired_bootstrap_and_label_check():
    row = {"ade": {"road": [1, 0, 1]}, "city": {"road": [2, 0, 0]}}
    result = compare([row] * 4, "road")
    assert result["paired_image_percentiles_2_5_97_5"] == [.5, .5]
    row["city"]["road"] = [3, 0, 0]
    with pytest.raises(ValueError, match="Mismatched"):
        compare([row], "road")


def test_incomplete_output_and_hash_fail_closed(tmp_path):
    path = tmp_path / "incomplete"
    path.write_bytes(b'{"id":"1"}\n')
    with pytest.raises(ValueError, match="470"):
        report(path)
    with pytest.raises(ValueError, match="digest"):
        verify(path, "0"*64)


def test_published_report_matches_counts_and_api(monkeypatch):
    from pathlib import Path
    import json
    from fastapi.testclient import TestClient
    from robotready.api.app import create_app

    root = Path(__file__).resolve().parents[2]
    expected = report(root / "docs/evaluation/urban_counts.jsonl")
    actual = json.loads((root / "data/manifests/urban_eval.json").read_text())
    assert actual == expected
    monkeypatch.setenv("ROBOTREADY_PUBLIC_DEMO", "1")
    with TestClient(create_app()) as client:
        response = client.get("/v1/vision/evaluation")
        assert response.status_code == 200
        assert response.json() == actual
