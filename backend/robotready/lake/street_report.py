"""Descriptive review of a saved trial. No model runs, assignments or routing changes."""
from itertools import zip_longest
import json
import re

from . import sidewalks, street_notes

TARGET = 5


def _comparison(context, note):
    if context["incomplete"] or not context["count"]:
        return "unavailable"
    if context["count"] == 1:
        return "single"
    if note["decision"] == "uncertain":
        return "uncertain"
    ways = context["candidates"]
    if not note["way"] or not any(c["way"] == note["way"] for c in ways):
        return "unspecified"
    # The UI exposes distances to 0.1 m. Never break a displayed tie by OSM ID.
    if ways[0]["distance_m"] == ways[1]["distance_m"]:
        return "tied"
    return "same" if note["way"] == ways[0]["way"] else "different"


def _cue(view):
    from robotready.providers.vision.segformer_onnx import MODEL_ID, MODEL_REVISION
    if not any(m.get("is_mock") is False and m.get("model_id") == MODEL_ID
               and m.get("model_revision") == MODEL_REVISION and m.get("detected_classes")
               for m in view.get("models", [])):
        return None
    return bool(sidewalks.model_cues(view))


def summarize(records):
    """One camera per row, one vote per active camera/yaw. No independence assumption."""
    groups = {key: dict(cameras=0, reviewed=0) for key in ("single", "multiple", "other")}
    choice = dict(same=0, different=0, single=0, uncertain=0, unspecified=0, tied=0, unavailable=0)
    vision = dict(both=0, neither=0, model_only=0, human_only=0, missing=0, uncertain=0)
    waiting = {"single": [], "multiple": []}
    revisit = []
    annotated = sides = 0
    for image, context, views, notes, preview_angles in records:
        count = 0 if context["incomplete"] else context["count"]
        group = "multiple" if count > 1 else "single" if count == 1 else "other"
        groups[group]["cameras"] += 1
        active = {yaw: n for yaw, n in notes.items() if yaw in views and n["decision"] != "reset"}
        if active:
            groups[group]["reviewed"] += 1
        elif count and preview_angles:
            # Choose a reproducible first angle independent of model predictions.
            yaw = preview_angles[(image-1) % len(preview_angles)]
            ways = context["candidates"]
            gap = round(ways[1]["distance_m"] - ways[0]["distance_m"], 1) if count > 1 else None
            waiting[group].append(dict(image=image, yaw=yaw, count=count, gap_m=gap))
        for yaw, note in active.items():
            annotated += 1
            sides += int(bool(note["side"]))
            category = _comparison(context, note)
            choice[category] += 1
            # Keep these local links separate from new cameras and the shareable summary.
            if category == "unspecified" and note["way"] is None and yaw in preview_angles:
                revisit.append(dict(image=image, yaw=yaw, count=count))
            if note["decision"] == "uncertain":
                vision["uncertain"] += 1
                continue
            cue = _cue(views[yaw])
            if cue is None:
                vision["missing"] += 1
            elif note["decision"] == "visible":
                vision["both" if cue else "human_only"] += 1
            else:
                vision["model_only" if cue else "neither"] += 1
    # Alternate hard and clearer comparisons. Exact display ties cannot test nearest-way agreement.
    ranked = sorted(waiting["multiple"], key=lambda p: (p["gap_m"], p["image"]))
    distinct = [p for p in ranked if p["gap_m"]]
    mid = (len(distinct)+1)//2
    waiting["multiple"] = [item for pair in zip_longest(distinct[:mid], reversed(distinct[mid:]))
                           for item in pair if item] + [p for p in ranked if not p["gap_m"]]
    # Stop suggesting new cameras after the small manual check. Never auto-expand the sample.
    order = sorted(waiting, key=lambda g: groups[g]["reviewed"])
    batches = [waiting[g][:max(0, TARGET - groups[g]["reviewed"])] for g in order]
    queue = [item for pair in zip_longest(*batches) for item in pair if item]
    compared = choice["same"] + choice["different"]
    choice["agreement"] = choice["same"]/compared if compared else None
    summary = dict(schema="street-review-v1", unit="camera_angle", scope="saved_local_trial",
                   groups=groups, target_per_group=TARGET, annotated=annotated, with_side=sides,
                   nearest=choice, sidewalk_cue=vision, routing_evidence=False, ground_truth=False)
    return dict(summary=summary, queue=queue, revisit=sorted(revisit, key=lambda item: (item["image"], item["yaw"])))


def _previews(home, sha, views):
    if not re.fullmatch("[0-9a-f]{64}", sha):
        return []
    result = []
    for yaw in sorted(views):
        if not isinstance(yaw, int) or not 0 <= yaw < 360:
            continue
        path = home / "thumbnails" / sha[:2] / f"{sha}-{yaw}.jpg"
        if path.resolve() == path and path.is_file() and 0 < path.stat().st_size <= 256000:
            result.append(yaw)
    return result


def build(db, home, pipeline_hash, contexts):
    rows = db.execute("""SELECT id,sha,pose FROM images WHERE state='done' ORDER BY id LIMIT 101""").fetchall()
    if len(rows) > 100 or len(rows) != len(contexts):
        raise ValueError("Reopen the saved trial")
    versions = {}
    for image, sha, pose in rows:
        context = contexts[image, pose]
        key = street_notes.version(image, sha, pose, pipeline_hash, context)
        versions[key] = (image, sha, context)
    notes = street_notes.snapshot(home, versions)

    def records():
        for key, (image, sha, context) in versions.items():
            raw = db.execute("SELECT observation FROM results WHERE sha=?", (sha,)).fetchone()
            views = {view["yaw"]: view for view in json.loads(raw[0])["views"]}
            yield image, context, views, notes.get(key, {}), _previews(home, sha, views)
    return summarize(records())
