# ADR-0001: M0 Foundation & Data Contract Enforcement

- **Status:** Accepted (M0)
- **Date:** 2026-12-16

## Decision
1. Implement canonical domain objects (`Evidence`, `Measurement`, `Segment`, `RobotProfile`, `ScoreResult`, `RouteResult`, `PedestrianNetworkDataset`) in Python using Pydantic v2 with `ConfigDict(extra="forbid")`.
2. Enforce strict unknown semantics at schema boundaries: `value=None` iff `status="unknown"`; numeric `0` never represents unknown.
3. Enforce unit consistency per `Segment` attribute (`width_m` and `step_m` in `m`, `slope_pct` in `pct`, ratings in `rating_0_100`) and finite numeric bounds.
4. Require dataset-level referential integrity (unique node/evidence/segment IDs, valid node endpoints, valid evidence references, and no silent mixing of non-synthetic records into synthetic datasets).
5. Isolate hypothetical robot profiles (`narrow_robot_v1`, `wider_robot_v1`) from verified vendor specifications using `source_type="hypothetical"`.

## Consequences
- Invalid fixtures, bad units, and missing provenance fail fast during deserialization.
- Synthetic and future imported geospatial records stay strictly distinguishable.
- Deterministic M1 scoring and routing can rely on validated inputs without defensive schema guesswork.
