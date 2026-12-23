"""One writer with bounded threads for independent content hashes."""
from base64 import b64decode
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from PIL import Image, ImageOps
from .inventory import Pose, digest, inventory, permissions, open_source
from .spatial import Region
from .panorama import SPEC, perspectives
from .store import index
from . import sidewalks
from robotready.providers.geo import atlas
from robotready.providers.vision.assets import SHA256
from robotready.providers.vision.combined import combine
from robotready.providers.vision.depth import DepthProvider
from robotready.providers.vision.detector import Detector
from robotready.providers.vision.segformer_onnx import MODEL_REVISION, SegFormerONNXProvider


def configuration(source, region, mode, metadata=None, device="cpu", panorama=False, filename_order=None, overlays=False):
    rights = permissions(source, metadata)
    if device == "cuda" and mode == "off":
        raise ValueError("Select an inference mode for CUDA")
    if mode != "off" and not rights.inference:
        raise PermissionError("Missing inference rights")
    if region not in atlas.catalog():
        raise ValueError("Unknown city")
    pipeline = dict(version=1, mode=mode, device=device, weights=SHA256 if mode != "off" else {},
                    revisions=[MODEL_REVISION, Detector.revision, DepthProvider.revision],
                    region=region, network=digest(atlas.ROOT / (region+".json")))
    if mode == "surface":
        pipeline["weights"] = {name: SHA256[name] for name in ("model_quantized.onnx", "config.json")}
        pipeline["revisions"] = [MODEL_REVISION]
    if overlays:
        if not rights.previews or mode == "off":
            raise ValueError("Model overlays require preview rights and active inference")
        pipeline["overlays"] = "jpeg320-v1"
    if filename_order:
        pipeline["filename_order"] = filename_order
    if panorama:
        pipeline["panorama"] = SPEC
    return dict(source=str(source), metadata=str(metadata or source), rights=rights.model_dump(), pipeline=pipeline,
                hash=sha256(json.dumps(pipeline, sort_keys=True).encode()).hexdigest())


def scan(db, root, limit, batch, metadata=None, filename_order=None):
    total = 0

    def receive(*args):
        nonlocal total
        index(db, *args)
        total += 1
        if total % batch == 0:
            db.commit()

    with db:
        return inventory(root, receive, limit, metadata, filename_order=filename_order)


def save(home, directory, sha, data):
    folder = home / directory / sha[:2]
    folder.mkdir(exist_ok=True)
    if folder.resolve() != folder:
        raise ValueError("Unsafe derivative directory")
    with NamedTemporaryFile(dir=folder, delete=False) as f:
        f.write(data)
    Path(f.name).replace(folder / (sha + ".jpg"))


def encoded(image):
    output = BytesIO()
    image.save(output, format="JPEG", quality=88)
    return output.getvalue()


def observe(raw, providers, overlay_target=None):
    result = dict(models=[], surfaces=[], obstacles=[], metric=None)
    if providers:
        result_set = combine(raw, providers, providers.__contains__)
        if set(result_set.results) != set(providers):
            raise RuntimeError("Incomplete model run")
        if overlay_target:
            home, stem = overlay_target
            for key in ("real", "detector"):
                prediction = result_set.results.get(key)
                if prediction and prediction.overlay_png:
                    with Image.open(BytesIO(b64decode(prediction.overlay_png)), formats=["PNG"]) as layer:
                        layer.thumbnail((320, 320))
                        save(home, "thumbnails", stem + "-" + key, encoded(layer.convert("RGB")))
        result.update(surfaces=result_set.surface_cues, obstacles=result_set.obstacle_cues,
                      models=[m.model_dump(mode="json", exclude={"overlay_png", "derived_evidence"})
                              for m in result_set.results.values()])
    return result


def process(home, config, row, providers):
    root = Path(config["source"])
    path = root / row["path"]
    if path.resolve() != path or digest(path) != row["sha"]:
        raise ValueError("Reindex changed input")
    with open_source(path, panorama="panorama" in config["pipeline"]) as (im, _):
        if im.width * im.height > 32_000_000:
            raise ValueError("Image too large")
        if "panorama" in config["pipeline"] and im.width != 2*im.height:
            raise ValueError("Expected full panorama")
        im.thumbnail((1600, 1600))
        image = ImageOps.exif_transpose(im).convert("RGB")
    image.info.clear()
    raw = encoded(image)

    def target(suffix=""):
        if config["rights"]["previews"] and config["pipeline"].get("overlays"):
            return home, row["sha"] + suffix
        return None

    if "panorama" in config["pipeline"]:
        result = dict(models=[], surfaces=[], obstacles=[], metric=None, views=[])
        for yaw, view in perspectives(image):
            result["views"].append(dict(yaw=yaw, **observe(encoded(view), providers, target(f"-{yaw}"))))
            if config["rights"]["previews"]:
                view.thumbnail((240, 240))
                save(home, "thumbnails", row["sha"] + "-" + str(yaw), encoded(view))
    else:
        result = observe(raw, providers, target())
    if config["rights"]["previews"]:
        save(home, "optimized", row["sha"], raw)
        image.thumbnail((320, 320))
        thumb = BytesIO()
        image.save(thumb, format="JPEG", quality=80)
        save(home, "thumbnails", row["sha"], thumb.getvalue())
    return json.dumps(result, allow_nan=False)


def run(db, home, config, limit, batch, workers, retries, *, progress=None):
    if (home / "PAUSE").exists() or not db.execute(
            "SELECT 1 FROM images WHERE state='pending' LIMIT 1").fetchone():
        return 0
    mode = config["pipeline"]["mode"]
    device = config["pipeline"]["device"]
    providers = {}
    if mode in ("apache", "research"):
        providers.update(detector=Detector(device=device), depth=DepthProvider(device=device))
    elif mode not in ("surface", "off"):
        raise ValueError("Unknown inference mode")
    if mode in ("research", "surface"):
        providers["real"] = SegFormerONNXProvider(device=device)
    if not all(p.is_available() for p in providers.values()):
        raise RuntimeError("Required weights or execution provider unavailable. Queue preserved.")
    region = Region(config["pipeline"]["region"], panorama="panorama" in config["pipeline"])
    if mode in ("research", "surface"):
        sidewalks.ensure_index(db)
    done = 0
    with ThreadPoolExecutor(workers) as pool:
        while done < limit and not (home / "PAUSE").exists():
            rows = db.execute("""SELECT id,path,sha,pose,attempts FROM images
                WHERE state='pending' ORDER BY id LIMIT ?""", (min(batch, limit-done),)).fetchall()
            if not rows:
                break
            with db:
                db.executemany("UPDATE images SET state='running', attempts=attempts+1 WHERE id=?",
                               [(r["id"],) for r in rows])
            jobs = {}
            for r in rows:
                key = r["sha"]
                if key not in jobs and not db.execute("SELECT 1 FROM results WHERE sha=?", (key,)).fetchone():
                    jobs[key] = pool.submit(process, home, config, r, providers)
            with db:
                for r in rows:
                    try:
                        if r["sha"] in jobs:
                            result = jobs[r["sha"]].result()
                            db.execute("INSERT OR IGNORE INTO results(sha,observation) VALUES (?,?)",
                                       (r["sha"], result))
                        if mode in ("research", "surface"):
                            # Derive from this content only, keeping per-camera reviews intact.
                            prior = db.execute("SELECT sha FROM sidewalk_index_v1 WHERE image=?", (r["id"],)).fetchone()
                            if not prior or prior[0] != r["sha"]:
                                raw = db.execute("SELECT observation FROM results WHERE sha=?", (r["sha"],)).fetchone()[0]
                                sidewalks.save(db, r["id"], r["sha"], sidewalks.model_cues(json.loads(raw)))
                        status, segment, candidates = region.associate(Pose.model_validate_json(r["pose"]))
                        db.execute("INSERT OR REPLACE INTO matches VALUES (?,?,?,?,NULL)",
                                   (r["id"], segment, status, json.dumps(candidates)))
                        state, error = "done", None
                    except Exception as exc:
                        state = "pending" if r["attempts"] < retries else "failed"
                        error = type(exc).__name__
                    db.execute("UPDATE images SET state=?,error=?,changed=CURRENT_TIMESTAMP WHERE id=?",
                               (state, error, r["id"]))
            done += len(rows)
            if progress:
                progress(done)
    return done
