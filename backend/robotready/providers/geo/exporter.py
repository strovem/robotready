"""GIS (WGS84 GeoJSON) and Markdown engineering audit report exporters (M7).

Transforms deterministic RobotReady domain models, segment suitability scores,
and modelled routes into standard WGS84 GeoJSON FeatureCollections and
self-contained Markdown engineering audit reports while preserving provenance,
uncertainty, synthetic/real boundaries, and null unknown semantics.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from robotready.core.profiles import get_default_profiles
from robotready.core.route import evaluate_dataset_segments
from robotready.core.score import MIN_SCORE_COVERAGE, RULE_VERSION
from robotready.models import (
    AssessmentStatus,
    DatasetMode,
    EvidenceStatus,
    Measurement,
    PedestrianNetworkDataset,
    ProfileSourceType,
    RobotProfile,
    RouteMode,
    RouteResult,
    RouteStatus,
    ScoreResult,
    Segment,
    SourceType,
)

__all__ = [
    "export_assessed_geojson",
    "generate_markdown_audit_report",
]


def _build_disclaimer(
    dataset: PedestrianNetworkDataset,
    profiles: Sequence[RobotProfile],
    route: RouteResult | None = None,
) -> str:
    """Build an explicit provenance and non-operational safety disclaimer."""
    parts: list[str] = []

    has_synthetic_segment = any(
        seg.source_type == SourceType.SYNTHETIC for seg in dataset.segments
    )
    if dataset.is_synthetic:
        parts.append(
            "SYNTHETIC TEST DATASET: geometry and evidence are synthetic (non-real) for software verification only."
        )
    elif dataset.dataset_mode == DatasetMode.MIXED or has_synthetic_segment:
        parts.append(
            "MIXED PROVENANCE DATASET: synthetic and non-synthetic records coexist and remain visibly tagged per record; never combine synthetic fixtures into verified field evidence."
        )
    else:
        parts.append(
            "IMPORTED DATASET: unmapped or missing physical attributes remain null (unknown) and are never assumed passable; offline/tag data is not field validation."
        )

    if any(p.source_type == ProfileSourceType.HYPOTHETICAL for p in profiles):
        parts.append(
            "Robot profile limits are HYPOTHETICAL demonstration parameters, not verified manufacturer specifications."
        )

    if route is not None and route.mode == RouteMode.EXPLORATION_UNVERIFIED:
        parts.append(
            "EXPLORATION MODE ROUTE: selected path may include unverified/unknown segments and is NOT verified for passage."
        )

    parts.append(
        "Modelled decision-support output only; NOT deployment-ready, NOT a legal or regulatory approval, and NOT a physical safety guarantee. Human pedestrian access takes priority."
    )
    return " ".join(parts)


def _collect_segment_evidence_refs(segment: Segment) -> list[str]:
    """Return ordered unique evidence IDs referenced by the segment and its measurements."""
    refs = list(segment.evidence_refs)
    for ev_id in sorted(segment.all_measurement_evidence_ids()):
        if ev_id not in refs:
            refs.append(ev_id)
    return refs


def _serialize_issues(score_result: ScoreResult) -> list[dict[str, Any]]:
    """Serialize CriterionIssue records into plain JSON-compatible dicts."""
    return [issue.model_dump(mode="json") for issue in score_result.issues]


def _validate_route_against_dataset(
    dataset: PedestrianNetworkDataset,
    route: RouteResult,
) -> set[str]:
    """Validate route segment references against dataset and return selected segment IDs."""
    if route.status != RouteStatus.FOUND:
        return set()
    dataset_seg_ids = {seg.id for seg in dataset.segments}
    selected_ids = set(route.segment_ids)
    unknown_route_segs = selected_ids - dataset_seg_ids
    if unknown_route_segs:
        raise ValueError(
            f"Route references segment IDs not present in dataset '{dataset.dataset_id}': "
            f"{sorted(unknown_route_segs)}"
        )
    return selected_ids


def export_assessed_geojson(
    dataset: PedestrianNetworkDataset,
    profile: RobotProfile,
    route: RouteResult | None = None,
) -> dict[str, Any]:
    """Export dataset segments evaluated against a profile as WGS84 GeoJSON."""
    selected_route_ids: set[str] = set()
    if route is not None:
        if route.profile_id != profile.id:
            raise ValueError(
                f"Route profile_id '{route.profile_id}' does not match export profile '{profile.id}'"
            )
        selected_route_ids = _validate_route_against_dataset(dataset, route)

    assessments = evaluate_dataset_segments(dataset, profile)
    features: list[dict[str, Any]] = []

    for segment in dataset.segments:
        score_res = assessments[segment.id]
        # Enforce DATA_CONTRACT rule: score_0_100 must remain None/null when coverage < 0.60
        score_value: float | None = (
            None
            if score_res.coverage_0_1 < MIN_SCORE_COVERAGE
            else score_res.score_0_100
        )
        seg_is_synthetic = (
            dataset.is_synthetic or segment.source_type == SourceType.SYNTHETIC
        )

        features.append(
            {
                "type": "Feature",
                "id": segment.id,
                "geometry": segment.geometry.model_dump(mode="json"),
                "properties": {
                    "segment_id": segment.id,
                    "name": segment.name,
                    "from_node": segment.from_node,
                    "to_node": segment.to_node,
                    "length_m": segment.length_m,
                    "directed": segment.directed,
                    "source_type": segment.source_type.value,
                    "is_synthetic": seg_is_synthetic,
                    "status": score_res.status.value,
                    "score_0_100": score_value,
                    "coverage_0_1": score_res.coverage_0_1,
                    "hard_checks_complete": score_res.hard_checks_complete,
                    "uncertainty_exposed": score_res.uncertainty_exposed,
                    "in_selected_route": bool(segment.id in selected_route_ids),
                    "evidence_refs": _collect_segment_evidence_refs(segment),
                    "issues": _serialize_issues(score_res),
                },
            }
        )

    return {
        "type": "FeatureCollection",
        "dataset_id": dataset.dataset_id,
        "dataset_mode": dataset.dataset_mode.value,
        "is_synthetic": dataset.is_synthetic,
        "attribution": dataset.attribution,
        "license_id": dataset.license_id,
        "profile_id": profile.id,
        "rule_version": RULE_VERSION,
        "disclaimer": _build_disclaimer(dataset, [profile], route=route),
        "features": features,
    }


def _md_escape(text: str) -> str:
    """Escape pipes and collapse newlines so Markdown table cells stay intact."""
    return text.replace("\r\n", " ").replace("\n", " ").replace("|", "\\|").strip()


def _fmt_opt_float(
    value: float | None,
    *,
    decimals: int = 2,
    suffix: str = "",
) -> str:
    """Format an optional float preserving None as 'null' (never zero)."""
    if value is None:
        return "null"
    return f"{value:.{decimals}f}{suffix}"


def _fmt_opt_bool(value: bool | None) -> str:
    """Format an optional bool preserving None as 'null'."""
    if value is None:
        return "null"
    return "true" if value else "false"


def _fmt_opt_str(value: str | None) -> str:
    """Format an optional string preserving None/blank as 'null'."""
    if value is None or not value.strip():
        return "null"
    return _md_escape(value)


def _fmt_measurement(measurement: Measurement | None, *, decimals: int = 2) -> str:
    """Format a Measurement with interval/status while preserving unknown as 'null'."""
    if measurement is None or measurement.value is None:
        return "null"
    text = f"{measurement.value:.{decimals}f}"
    if measurement.uncertainty_interval is not None:
        low, high = measurement.uncertainty_interval
        text += f" [{low:.{decimals}f}, {high:.{decimals}f}]"
    if measurement.status == EvidenceStatus.ESTIMATED:
        text += " (est)"
    return text


def _summarize_issues_markdown(score_result: ScoreResult) -> str:
    """Format CriterionIssue items concisely for a Markdown table cell."""
    if not score_result.issues:
        return "none"
    parts: list[str] = []
    for iss in score_result.issues:
        kind = "hard" if iss.is_hard_check else "soft"
        entry = f"[{iss.status.value}:{kind}] {iss.criterion}: {iss.reason}"
        if iss.uncertainty_note:
            entry += f" ({iss.uncertainty_note})"
        parts.append(entry)
    return _md_escape("; ".join(parts))


def generate_markdown_audit_report(
    dataset: PedestrianNetworkDataset,
    profiles: list[RobotProfile] | None = None,
    route: RouteResult | None = None,
) -> str:
    """Generate a self-contained Markdown engineering audit report."""
    active_profiles = (
        get_default_profiles() if profiles is None else list(profiles)
    )
    if not active_profiles:
        raise ValueError("profiles must not be empty when provided")

    if route is not None:
        _validate_route_against_dataset(dataset, route)

    disclaimer = _build_disclaimer(dataset, active_profiles, route=route)
    total_length_m = sum(seg.length_m for seg in dataset.segments)
    synthetic_label = (
        "`true` (SYNTHETIC — non-real test fixture)"
        if dataset.is_synthetic
        else "`false` (NON-SYNTHETIC)"
    )

    lines: list[str] = [
        "# RobotReady Engineering Audit Report",
        "",
        f"> **SCOPE & SAFETY DISCLAIMER:** {disclaimer}",
        "",
        "## 1. Dataset Provenance & Network Inventory",
        "",
        f"- **Dataset ID:** `{dataset.dataset_id}`",
        f"- **Name:** {_md_escape(dataset.name)}",
        f"- **Description:** {_md_escape(dataset.description)}",
        f"- **Dataset Mode:** `{dataset.dataset_mode.value}`",
        f"- **Synthetic (`is_synthetic`):** {synthetic_label}",
        f"- **License ID:** `{dataset.license_id}`",
        f"- **Attribution:** {_md_escape(dataset.attribution)}",
        f"- **Created At:** `{dataset.created_at.isoformat()}`",
        f"- **Rule Version:** `{RULE_VERSION}`",
        (
            f"- **Graph Totals:** {len(dataset.nodes)} nodes, "
            f"{len(dataset.segments)} segments ({total_length_m:.1f} m total), "
            f"{len(dataset.evidence)} evidence record(s)"
        ),
        "",
        "### Evidence Registry",
        "",
        "| Evidence ID | Source Type | Status | License ID | Method | Confidence | Observed At | Notes |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]

    for ev in dataset.evidence:
        obs_str = (
            f"`{ev.observed_at.isoformat()}`" if ev.observed_at is not None else "null"
        )
        lines.append(
            "| "
            + " | ".join(
                [
                    f"`{ev.id}`",
                    f"`{ev.source_type.value}`",
                    f"`{ev.status.value}`",
                    f"`{_md_escape(ev.license_id)}`",
                    _md_escape(ev.method),
                    _fmt_opt_float(ev.confidence, decimals=2),
                    obs_str,
                    _fmt_opt_str(ev.notes),
                ]
            )
            + " |"
        )

    lines.extend(
        [
            "",
            "### Segment Physical Inputs (Unknowns Preserved as `null`)",
            "",
            "| Segment ID | Name | From -> To | Length (m) | Directed | Pedestrian Allowed | Hard Obstruction | Surface | Width (m) | Slope (%) | Step (m) | Source | Synthetic |",
            "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
        ]
    )

    for seg in dataset.segments:
        seg_is_syn = dataset.is_synthetic or seg.source_type == SourceType.SYNTHETIC
        lines.append(
            "| "
            + " | ".join(
                [
                    f"`{seg.id}`",
                    _fmt_opt_str(seg.name),
                    f"`{seg.from_node}` -> `{seg.to_node}`",
                    f"{seg.length_m:.1f}",
                    _fmt_opt_bool(seg.directed),
                    _fmt_opt_bool(seg.pedestrian_allowed),
                    _fmt_opt_bool(seg.hard_blocked_obstruction),
                    _fmt_opt_str(seg.surface_type),
                    _fmt_measurement(seg.width_m, decimals=2),
                    _fmt_measurement(seg.slope_pct, decimals=1),
                    _fmt_measurement(seg.step_m, decimals=3),
                    f"`{seg.source_type.value}`",
                    _fmt_opt_bool(seg_is_syn),
                ]
            )
            + " |"
        )

    lines.extend(
        [
            "",
            "## 2. Robot Profile Limits",
            "",
            "> Profiles labeled `hypothetical` are demonstration parameters only and are not verified manufacturer specifications.",
            "",
            "| Profile ID | Name | Source Type | Width (m) | Clearance/Side (m) | Required Clear Width (m) | Max Slope (%) | Max Step (m) | Require Network | Min Network Rating | Min Surface Rating | Incompatible Surfaces | Provenance |",
            "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
        ]
    )

    for profile in active_profiles:
        incompat = (
            ", ".join(profile.incompatible_surfaces)
            if profile.incompatible_surfaces
            else "none"
        )
        lines.append(
            "| "
            + " | ".join(
                [
                    f"`{profile.id}`",
                    _md_escape(profile.name),
                    f"`{profile.source_type.value}`",
                    f"{profile.width_m:.2f}",
                    f"{profile.clearance_margin_m:.2f}",
                    f"{profile.required_clear_width_m:.2f}",
                    f"{profile.max_abs_slope_pct:.1f}",
                    f"{profile.max_step_m:.3f}",
                    _fmt_opt_bool(profile.require_network),
                    _fmt_opt_float(profile.minimum_network_rating, decimals=1),
                    f"{profile.minimum_surface_rating:.1f}",
                    _md_escape(incompat),
                    _md_escape(profile.provenance),
                ]
            )
            + " |"
        )

    evaluations_by_profile: dict[str, dict[str, ScoreResult]] = {
        profile.id: evaluate_dataset_segments(dataset, profile)
        for profile in active_profiles
    }

    lines.extend(
        [
            "",
            "## 3. Per-Profile Readiness Summary & Segment Assessments",
            "",
            "| Profile ID | Source Type | Total Segments | Compatible | Blocked | Unknown | Compatible Length (m) | Null-Score Segments (<0.60 cov) | Uncertain Segments | Mean Score (Scored Only) | Mean Coverage (0-1) |",
            "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
        ]
    )

    summary_stats: dict[str, dict[str, Any]] = {}
    for profile in active_profiles:
        score_map = evaluations_by_profile[profile.id]
        compatible_segs = [
            s for s in dataset.segments if score_map[s.id].status == AssessmentStatus.COMPATIBLE
        ]
        blocked_segs = [
            s for s in dataset.segments if score_map[s.id].status == AssessmentStatus.BLOCKED
        ]
        unknown_segs = [
            s for s in dataset.segments if score_map[s.id].status == AssessmentStatus.UNKNOWN
        ]
        null_score_count = sum(
            1
            for s in dataset.segments
            if score_map[s.id].coverage_0_1 < MIN_SCORE_COVERAGE
            or score_map[s.id].score_0_100 is None
        )
        uncertain_count = sum(
            1 for s in dataset.segments if score_map[s.id].uncertainty_exposed
        )
        scored_vals = [
            score_map[s.id].score_0_100
            for s in dataset.segments
            if score_map[s.id].coverage_0_1 >= MIN_SCORE_COVERAGE
            and score_map[s.id].score_0_100 is not None
        ]
        mean_score: float | None = (
            round(sum(scored_vals) / len(scored_vals), 2) if scored_vals else None
        )
        mean_cov = round(
            sum(score_map[s.id].coverage_0_1 for s in dataset.segments)
            / len(dataset.segments),
            4,
        )
        compat_len = round(sum(s.length_m for s in compatible_segs), 1)
        blocked_len = round(sum(s.length_m for s in blocked_segs), 1)
        unknown_len = round(sum(s.length_m for s in unknown_segs), 1)

        summary_stats[profile.id] = {
            "compatible_count": len(compatible_segs),
            "blocked_count": len(blocked_segs),
            "unknown_count": len(unknown_segs),
            "compatible_length_m": compat_len,
            "blocked_length_m": blocked_len,
            "unknown_length_m": unknown_len,
            "null_score_count": null_score_count,
            "uncertain_count": uncertain_count,
            "mean_score": mean_score,
            "mean_coverage": mean_cov,
        }

        lines.append(
            "| "
            + " | ".join(
                [
                    f"`{profile.id}`",
                    f"`{profile.source_type.value}`",
                    str(len(dataset.segments)),
                    str(len(compatible_segs)),
                    str(len(blocked_segs)),
                    str(len(unknown_segs)),
                    f"{compat_len:.1f}",
                    str(null_score_count),
                    str(uncertain_count),
                    _fmt_opt_float(mean_score, decimals=2),
                    f"{mean_cov:.2f}",
                ]
            )
            + " |"
        )

    for profile in active_profiles:
        score_map = evaluations_by_profile[profile.id]
        stats = summary_stats[profile.id]
        lines.extend(
            [
                "",
                f"### Profile: `{profile.id}` — {_md_escape(profile.name)} (`{profile.source_type.value}`)",
                "",
                (
                    f"- **Readiness Counts:** "
                    f"`compatible={stats['compatible_count']}` ({stats['compatible_length_m']:.1f} m), "
                    f"`blocked={stats['blocked_count']}` ({stats['blocked_length_m']:.1f} m), "
                    f"`unknown={stats['unknown_count']}` ({stats['unknown_length_m']:.1f} m), "
                    f"`null_score={stats['null_score_count']}`, "
                    f"`uncertainty_exposed={stats['uncertain_count']}`"
                ),
                (
                    f"- **Mean Soft Score (scored segments only):** "
                    f"`{_fmt_opt_float(stats['mean_score'], decimals=2)}` | "
                    f"**Mean Coverage:** `{stats['mean_coverage']:.2f}`"
                ),
                "",
                "| Segment ID | Name | From -> To | Length (m) | Directed | Source | Synthetic | Status | Score (0-100) | Coverage (0-1) | Hard Checks Complete | Uncertainty Exposed | Evidence Refs | Issues / Reasons |",
                "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
            ]
        )

        for seg in dataset.segments:
            res = score_map[seg.id]
            score_val = (
                None
                if res.coverage_0_1 < MIN_SCORE_COVERAGE
                else res.score_0_100
            )
            seg_is_syn = (
                dataset.is_synthetic or seg.source_type == SourceType.SYNTHETIC
            )
            ev_refs_str = ", ".join(_collect_segment_evidence_refs(seg))
            lines.append(
                "| "
                + " | ".join(
                    [
                        f"`{seg.id}`",
                        _fmt_opt_str(seg.name),
                        f"`{seg.from_node}` -> `{seg.to_node}`",
                        f"{seg.length_m:.1f}",
                        _fmt_opt_bool(seg.directed),
                        f"`{seg.source_type.value}`",
                        _fmt_opt_bool(seg_is_syn),
                        f"`{res.status.value}`",
                        _fmt_opt_float(score_val, decimals=2),
                        f"{res.coverage_0_1:.2f}",
                        _fmt_opt_bool(res.hard_checks_complete),
                        _fmt_opt_bool(res.uncertainty_exposed),
                        _md_escape(ev_refs_str),
                        _summarize_issues_markdown(res),
                    ]
                )
                + " |"
            )

    next_section = 4
    if route is not None:
        seg_path_str = (
            ", ".join(f"`{sid}`" for sid in route.segment_ids)
            if route.segment_ids
            else "none"
        )
        blocked_excl = (
            ", ".join(f"`{sid}`" for sid in route.exclusion_summary.blocked_segment_ids)
            if route.exclusion_summary.blocked_segment_ids
            else "none"
        )
        unknown_excl = (
            ", ".join(f"`{sid}`" for sid in route.exclusion_summary.unknown_segment_ids)
            if route.exclusion_summary.unknown_segment_ids
            else "none"
        )
        lines.extend(
            [
                "",
                f"## {next_section}. Modelled Route Summary",
                "",
                f"- **Origin -> Destination:** `{route.start_node}` -> `{route.end_node}`",
                f"- **Profile ID:** `{route.profile_id}`",
                f"- **Routing Mode:** `{route.mode.value}`",
                f"- **Status:** `{route.status.value}`",
                f"- **Selected Segments ({len(route.segment_ids)}):** {seg_path_str}",
                f"- **Total Length (m):** `{_fmt_opt_float(route.length_m, decimals=1)}`",
                f"- **Modelled Cost:** `{_fmt_opt_float(route.cost, decimals=2)}`",
                f"- **Rule Version:** `{route.rule_version}`",
                f"- **Explanation:** {_fmt_opt_str(route.explanation)}",
                f"- **Excluded Blocked Segments:** {blocked_excl}",
                f"- **Excluded Unknown / Null-Score Segments:** {unknown_excl}",
                f"- **Route Scope Disclaimer:** {_md_escape(route.scope_disclaimer)}",
            ]
        )
        if route.warnings:
            lines.extend(["", "### Route Warnings", ""])
            for warning in route.warnings:
                lines.append(f"- {_md_escape(warning)}")
        if route.exclusion_summary.reasons_by_segment:
            lines.extend(["", "### Excluded Segment Reasons", ""])
            for seg_id, reason in route.exclusion_summary.reasons_by_segment.items():
                lines.append(f"- `{seg_id}`: {_md_escape(reason)}")
        next_section += 1

    lines.extend(
        [
            "",
            f"## {next_section}. Non-Operational & Safety Disclaimer",
            "",
            "- All assessments and routes in this document are **modelled engineering decision-support outputs** under deterministic rule version "
            f"`{RULE_VERSION}`.",
            "- Outputs are **NOT** deployment-ready, **NOT** robot actuation or navigation control commands, **NOT** a legal or municipal approval, and **NOT** a physical safety guarantee.",
            "- Human pedestrian access, safety, and right-of-way take priority over autonomous robot operations.",
            "- Missing or uncertain measurements remain explicitly `null` (`unknown`), partial soft scores (`coverage < 0.60`) remain `null`, and no soft score can override a failed or unknown hard constraint.",
            f"- **Provenance Notice:** {disclaimer}",
            "",
        ]
    )

    return "\n".join(lines)
