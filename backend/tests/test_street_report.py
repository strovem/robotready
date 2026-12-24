import json

from robotready.lake.street_report import summarize
from robotready.providers.vision.segformer_onnx import MODEL_ID, MODEL_REVISION


def record(i, gap=1, way=None, decision=None, label="road", mock=False):
    candidates = [dict(way="21", distance_m=1)]
    if gap is not None:
        candidates.append(dict(way="22", distance_m=1+gap))
    ctx = dict(incomplete=False, candidates=candidates, count=len(candidates))
    view = dict(yaw=60, models=[dict(is_mock=mock, model_id=MODEL_ID, model_revision=MODEL_REVISION,
                inferred_at=None, detected_classes=[dict(label=label, pixel_fraction=.4, mean_confidence=None)])])
    notes = {60: dict(decision=decision, way=way, side=None)} if decision else {}
    return i, ctx, {60: view}, notes, [60]


def test_comparison_denominators_and_model_cues():
    report = summarize([
        record(1, 0.3, "21", "visible", "sidewalk"),
        record(2, 2, "22", "not_visible"),
        record(3, 0, "21", "not_visible", "sidewalk"),
        record(4, None, "21", "visible"),
        record(5, 1, None, "visible", mock=True),
        record(6, 1, "21", "uncertain"),
        record(7, 1, None, "reset"),
    ])
    summary = report["summary"]
    assert summary["nearest"] == dict(same=1, different=1, tied=1, single=1, unspecified=1,
                                     uncertain=1, unavailable=0, agreement=0.5)
    assert summary["sidewalk_cue"] == dict(both=1, neither=1, human_only=1, model_only=1,
                                           missing=1, uncertain=1)
    assert summary["annotated"] == 6 and not summary["routing_evidence"]
    assert summary["groups"]["multiple"] == dict(cameras=6, reviewed=5)
    assert not report["queue"]
    for key in ('"way"', '"image"', '"yaw"', '"lat"', '"lon"', '"version"', '"path"'):
        assert key not in json.dumps(summary)


def test_balanced_queue_uses_previewed_unreviewed_cameras_and_stops():
    rows = [record(i, gap=None) for i in range(1, 9)] + [record(i, gap=i-10) for i in range(10, 19)]
    rows.append(record(22, gap=0.1)[:-1] + ([],))
    rows.append(record(23, gap=0.2))
    rows[-1][1]["incomplete"] = True
    report = summarize(rows)
    assert report["summary"]["nearest"]["agreement"] is None
    assert [p["image"] for p in report["queue"]] == [1,11,2,18,3,12,4,17,5,13]
    assert report["summary"]["groups"]["other"]["cameras"] == 1
    rows[0] = record(1, gap=None, decision="uncertain")
    queue = summarize(rows)["queue"]
    assert len(queue) == 9 and queue[0]["image"] == 11
    assert all(q["image"] != 1 for q in queue)
