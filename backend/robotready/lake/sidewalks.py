"""Private, camera-referenced sidewalk cues. Never creates a graph edge."""
import json
from datetime import datetime, timezone

DECISIONS = ("visible", "not_visible", "uncertain", "reset")


def ensure_index(db):
    db.execute("""CREATE TABLE IF NOT EXISTS sidewalk_index_v1(
        image INTEGER PRIMARY KEY REFERENCES images(id) ON DELETE CASCADE,
        sha TEXT NOT NULL, cues TEXT NOT NULL, active INTEGER NOT NULL)""")


def available(db):
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='sidewalk_index_v1'").fetchone())


def model_cues(observation):
    """Retain exact provider statistics. No text parsing, score threshold or heading inference."""
    from robotready.providers.vision.segformer_onnx import MODEL_ID, MODEL_REVISION

    cues = []
    for view in observation.get("views", [observation]):
        for m in view["models"]:
            if (m.get("is_mock") is not False or m.get("model_id") != MODEL_ID
                    or m.get("model_revision") != MODEL_REVISION):
                continue
            for c in m["detected_classes"]:
                if c["label"].casefold() == "sidewalk" and c["pixel_fraction"] > 0:
                    cues.append(dict(yaw=view.get("yaw"), model_id=MODEL_ID, revision=MODEL_REVISION,
                                     fraction=c["pixel_fraction"], confidence=c["mean_confidence"],
                                     inferred_at=m["inferred_at"], review=None))
                    break
    return cues


def active(cue):
    return cue["review"] == "visible" or (cue["review"] is None and bool(cue.get("model_id")))


def save(db, image, sha, cues):
    db.execute("INSERT OR REPLACE INTO sidewalk_index_v1 VALUES (?,?,?,?)",
               (image, sha, json.dumps(cues, allow_nan=False), int(any(map(active, cues)))))


def populate(db, limit, batch, pause):
    """Backfill completed v1 jobs in bounded batches. Never rerun a vision model."""
    ensure_index(db)
    count = 0
    start = 0
    while count < limit and not pause.exists():
        rows = db.execute("""SELECT i.id,i.sha,r.observation FROM images i JOIN results r ON r.sha=i.sha
            LEFT JOIN sidewalk_index_v1 s ON s.image=i.id AND s.sha=i.sha
            WHERE i.state='done' AND i.id>? AND s.image IS NULL ORDER BY i.id LIMIT ?""",
            (start, min(batch, limit-count))).fetchall()
        if not rows:
            break
        with db:
            for start, sha, raw in rows:
                save(db, start, sha, model_cues(json.loads(raw)))
                count += 1
    return count


def details(db, image, sha):
    if not available(db):
        return []
    row = db.execute("SELECT cues FROM sidewalk_index_v1 WHERE image=? AND sha=?", (image, sha)).fetchone()
    return json.loads(row[0]) if row else []


def annotate(db, image, yaw, decision):
    """Correct visual presence on one view only. Do not edit spatial associations."""
    if decision not in DECISIONS:
        raise ValueError("Unknown decision")
    row = db.execute("""SELECT i.sha,r.observation FROM images i JOIN results r USING(sha)
                       WHERE i.id=? AND i.state='done'""", (image,)).fetchone()
    if not row:
        raise ValueError("Expected a completed image")
    sha, raw = row
    obs = json.loads(raw)
    if yaw not in [v.get("yaw") for v in obs.get("views", [obs])]:
        raise ValueError("Specify a stored panorama yaw, or omit yaw for a regular image")
    ensure_index(db)
    cues = details(db, image, sha) or model_cues(obs)
    cue = next((item for item in cues if item["yaw"] == yaw), None)
    if cue is None:
        cue = dict(yaw=yaw, review=None)
        cues.append(cue)
    before = cue["review"]
    cue.update(review=None if decision == "reset" else decision,
               reviewed_at=datetime.now(timezone.utc).isoformat())
    if decision == "reset" and not cue.get("model_id"):
        cues.remove(cue)
    with db:
        save(db, image, sha, cues)
        db.execute("INSERT INTO events(action,detail) VALUES ('sidewalk_annotation',?)",
                   (json.dumps(dict(image=image, sha=sha, yaw=yaw, previous=before, decision=decision)),))
    return dict(image=image, yaw=yaw, decision=decision, routing_evidence=False)


def coverage(db, bounds):
    """Count camera records, not streets. No names, coordinates or absent-sidewalk counts."""
    w, s, e, n = bounds
    row = db.execute("""SELECT count(*) AS completed, count(v.image) AS indexed,
        coalesce(sum(v.active),0) AS with_cues,
        count(CASE WHEN v.active=1 AND m.segment IS NULL AND m.status IN ('ambiguous','unmatched')
            AND json_extract(i.pose,'$.lat') BETWEEN ? AND ?
            AND json_extract(i.pose,'$.lon') BETWEEN ? AND ? THEN 1 END) AS in_layer
        FROM images i JOIN matches m ON m.image=i.id
        LEFT JOIN sidewalk_index_v1 v ON v.image=i.id AND v.sha=i.sha
        WHERE i.state='done'""", (s, n, w, e)).fetchone()
    return dict(row)
