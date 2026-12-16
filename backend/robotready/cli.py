"""Offline CLI demonstration for RobotReady (Milestone M1).

Runs purely deterministically without internet access, AI models, or external keys:
    python3 -m robotready.cli
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from robotready.core.profiles import get_default_profiles, get_profile_by_id
from robotready.core.route import evaluate_dataset_segments, plan_route
from robotready.core.score import RULE_VERSION
from robotready.models import (
    PedestrianNetworkDataset,
    RobotProfile,
    RouteMode,
    RouteResult,
    ScoreResult,
)
from robotready.providers.geo.synthetic import (
    DEFAULT_SYNTHETIC_FIXTURE_PATH,
    load_synthetic_dataset,
)

DEFAULT_DEMO_PAIRS: list[tuple[str, str, str]] = [
    ("N_HUB", "N_DEST_A", "Alternative route / shortcut vs wider reroute"),
    ("N_HUB", "N_BYPASS_1", "Profile-dependent reachability (found vs no_path)"),
    ("N_HUB", "N_ISOLATED_1", "Hard-blocked & unknown spur (no_path)"),
    ("N_HUB", "N_ISLAND_2", "Disconnected island component (no_path)"),
]


def _load_dataset(fixture_path: str | None) -> PedestrianNetworkDataset:
    if fixture_path is None:
        return load_synthetic_dataset()
    path = Path(fixture_path)
    raw = path.read_text(encoding="utf-8")
    return PedestrianNetworkDataset.model_validate_json(raw)


def _select_profiles(profile_arg: str) -> list[RobotProfile]:
    if profile_arg == "all":
        return get_default_profiles()
    return [get_profile_by_id(profile_arg)]


def run_demo(
    *,
    fixture_path: str | None = None,
    profile_arg: str = "all",
    start_node: str | None = None,
    end_node: str | None = None,
    mode: RouteMode = RouteMode.STRICT,
) -> dict:
    """Execute deterministic segment evaluations and route queries."""
    dataset = _load_dataset(fixture_path)
    profiles = _select_profiles(profile_arg)

    if start_node is not None or end_node is not None:
        s_node = start_node or "N_HUB"
        e_node = end_node or "N_DEST_A"
        od_pairs = [(s_node, e_node, "Requested O-D route")]
    else:
        od_pairs = DEFAULT_DEMO_PAIRS

    assessments_by_profile: dict[str, dict[str, ScoreResult]] = {}
    routes_by_profile: dict[str, list[dict[str, object]]] = {}

    for profile in profiles:
        score_map = evaluate_dataset_segments(dataset, profile)
        assessments_by_profile[profile.id] = score_map

        profile_routes: list[dict[str, object]] = []
        for s_node, e_node, label in od_pairs:
            route_res: RouteResult = plan_route(
                dataset,
                start_node=s_node,
                end_node=e_node,
                profile=profile,
                mode=mode,
                assessments=score_map,
            )
            profile_routes.append({"scenario": label, "result": route_res})
        routes_by_profile[profile.id] = profile_routes

    return {
        "dataset": dataset,
        "profiles": profiles,
        "mode": mode,
        "assessments": assessments_by_profile,
        "routes": routes_by_profile,
    }


def format_text_report(payload: dict) -> str:
    """Format offline CLI output with provenance, evidence, and scope disclaimers."""
    dataset: PedestrianNetworkDataset = payload["dataset"]
    profiles: list[RobotProfile] = payload["profiles"]
    mode: RouteMode = payload["mode"]
    assessments: dict[str, dict[str, ScoreResult]] = payload["assessments"]
    routes: dict[str, list[dict[str, object]]] = payload["routes"]

    lines: list[str] = []
    lines.append("=" * 78)
    lines.append("RobotReady Offline Decision-Support Demo (Milestone M1)")
    lines.append("=" * 78)
    lines.append(
        f"Dataset     : {dataset.name} [{dataset.dataset_id}] "
        f"(mode={dataset.dataset_mode.value}, is_synthetic={dataset.is_synthetic})"
    )
    lines.append(f"Attribution : {dataset.attribution}")
    lines.append(f"License     : {dataset.license_id}")
    lines.append(
        f"Graph       : {len(dataset.nodes)} nodes, {len(dataset.segments)} segments, "
        f"{len(dataset.evidence)} evidence records"
    )
    lines.append(f"Rule Version: {RULE_VERSION} | Routing Mode: {mode.value}")
    lines.append(
        "DISCLAIMER  : All profiles are HYPOTHETICAL demo specs and data are SYNTHETIC. "
        "Outputs are modelled only — NOT deployment-ready, legal approval, or safety guarantee."
    )

    seg_by_id = {seg.id: seg for seg in dataset.segments}
    for profile in profiles:
        lines.append("")
        lines.append("-" * 78)
        lines.append(
            f"Profile: {profile.id} ({profile.name}) [{profile.source_type.value}]"
        )
        lines.append(
            f"  Limits: width={profile.width_m:.2f}m (+2*{profile.clearance_margin_m:.2f}m => "
            f"{profile.required_clear_width_m:.2f}m clear), max_slope={profile.max_abs_slope_pct:.1f}%, "
            f"max_step={profile.max_step_m:.3f}m, require_network={profile.require_network}"
            + (
                f" (min={profile.minimum_network_rating:.0f})"
                if profile.require_network and profile.minimum_network_rating is not None
                else ""
            )
        )
        lines.append("  Segment Assessments:")
        score_map = assessments[profile.id]
        for seg in dataset.segments:
            res = score_map[seg.id]
            score_txt = f"{res.score_0_100:.1f}" if res.score_0_100 is not None else "null"
            ev_refs = ",".join(seg.evidence_refs)
            src_txt = ",".join(st.value for st in res.source_types)
            unc_flag = "uncertain" if res.uncertainty_exposed else "certain"
            lines.append(
                f"    - {seg.id} ({seg.from_node}->{seg.to_node}, {seg.length_m:.0f}m"
                f"{', directed' if seg.directed else ''}): "
                f"status={res.status.value:10s} score={score_txt:>5s} "
                f"cov={res.coverage_0_1:.2f} ({unc_flag}) src=[{src_txt}] ev=[{ev_refs}]"
            )
            hard_issues = [
                iss
                for iss in res.issues
                if iss.is_hard_check and iss.status.value != "compatible"
            ]
            for iss in hard_issues:
                extra = f" [{iss.uncertainty_note}]" if iss.uncertainty_note else ""
                lines.append(f"        * [{iss.status.value}] {iss.criterion}: {iss.reason}{extra}")

        lines.append("  Modelled Route Scenarios:")
        for item in routes[profile.id]:
            scenario = item["scenario"]
            route_res: RouteResult = item["result"]  # type: ignore[assignment]
            lines.append(
                f"    > {route_res.start_node} -> {route_res.end_node} ({scenario}): "
                f"status={route_res.status.value}"
            )
            if route_res.segment_ids:
                lines.append(
                    f"      segments={route_res.segment_ids} "
                    f"length_m={route_res.length_m:.1f} cost={route_res.cost:.2f}"
                )
            lines.append(f"      explanation: {route_res.explanation}")
            lines.append(
                f"      excluded: blocked={route_res.exclusion_summary.blocked_segment_ids} "
                f"unknown={route_res.exclusion_summary.unknown_segment_ids}"
            )

    lines.append("")
    lines.append("=" * 78)
    return "\n".join(lines)


def format_json_report(payload: dict) -> str:
    """Serialize offline CLI output as deterministic JSON."""
    dataset: PedestrianNetworkDataset = payload["dataset"]
    profiles: list[RobotProfile] = payload["profiles"]
    mode: RouteMode = payload["mode"]
    assessments: dict[str, dict[str, ScoreResult]] = payload["assessments"]
    routes: dict[str, list[dict[str, object]]] = payload["routes"]

    serializable = {
        "dataset": {
            "dataset_id": dataset.dataset_id,
            "name": dataset.name,
            "dataset_mode": dataset.dataset_mode.value,
            "is_synthetic": dataset.is_synthetic,
            "attribution": dataset.attribution,
            "license_id": dataset.license_id,
        },
        "mode": mode.value,
        "rule_version": RULE_VERSION,
        "profiles": [p.model_dump(mode="json") for p in profiles],
        "assessments": {
            pid: {
                sid: res.model_dump(mode="json") for sid, res in score_map.items()
            }
            for pid, score_map in assessments.items()
        },
        "routes": {
            pid: [
                {
                    "scenario": item["scenario"],
                    "result": item["result"].model_dump(mode="json"),  # type: ignore[union-attr]
                }
                for item in route_list
            ]
            for pid, route_list in routes.items()
        },
    }
    return json.dumps(serializable, indent=2)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="robotready.cli",
        description="RobotReady offline deterministic evaluation & routing demo (M1).",
    )
    parser.add_argument(
        "--fixture",
        default=None,
        help=f"Path to PedestrianNetworkDataset JSON (default: {DEFAULT_SYNTHETIC_FIXTURE_PATH})",
    )
    parser.add_argument(
        "--profile",
        default="all",
        help="Robot profile ID ('narrow_robot_v1', 'wider_robot_v1', or 'all').",
    )
    parser.add_argument(
        "--start",
        default=None,
        help="Optional start node ID (when omitted, runs all built-in demo scenarios).",
    )
    parser.add_argument(
        "--end",
        default=None,
        help="Optional end node ID (when omitted, runs all built-in demo scenarios).",
    )
    parser.add_argument(
        "--mode",
        choices=[m.value for m in RouteMode],
        default=RouteMode.STRICT.value,
        help="Routing eligibility mode (default: strict).",
    )
    parser.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
        help="Output format (default: text).",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        payload = run_demo(
            fixture_path=args.fixture,
            profile_arg=args.profile,
            start_node=args.start,
            end_node=args.end,
            mode=RouteMode(args.mode),
        )
    except (FileNotFoundError, KeyError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    if args.format == "json":
        print(format_json_report(payload))
    else:
        print(format_text_report(payload))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
