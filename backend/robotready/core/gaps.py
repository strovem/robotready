"""Diagnose strict connectivity without changing scores or admitting a blocked edge."""
from collections import defaultdict
from collections.abc import Mapping
from heapq import heappop, heappush
from typing import Literal

from pydantic import BaseModel, Field

from robotready.models import PedestrianNetworkDataset, RobotProfile, ScoreResult
from .route import evaluate_dataset_segments
from .score import MIN_SCORE_COVERAGE, RULE_VERSION


class EvidenceGap(BaseModel):
    segment_id: str
    length_m: float
    unresolved_checks: list[str]
    coverage: float
    missing_soft_inputs: list[str]
    evidence_ids: list[str]


class GapReport(BaseModel):
    dataset_id: str
    profile_id: str
    is_synthetic: bool
    attribution: str
    license_id: str
    start_node: str
    end_node: str
    rule_version: str = RULE_VERSION
    minimum_score_coverage: float = MIN_SCORE_COVERAGE
    diagnosis: Literal["strict_connected", "missing_evidence", "blocked", "disconnected"]
    gaps: list[EvidenceGap] = Field(default_factory=list)
    scope: str = ("Evidence planning only. One minimum-gap corridor, excluding blocked links. "
                  "Resolving missing evidence may reveal more barriers. No travel authorization.")


def _checks(score: ScoreResult) -> list[str]:
    checks = {i.criterion for i in score.issues if i.is_hard_check and i.status == "unknown"}
    if score.status == "unknown" and not checks:
        checks.add("unknown_compatibility")
    if score.score_0_100 is None:
        checks.add("score_coverage")
    return sorted(checks)


def diagnose(
    dataset: PedestrianNetworkDataset,
    profile: RobotProfile,
    start: str,
    end: str,
    *,
    assessments: Mapping[str, ScoreResult] | None = None,
) -> GapReport:
    nodes = {n.id for n in dataset.nodes}
    if start == end or not {start, end} <= nodes:
        raise ValueError("Select two different existing nodes")
    context = dict(dataset_id=dataset.dataset_id, profile_id=profile.id, start_node=start,
                   end_node=end, is_synthetic=dataset.is_synthetic, attribution=dataset.attribution,
                   license_id=dataset.license_id)
    edges = defaultdict(list)
    for seg in sorted(dataset.segments, key=lambda s: s.id):
        edges[seg.from_node].append((seg.to_node, seg))
        if not seg.directed:
            edges[seg.to_node].append((seg.from_node, seg))

    # Check directed topology first. A blocked graph is distinct from a missing link.
    seen = {start}
    stack = [start]
    while stack and end not in seen:
        for node, _ in edges[stack.pop()]:
            if node not in seen:
                seen.add(node)
                stack.append(node)
    if end not in seen:
        return GapReport(**context, diagnosis="disconnected")

    scores = dict(assessments) if assessments is not None else evaluate_dataset_segments(dataset, profile)
    checks = {key: _checks(score) for key, score in scores.items()}
    # Nonnegative lexicographic costs avoid arbitrary exchange rates between
    # missing evidence, number of constraints and physical distance.
    best = {start: (0, 0, 0.0)}
    queue = [(best[start], start)]
    parent = {}
    while queue:
        cost, node = heappop(queue)
        if cost != best[node]:
            continue
        if node == end:
            break
        for target, seg in edges[node]:
            if scores[seg.id].status == "blocked":
                continue
            missing = checks[seg.id]
            candidate = (cost[0] + bool(missing), cost[1] + len(missing), cost[2] + seg.length_m)
            if target not in best or candidate < best[target]:
                best[target] = candidate
                parent[target] = (node, seg)
                heappush(queue, (candidate, target))
    if end not in best:
        return GapReport(**context, diagnosis="blocked")
    if best[end][0] == 0:
        return GapReport(**context, diagnosis="strict_connected")

    gaps = []
    node = end
    while node != start:
        node, seg = parent[node]
        if not checks[seg.id]:
            continue
        score = scores[seg.id]
        gaps.append(EvidenceGap(
            segment_id=seg.id, length_m=seg.length_m, unresolved_checks=checks[seg.id],
            coverage=score.coverage_0_1,
            missing_soft_inputs=sorted(k for k,v in score.criterion_scores.items() if v is None),
            evidence_ids=sorted(seg.all_measurement_evidence_ids() | set(seg.evidence_refs)),
        ))
    return GapReport(**context, diagnosis="missing_evidence", gaps=gaps[::-1])
