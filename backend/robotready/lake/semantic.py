"""Experimental, opt-in retrieval. No geometry, measurement or profile writes."""
from collections import Counter, deque
from hashlib import sha256
from io import BytesIO
import json
import re

import httpx
import numpy as np
from PIL import Image

from .replay import scene
from robotready.providers.vision.reasoner import Interpretation, PROMPT, Reasoner

WINDOW = 512
VERSION = "rgb-grid+classes-v1"
DDL = """
CREATE TABLE IF NOT EXISTS semantic(
 id INTEGER PRIMARY KEY, version TEXT, sha TEXT, vector BLOB, dhash TEXT,
 labels TEXT, checks TEXT, status TEXT, distance REAL, near INTEGER,
 interpretation TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(version,sha));
CREATE INDEX IF NOT EXISTS semantic_window ON semantic(version,id);
CREATE TABLE IF NOT EXISTS semantic_runs(
 version TEXT PRIMARY KEY, settings TEXT, active INTEGER DEFAULT 0);
"""


def descriptor(jpeg, cues):
    """Cheap visual grid plus hashed model-label presence, not a learned encoder."""
    with Image.open(BytesIO(jpeg), formats=["JPEG"]) as im:
        if max(im.size) > 320:
            raise ValueError("Expected a thumbnail")
        gray = np.asarray(im.convert("L").resize((9, 8)))
        fingerprint = int.from_bytes(np.packbits(gray[:, 1:] > gray[:, :-1]).tobytes(), "big")
        rgb = np.asarray(im.convert("RGB").resize((6, 6)), dtype=np.float32).flatten()
    visual = rgb / 255
    semantic = np.zeros(128, dtype=np.float32)
    for label in cues:
        semantic[sha256(label.encode()).digest()[0] % 128] = 1
    vector = np.concatenate([visual, [1.0], semantic * 4]).astype("<f4")
    return vector / np.linalg.norm(vector), fingerprint


def nearest(window, vector, fingerprint, k, threshold):
    if not window:
        return [], None, False
    matrix = np.stack([w[0] for w in window])
    distances = np.linalg.norm(matrix - vector, axis=1)
    indices = np.argsort(distances, kind="stable")[:k]
    # A dHash collision only flags a possible duplicate. Never suppress inference.
    near = any((fingerprint ^ w[1]).bit_count() <= 4 for w in window)
    return [window[i] for i in indices if distances[i] <= threshold], float(distances[indices[0]]), near


def rules(cues):
    checks = set()
    if cues["obstacles"]:
        checks.add("clearance")
    if cues["surfaces"]:
        checks.add("surface")
    if {"step", "stairs", "stairway"}.intersection(cues["surfaces"]):
        checks.add("level_change")
    return checks


def enrich(db, home, cfg, limit, k=5, threshold=0.12, provider: Reasoner | None = None, reuse=True, retry=False):
    if not cfg["rights"]["previews"] or not cfg["rights"]["inference"]:
        raise PermissionError("Review requires preview and inference permissions")
    if not 1 <= k <= 32 or not 0 <= threshold <= 2 or limit < 1:
        raise ValueError("Invalid retrieval settings")
    settings = json.dumps(dict(encoder=VERSION, pipeline=cfg["hash"], k=k, threshold=threshold,
                               window=WINDOW, reuse=reuse, provider=provider.identity if provider else None,
                               prompt=PROMPT, schema=Interpretation.model_json_schema()), sort_keys=True)
    version = sha256(settings.encode()).hexdigest()
    db.executescript(DDL)
    with db:
        db.execute("UPDATE semantic_runs SET active=0 WHERE active=1")
        db.execute("INSERT OR REPLACE INTO semantic_runs VALUES (?,?,1)", (version, settings))
        if retry:
            db.execute("DELETE FROM semantic WHERE version=? AND status IN ('invalid','unavailable')", (version,))
    window = deque(maxlen=WINDOW)
    rows = db.execute("""SELECT vector,dhash,labels,checks,status FROM semantic
        WHERE version=? AND vector IS NOT NULL ORDER BY id DESC LIMIT ?""", (version, WINDOW)).fetchall()
    for row in reversed(rows):
        window.append((np.frombuffer(row[0], dtype="<f4"), int(row[1], 16), row[2],
                       json.loads(row[3]), row[4]))
    stats = Counter(processed=0, hits=0, misses=0, calls=0, errors=0, near=0)
    # One result per SHA, including when multiple cameras refer to identical bytes.
    todo = db.execute("""SELECT r.sha,r.observation FROM results r
        WHERE NOT EXISTS (SELECT 1 FROM semantic s WHERE s.version=? AND s.sha=r.sha)
        AND EXISTS (SELECT 1 FROM images i WHERE i.sha=r.sha AND i.state='done')
        ORDER BY r.rowid LIMIT ?""", (version, limit))
    for sha, raw in todo:
        if (home / "PAUSE").exists():
            break
        path = home/"thumbnails"/sha[:2]/(sha+".jpg")
        try:
            if (not re.fullmatch("[0-9a-f]{64}", sha) or path.resolve() != path
                    or not path.is_file() or path.stat().st_size > 256000):
                raise ValueError("Invalid thumbnail")
            jpeg = path.read_bytes()
            cues = scene(json.loads(raw))
            labels = json.dumps([cues["surfaces"], cues["obstacles"]])
            vector, fingerprint = descriptor(jpeg, cues["surfaces"] + cues["obstacles"])
        except (OSError, ValueError, Image.DecompressionBombError):
            stats["errors"] += 1
            # Record a failed thumbnail so it cannot starve later batches.
            with db:
                db.execute("INSERT INTO semantic(version,sha,status) VALUES (?,?,'invalid')", (version, sha))
            continue
        neighbors, distance, near = nearest(window, vector, fingerprint, k, threshold)
        # Require identical local classes and direct anchors. No transitive propagation.
        anchors = [w for w in neighbors if w[2] == labels and w[4] == "novel" and w[3]]
        checks = rules(cues)
        interpretation = None
        if reuse and anchors and checks:
            status = "hit"
            checks.update(check for w in anchors for check in w[3])
            stats["hits"] += 1
        else:
            status = "novel"
            stats["misses"] += 1
            if provider:
                stats["calls"] += 1
                try:
                    answer = Interpretation.model_validate(provider.interpret(jpeg))
                    interpretation = answer.model_dump_json()
                    checks.update(answer.checks)
                except (httpx.HTTPError, ValueError, TypeError, KeyError, IndexError, OSError):
                    status = "unavailable"
                    stats["errors"] += 1
        checks = sorted(checks)
        with db:
            db.execute("""INSERT INTO semantic(version,sha,vector,dhash,labels,checks,status,distance,near,interpretation)
                VALUES (?,?,?,?,?,?,?,?,?,?)""", (version, sha, vector.tobytes(), f"{fingerprint:016x}",
                labels, json.dumps(checks), status, distance, int(near), interpretation))
        window.append((vector, fingerprint, labels, checks, status))
        stats["processed"] += 1
        stats["near"] += int(near)
    return dict(version=version, **stats)


def review_page(db, start, limit):
    """Rank only within a bounded page. Explicitly report pagination by image ID."""
    active = db.execute("SELECT version FROM semantic_runs WHERE active=1").fetchone()
    rows = db.execute("""SELECT i.id,m.status,m.segment,m.reviewed,s.status,s.near,s.interpretation,r.observation
        FROM images i JOIN matches m ON m.image=i.id JOIN results r ON r.sha=i.sha
        LEFT JOIN semantic s ON s.sha=i.sha AND s.version=?
        WHERE i.id>=? AND i.state='done' AND m.status!='manual' ORDER BY i.id LIMIT ?""",
        (active[0], start, limit+1))
    items = []
    for image, match, segment, cue, state, near, response, raw in rows:
        if len(items) == limit:
            return dict(items=sorted(items, key=lambda x: -x["priority"]), next_image=image)
        reasons = []
        if match in ("ambiguous", "unmatched"):
            reasons.append(match)
        if state in ("novel", "unavailable", "invalid"):
            reasons.append(state)
        if near:
            reasons.append("possible_duplicate")
        if response:
            answer = Interpretation.model_validate_json(response)
            if answer.confidence is None or answer.confidence < 0.5:
                reasons.append("low_self_rating")
            local = scene(json.loads(raw))
            if set(answer.surfaces) and local["surfaces"] and not set(local["surfaces"]).intersection(answer.surfaces):
                reasons.append("surface_disagreement")
        items.append(dict(image=image, segment=segment, reasons=reasons, priority=len(reasons)))
    return dict(items=sorted(items, key=lambda x: -x["priority"]), next_image=None)
