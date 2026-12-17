"""Read only packaged city extracts. Never resolve paths from client input."""
from functools import lru_cache
import json
from .osm_importer import REPO_ROOT, import_osm_json_elements

ROOT = REPO_ROOT / "data/osm/atlas"


def catalog():
    return {p.stem: json.loads(p.read_text(encoding="utf8"))
            for p in ROOT.glob("*.meta")}


@lru_cache(maxsize=2)
def load_city(key):
    meta = catalog()[key]
    payload = json.loads((ROOT / (key + ".json")).read_text(encoding="utf8"))
    return import_osm_json_elements(payload, split_edges=True, dataset_id=key,
                                    name=meta["name"], source_reference=meta["source"])


def map_record(seg, assessment):
    status = assessment.status.value
    # Incomplete hard checks remain unknown even if the soft score is high.
    if status == "compatible" and assessment.uncertainty_exposed:
        status = "conditional"
    if status == "unknown" and any(i.is_hard_check and i.uncertainty_note
                                   and i.status.value == "unknown" for i in assessment.issues):
        status = "conditional"
    return dict(id=seg.id, a=seg.from_node, b=seg.to_node,
                path=[(y, x) for x, y in seg.geometry.coordinates],
                name=seg.name, length=round(seg.length_m, 3), layer=status,
                status=assessment.status, coverage=assessment.coverage_0_1,
                missing=[i.criterion for i in assessment.issues if i.is_hard_check
                         and i.status.value == "unknown"],
                blocked=[i.criterion for i in assessment.issues if i.is_hard_check
                         and i.status.value == "blocked"])
