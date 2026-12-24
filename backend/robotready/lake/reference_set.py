"""Human-verified reference set schema, draft exporter, and conservative association evaluator.

Separates synthetic_fixture and human_verified records strictly, never infers heading or
chronological vehicle tracks from pose order/timestamps, never runs AI models, and emits
strictly coordinate-free aggregate evaluation reports.
"""
from collections import Counter
from contextlib import closing
from datetime import datetime
import json
import os
from pathlib import Path
import sqlite3
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from robotready import panorama_trial
from . import street_context, street_notes
from .inventory import Rights
from .pose import Pose
from .spatial import Region, reasons
from .worker import configuration

SET_SCHEMA = "reference-set-v1"
EVAL_SCHEMA = "reference-eval-v1"
EVAL_METHOD = "conservative-association-eval-v1"

CATEGORIES = ("parallel_streets", "intersection", "opposite_sidewalk", "single_street")
AMBIGUOUS_CATEGORIES = frozenset(("parallel_streets", "intersection", "opposite_sidewalk"))
DATA_ORIGINS = ("human_verified", "synthetic_fixture")
EXPECTED_ACTIONS = ("abstain", "match")
SIDEWALK_JUDGMENTS = ("visible", "not_visible", "uncertain")
COMPASS_SIDES = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")
VALID_REASON_FLAGS = frozenset({
    "missing_position",
    "outside_pack",
    "no_nearby_edge",
    "panorama",
    "missing_accuracy",
    "low_accuracy",
    "too_far",
    "near_boundary",
    "competing_edges",
    "missing_heading",
    "heading_mismatch",
    "steep_pitch",
    "junction",
    "centerline",
    "side_conflict",
})

MAX_CASES = 1000
MAX_FILE_BYTES = 2_000_000
_PLACEHOLDER_PROVENANCE = frozenset({"unknown", "none", "n/a", "pending", "unverified"})


class ReferenceCase(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    case_id: str = Field(pattern=r"^[A-Za-z0-9._-]{1,64}$")
    category: Literal["parallel_streets", "intersection", "opposite_sidewalk", "single_street"]
    data_origin: Literal["human_verified", "synthetic_fixture"]
    pose: Pose
    panorama: bool = False
    yaw: int | None = Field(default=None, ge=0, lt=360)
    expected_action: Literal["abstain", "match"]
    expected_segment: str | None = Field(default=None, min_length=1, max_length=120)
    expected_way: str | None = Field(default=None, pattern=r"^[0-9]{1,20}$")
    expected_side: Literal["N", "NE", "E", "SE", "S", "SW", "W", "NW"] | None = None
    expected_sidewalk: Literal["visible", "not_visible", "uncertain"] = "uncertain"
    expected_flags: list[str] = Field(default_factory=list, max_length=16)
    provenance: str = Field(min_length=1, max_length=200)
    verified_at: datetime | None = None
    reviewer_note: str | None = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def validate_case(self):
        stripped_provenance = self.provenance.strip()
        if not stripped_provenance or stripped_provenance.lower() in _PLACEHOLDER_PROVENANCE:
            raise ValueError("Document concrete provenance for each reference case")
        if not self.panorama and self.yaw is not None:
            raise ValueError("yaw is only valid for panorama cases")
        if self.verified_at is not None and self.verified_at.tzinfo is None:
            raise ValueError("Use ISO timestamps with offset")
        if self.data_origin == "human_verified" and self.verified_at is None:
            raise ValueError("human_verified cases require verified_at timestamp")
        if self.expected_side is not None and (not self.expected_way or self.expected_sidewalk != "visible"):
            raise ValueError("expected_side requires expected_way and expected_sidewalk='visible'")
        if self.expected_action == "match" and not self.expected_segment:
            raise ValueError("expected_action='match' requires expected_segment")
        if self.expected_action == "abstain" and self.expected_segment is not None:
            raise ValueError("expected_action='abstain' must not set expected_segment")
        if len(set(self.expected_flags)) != len(self.expected_flags):
            raise ValueError("Duplicate entries in expected_flags")
        unknown_flags = [flag for flag in self.expected_flags if flag not in VALID_REASON_FLAGS]
        if unknown_flags:
            raise ValueError(f"Unknown expected_flags: {', '.join(unknown_flags)}")
        if self.expected_action == "match":
            if self.panorama:
                raise ValueError("360 panoramas must abstain from automatic matching")
            if self.pose.lon is None or self.pose.lat is None:
                raise ValueError("Cannot expect automatic match without coordinates")
            if self.pose.heading is None:
                raise ValueError("Cannot expect automatic match without verified heading")
            if self.pose.accuracy_m is None or self.pose.accuracy_m > 10:
                raise ValueError("Cannot expect automatic match without accuracy_m <= 10")
            if self.category in AMBIGUOUS_CATEGORIES:
                raise ValueError("Ambiguous geometry categories must expect abstain")
            if self.expected_flags:
                raise ValueError("expected_action='match' cannot require abstention flags")
        return self


class ReferenceSet(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, populate_by_name=True)

    schema_version: Literal["reference-set-v1"] = Field(default=SET_SCHEMA, alias="schema")
    data_origin: Literal["human_verified", "synthetic_fixture"]
    region: str = Field(min_length=1, max_length=80)
    chronological_track_inferred: Literal[False] = False
    private_local_only: bool = True
    notes: str | None = Field(default=None, max_length=500)
    cases: list[ReferenceCase] = Field(min_length=1, max_length=MAX_CASES)

    @model_validator(mode="after")
    def validate_set(self):
        seen_ids: set[str] = set()
        for case in self.cases:
            if case.data_origin != self.data_origin:
                raise ValueError("Cannot mix synthetic_fixture and human_verified records in one reference set")
            if case.case_id in seen_ids:
                raise ValueError(f"Duplicate case_id: {case.case_id}")
            seen_ids.add(case.case_id)
        if self.data_origin == "human_verified" and not self.private_local_only:
            raise ValueError("human_verified reference sets must keep private_local_only=True")
        return self


def _is_unsafe_path(path: Path) -> bool:
    return path.is_symlink() or path.resolve() != Path(os.path.abspath(path))


def load_reference_set(path: Path) -> ReferenceSet:
    """Safely load and validate a bounded local reference-set-v1 JSON file."""
    if _is_unsafe_path(path) or not path.is_file():
        raise ValueError("Reference file missing or unsafe path")
    if path.stat().st_size > MAX_FILE_BYTES:
        raise ValueError("Reference file exceeds maximum size")
    return ReferenceSet.model_validate_json(path.read_bytes())


def _rate(numerator: int, denominator: int) -> float | None:
    if denominator <= 0:
        return None
    return round(numerator / denominator, 4)


def export_report(raw: dict) -> dict:
    """Return a strictly coordinate-free aggregate evaluation summary (allowlist only)."""
    origin = str(raw["data_origin"])
    if origin not in DATA_ORIGINS:
        raise ValueError("Invalid data_origin")
    m = raw["metrics"]
    histogram = {
        flag: int(count)
        for flag, count in sorted(m.get("reason_flag_histogram", {}).items())
        if flag in VALID_REASON_FLAGS and int(count) > 0
    }
    metrics = {
        "total_cases": int(m["total_cases"]),
        "expected_abstain": int(m["expected_abstain"]),
        "expected_match": int(m["expected_match"]),
        "actual_abstain": int(m["actual_abstain"]),
        "actual_match": int(m["actual_match"]),
        "correct_abstentions": int(m["correct_abstentions"]),
        "false_auto_assignments": int(m["false_auto_assignments"]),
        "correct_matches": int(m["correct_matches"]),
        "wrong_segment_matches": int(m["wrong_segment_matches"]),
        "missed_matches": int(m["missed_matches"]),
        "false_associations": int(m["false_associations"]),
        "abstention_rate": m["abstention_rate"],
        "correct_abstention_rate": m["correct_abstention_rate"],
        "false_auto_assignment_rate": m["false_auto_assignment_rate"],
        "match_precision": m["match_precision"],
        "false_association_rate": m["false_association_rate"],
        "heading_missing_cases": int(m["heading_missing_cases"]),
        "heading_missing_auto_assigned": int(m["heading_missing_auto_assigned"]),
        "panorama_cases": int(m["panorama_cases"]),
        "panorama_auto_assigned": int(m["panorama_auto_assigned"]),
        "flag_checks_total": int(m["flag_checks_total"]),
        "flag_checks_passed": int(m["flag_checks_passed"]),
        "reason_flag_histogram": histogram,
    }
    by_category = {}
    for category in CATEGORIES:
        bucket = raw["by_category"][category]
        by_category[category] = {
            "cases": int(bucket["cases"]),
            "expected_abstain": int(bucket["expected_abstain"]),
            "expected_match": int(bucket["expected_match"]),
            "correct_abstentions": int(bucket["correct_abstentions"]),
            "false_auto_assignments": int(bucket["false_auto_assignments"]),
            "correct_matches": int(bucket["correct_matches"]),
            "wrong_segment_matches": int(bucket["wrong_segment_matches"]),
            "missed_matches": int(bucket["missed_matches"]),
            "flag_checks_total": int(bucket["flag_checks_total"]),
            "flag_checks_passed": int(bucket["flag_checks_passed"]),
        }
    sc = raw.get("street_context") or {"enabled": False}
    if sc.get("enabled"):
        street_block = {
            "enabled": True,
            "source_sha256": sc.get("source_sha256"),
            "radius_m": int(sc["radius_m"]),
            "cases_checked": int(sc["cases_checked"]),
            "incomplete": int(sc["incomplete"]),
            "single_candidate": int(sc["single_candidate"]),
            "multiple_candidates": int(sc["multiple_candidates"]),
            "no_candidate": int(sc["no_candidate"]),
            "with_expected_way": int(sc["with_expected_way"]),
            "expected_way_in_candidates": int(sc["expected_way_in_candidates"]),
            "nearest_unambiguous_same": int(sc["nearest_unambiguous_same"]),
            "nearest_unambiguous_different": int(sc["nearest_unambiguous_different"]),
            "nearest_tied": int(sc["nearest_tied"]),
            "assigned": False,
            "routing_evidence": False,
        }
    else:
        street_block = {"enabled": False}

    return {
        "schema": EVAL_SCHEMA,
        "method": EVAL_METHOD,
        "region": str(raw["region"]),
        "data_origin": origin,
        "synthetic_only": origin == "synthetic_fixture",
        "chronological_track_inferred": False,
        "auto_assigned_under_ambiguity": metrics["false_auto_assignments"] > 0,
        "routing_evidence": False,
        "ground_truth_for_city": False,
        "metrics": metrics,
        "by_category": by_category,
        "street_context": street_block,
    }


def write_report(path: Path, report: dict) -> dict:
    """Write a coordinate-free reference-eval-v1 summary safely."""
    if path.is_symlink() or path.is_dir():
        raise ValueError("Unsafe report output path")
    clean = export_report(report)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise ValueError("Unsafe report output path")
    path.write_text(json.dumps(clean, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return clean


def _empty_category_bucket() -> dict[str, int]:
    return {
        "cases": 0,
        "expected_abstain": 0,
        "expected_match": 0,
        "correct_abstentions": 0,
        "false_auto_assignments": 0,
        "correct_matches": 0,
        "wrong_segment_matches": 0,
        "missed_matches": 0,
        "flag_checks_total": 0,
        "flag_checks_passed": 0,
    }


def evaluate(
    ref_set: ReferenceSet,
    region_key: str | None = None,
    *,
    streets_dir: Path | None = None,
    regions: dict[bool, Region] | None = None,
) -> dict:
    """Evaluate each reference case independently against conservative association policy."""
    target_region = region_key or ref_set.region
    ordered_cases = sorted(ref_set.cases, key=lambda c: c.case_id)
    owned_regions: dict[bool, Region] = {}
    if regions is None:
        needed_modes = sorted({case.panorama for case in ordered_cases})
        for mode in needed_modes:
            owned_regions[mode] = Region(target_region, panorama=mode)
        active_regions = owned_regions
    else:
        active_regions = regions

    try:
        flag_histogram: Counter[str] = Counter()
        by_category = {cat: _empty_category_bucket() for cat in CATEGORIES}
        expected_abstain = expected_match = 0
        actual_abstain = actual_match = 0
        correct_abstentions = false_auto_assignments = 0
        correct_matches = wrong_segment_matches = missed_matches = 0
        heading_missing_cases = heading_missing_auto_assigned = 0
        panorama_cases = panorama_auto_assigned = 0
        flag_checks_total = flag_checks_passed = 0

        for case in ordered_cases:
            # Evaluate strictly per pose; never inspect adjacent records or timestamps.
            active_region = active_regions[case.panorama]
            status, segment, candidates = active_region.associate(case.pose)
            actual_flags = set(reasons(case.pose, candidates, active_region.bounds, panorama=case.panorama))
            actual_action = "match" if status == "candidate" else "abstain"

            bucket = by_category[case.category]
            bucket["cases"] += 1
            for flag in actual_flags:
                flag_histogram[flag] += 1

            if case.pose.heading is None:
                heading_missing_cases += 1
                if actual_action == "match":
                    heading_missing_auto_assigned += 1
            if case.panorama:
                panorama_cases += 1
                if actual_action == "match":
                    panorama_auto_assigned += 1

            if actual_action == "match":
                actual_match += 1
            else:
                actual_abstain += 1

            if case.expected_action == "abstain":
                expected_abstain += 1
                bucket["expected_abstain"] += 1
                if actual_action == "abstain":
                    correct_abstentions += 1
                    bucket["correct_abstentions"] += 1
                else:
                    false_auto_assignments += 1
                    bucket["false_auto_assignments"] += 1
            else:
                expected_match += 1
                bucket["expected_match"] += 1
                if actual_action == "match" and segment == case.expected_segment:
                    correct_matches += 1
                    bucket["correct_matches"] += 1
                elif actual_action == "match":
                    wrong_segment_matches += 1
                    bucket["wrong_segment_matches"] += 1
                else:
                    missed_matches += 1
                    bucket["missed_matches"] += 1

            if case.expected_flags:
                flag_checks_total += 1
                bucket["flag_checks_total"] += 1
                if set(case.expected_flags).issubset(actual_flags):
                    flag_checks_passed += 1
                    bucket["flag_checks_passed"] += 1

        total_cases = len(ordered_cases)
        false_associations = false_auto_assignments + wrong_segment_matches
        metrics = {
            "total_cases": total_cases,
            "expected_abstain": expected_abstain,
            "expected_match": expected_match,
            "actual_abstain": actual_abstain,
            "actual_match": actual_match,
            "correct_abstentions": correct_abstentions,
            "false_auto_assignments": false_auto_assignments,
            "correct_matches": correct_matches,
            "wrong_segment_matches": wrong_segment_matches,
            "missed_matches": missed_matches,
            "false_associations": false_associations,
            "abstention_rate": _rate(actual_abstain, total_cases),
            "correct_abstention_rate": _rate(correct_abstentions, expected_abstain),
            "false_auto_assignment_rate": _rate(false_auto_assignments, expected_abstain),
            "match_precision": _rate(correct_matches, actual_match),
            "false_association_rate": _rate(false_associations, total_cases),
            "heading_missing_cases": heading_missing_cases,
            "heading_missing_auto_assigned": heading_missing_auto_assigned,
            "panorama_cases": panorama_cases,
            "panorama_auto_assigned": panorama_auto_assigned,
            "flag_checks_total": flag_checks_total,
            "flag_checks_passed": flag_checks_passed,
            "reason_flag_histogram": dict(flag_histogram),
        }

        street_block: dict = {"enabled": False}
        if streets_dir is not None:
            cameras = {case.case_id: case.pose.model_dump_json() for case in ordered_cases}
            contexts = street_context.lookup(streets_dir, cameras)
            incomplete = no_candidate = single_candidate = multiple_candidates = 0
            with_expected_way = expected_way_in_candidates = 0
            nearest_same = nearest_different = nearest_tied = 0
            source_sha256 = None
            for case in ordered_cases:
                raw_pose = cameras[case.case_id]
                ctx = contexts[(case.case_id, raw_pose)]
                if source_sha256 is None and ctx.get("source_sha256") is not None:
                    source_sha256 = ctx.get("source_sha256")
                if ctx["incomplete"]:
                    incomplete += 1
                elif ctx["count"] == 0:
                    no_candidate += 1
                elif ctx["count"] == 1:
                    single_candidate += 1
                else:
                    multiple_candidates += 1

                if case.expected_way is not None:
                    with_expected_way += 1
                    ways = ctx["candidates"]
                    if not ctx["incomplete"] and any(c["way"] == case.expected_way for c in ways):
                        expected_way_in_candidates += 1
                        if ctx["count"] > 1:
                            if ways[0]["distance_m"] == ways[1]["distance_m"]:
                                nearest_tied += 1
                            elif case.expected_way == ways[0]["way"]:
                                nearest_same += 1
                            else:
                                nearest_different += 1

            street_block = {
                "enabled": True,
                "source_sha256": source_sha256,
                "radius_m": street_context.RADIUS,
                "cases_checked": total_cases,
                "incomplete": incomplete,
                "single_candidate": single_candidate,
                "multiple_candidates": multiple_candidates,
                "no_candidate": no_candidate,
                "with_expected_way": with_expected_way,
                "expected_way_in_candidates": expected_way_in_candidates,
                "nearest_unambiguous_same": nearest_same,
                "nearest_unambiguous_different": nearest_different,
                "nearest_tied": nearest_tied,
                "assigned": False,
                "routing_evidence": False,
            }

        return export_report({
            "region": target_region,
            "data_origin": ref_set.data_origin,
            "metrics": metrics,
            "by_category": by_category,
            "street_context": street_block,
        })
    finally:
        for reg in owned_regions.values():
            reg.index.db.close()


def _check_draft_output_path(output_path: Path, root: Path, trial_folder: Path) -> None:
    if output_path.is_symlink() or output_path.is_dir():
        raise ValueError("Unsafe draft output path")
    out_resolved = output_path.resolve()
    if any((p / ".git").exists() for p in (out_resolved, *out_resolved.parents)):
        raise ValueError("Private reference draft must be stored outside Git")
    root_resolved = root.resolve()
    trial_resolved = trial_folder.resolve()
    if out_resolved == root_resolved or root_resolved in out_resolved.parents:
        raise ValueError("Draft output cannot be placed inside the source folder")
    if out_resolved == trial_resolved or trial_resolved in out_resolved.parents:
        raise ValueError("Draft output cannot be placed inside the saved trial folder")


def _write_private_json(output_path: Path, content: str) -> None:
    if output_path.is_symlink() or output_path.is_dir():
        raise ValueError("Unsafe draft output path")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if output_path.is_symlink():
        raise ValueError("Unsafe draft output path")
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(output_path, flags, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
    except Exception:
        raise
    if os.name == "posix":
        os.chmod(output_path, 0o600)


def export_trial_draft(trial_folder: Path, streets_dir: Path, output_path: Path) -> dict:
    """Convert active local street-notes-v1 annotations into a private draft reference-set-v1."""
    if os.getenv("ROBOTREADY_PUBLIC_DEMO") == "1":
        raise PermissionError("Private local trials unavailable in demo mode")

    home = trial_folder / "results"
    metadata = trial_folder / "metadata"
    db_path = home / "index.sqlite"
    for part in (trial_folder, home, metadata, db_path):
        if _is_unsafe_path(part):
            raise ValueError("Unsafe saved trial path")
    if not db_path.is_file():
        raise ValueError("Saved trial database not found")

    with closing(sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True, timeout=2)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        if db.execute("PRAGMA user_version").fetchone()[0] != 1:
            raise ValueError("Unsupported saved trial version")
        cfg_row = db.execute("SELECT document FROM config").fetchone()
        if not cfg_row:
            raise ValueError("Missing trial configuration")
        cfg = json.loads(cfg_row[0])
        root = Path(cfg["source"])
        expected = configuration(
            root,
            panorama_trial.REGION,
            "surface",
            metadata,
            panorama=True,
            filename_order="lat-lon",
            overlays=True,
        )
        rights = Rights.model_validate(expected["rights"])
        rows = db.execute(
            "SELECT id,path,sha,pose,state FROM images ORDER BY id LIMIT ?",
            (panorama_trial.BENCHMARK + 1,),
        ).fetchall()
        if (cfg != expected or not rights.previews or len(rows) > panorama_trial.BENCHMARK
                or trial_folder.name != panorama_trial.trial_key(rights, [r[1] for r in rows])):
            raise ValueError("Unexpected source, trial selection, permissions or pipeline")

        _check_draft_output_path(output_path, root, trial_folder)

        cameras = {img_id: raw_pose for img_id, _, _, raw_pose, state in rows if state == "done"}
        if not cameras:
            raise ValueError("No completed cameras")
        contexts = street_context.lookup(streets_dir, cameras)

        cases: list[ReferenceCase] = []
        by_category: Counter[str] = Counter()
        for img_id, _, sha, raw_pose, state in rows:
            if state != "done":
                continue
            obs_row = db.execute("SELECT observation FROM results WHERE sha=?", (sha,)).fetchone()
            allowed_yaws: set[int] | None = None
            if obs_row:
                obs = json.loads(obs_row[0])
                if "views" in obs and isinstance(obs["views"], list):
                    allowed_yaws = {v["yaw"] for v in obs["views"] if isinstance(v, dict) and "yaw" in v}
            ctx = contexts[(img_id, raw_pose)]
            key = street_notes.version(img_id, sha, raw_pose, cfg["hash"], ctx)
            notes = street_notes.read(home, key)
            pose = Pose.model_validate_json(raw_pose)
            for yaw, note in sorted(notes.items()):
                if note["decision"] == "reset":
                    continue
                if allowed_yaws is not None and yaw not in allowed_yaws:
                    continue
                category = "single_street" if (not ctx["incomplete"] and ctx["count"] == 1) else "parallel_streets"
                by_category[category] += 1
                verified_at = datetime.fromisoformat(note["created"])
                cases.append(ReferenceCase(
                    case_id=f"trial-{img_id}-yaw-{yaw}",
                    category=category,
                    data_origin="human_verified",
                    pose=pose,
                    panorama=True,
                    yaw=yaw,
                    expected_action="abstain",
                    expected_segment=None,
                    expected_way=note["way"],
                    expected_side=note["side"],
                    expected_sidewalk=note["decision"],
                    expected_flags=[],
                    provenance="local_human_review_street_notes_v1",
                    verified_at=verified_at,
                    reviewer_note=(
                        f"DRAFT from street-notes-v1 (street_count={ctx['count']}): confirm category manually"
                    ),
                ))

    if not cases:
        raise ValueError("No active street notes found for this saved trial")

    ref_set = ReferenceSet(
        data_origin="human_verified",
        region=panorama_trial.REGION,
        chronological_track_inferred=False,
        private_local_only=True,
        notes=(
            "DRAFT exported from local street-notes-v1.sqlite; manually verify categories "
            "(parallel_streets/intersection/opposite_sidewalk/single_street) and keep outside Git."
        ),
        cases=cases,
    )
    _write_private_json(output_path, ref_set.model_dump_json(indent=2, by_alias=True) + "\n")
    return {
        "schema": SET_SCHEMA,
        "data_origin": "human_verified",
        "region": ref_set.region,
        "exported_cases": len(cases),
        "by_category": {cat: int(by_category[cat]) for cat in CATEGORIES},
        "private_local_only": True,
        "chronological_track_inferred": False,
        "routing_evidence": False,
    }
