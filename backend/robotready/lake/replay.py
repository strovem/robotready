"""Pure review hints from this camera only. No graph permissions or model calls."""
from robotready.models import RobotProfile


def labels(cues):
    return sorted({cue.partition(" (")[0].strip().lower() for cue in cues})


def scene(observation):
    """Pool presence across views, never count overlapping detections as independent."""
    views = observation.get("views") or [observation]
    models = [model for view in views for model in view["models"]]
    return dict(
        surfaces=labels(c for v in views for c in v["surfaces"]),
        obstacles=labels(c for v in views for c in v["obstacles"]),
        models=sorted({m["model_id"] for m in models}),
        inferred_at=max((m["inferred_at"] for m in models if m.get("inferred_at")), default=None),
        panorama="views" in observation,
    )


def replay(data, profile: RobotProfile):
    """Produce inspection tasks, including for observations with missing capture time."""
    excluded = set(profile.incompatible_surfaces)
    for item in data["items"]:
        terrain = set(item["surfaces"])
        if "stairway" in terrain:
            terrain.add("stairs")
        checks = []
        if item["obstacles"] or item["cue"] == "obstacle":
            checks.append("width")
        if terrain & {"stairs", "step"}:
            checks.append("step")
        if terrain & excluded:
            checks.append("terrain")
        if item["stale"] is not False:
            checks.append("date")
        if item["panorama"] or item["association"] != "manual":
            checks.append("alignment")
        item["checks"] = checks
        item["terrain_flags"] = sorted(terrain & excluded)
    data["profile_review"] = dict(profile_id=profile.id, required_width_m=profile.required_clear_width_m,
                                  max_step_m=profile.max_step_m, physical_status="unknown")
    return data
