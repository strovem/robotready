"""Tests for the synthetic pedestrian network fixture and NetworkX graph builder."""

from __future__ import annotations

import json
from pathlib import Path

import networkx as nx

from robotready.models import (
    DatasetMode,
    EvidenceStatus,
    PedestrianNetworkDataset,
    SourceType,
)
from robotready.providers.geo.synthetic import (
    DEFAULT_SYNTHETIC_FIXTURE_PATH,
    build_networkx_graph,
    load_synthetic_dataset,
)


def test_synthetic_fixture_loads_and_preserves_provenance() -> None:
    assert DEFAULT_SYNTHETIC_FIXTURE_PATH.exists()

    dataset = load_synthetic_dataset()
    assert dataset.dataset_mode == DatasetMode.SYNTHETIC
    assert dataset.is_synthetic is True
    assert len(dataset.segments) >= 8
    assert len(dataset.segments) == 11
    assert len(dataset.nodes) == 10

    assert all(ev.source_type == SourceType.SYNTHETIC for ev in dataset.evidence)
    assert all(seg.source_type == SourceType.SYNTHETIC for seg in dataset.segments)


def test_synthetic_fixture_contains_alternative_blocked_unknown_and_island_cases() -> None:
    dataset = load_synthetic_dataset()
    segments_by_id = {seg.id: seg for seg in dataset.segments}

    # Hard-blocked segment S09
    blocked = segments_by_id["S09"]
    assert blocked.pedestrian_allowed is False
    assert blocked.hard_blocked_obstruction is True
    assert blocked.obstacle_rating_0_100 is not None
    assert blocked.obstacle_rating_0_100.value == 0.0

    # Explicitly unknown and uncertain margin segment S10
    unknown_seg = segments_by_id["S10"]
    assert unknown_seg.pedestrian_allowed is None
    assert unknown_seg.hard_blocked_obstruction is None
    assert unknown_seg.width_m is not None
    assert unknown_seg.width_m.value is None
    assert unknown_seg.width_m.status == EvidenceStatus.UNKNOWN
    assert unknown_seg.slope_pct is None
    assert unknown_seg.step_m is not None
    assert unknown_seg.step_m.uncertainty_interval == (0.02, 0.036)

    # Disconnected island segment S11
    island = segments_by_id["S11"]
    assert island.from_node == "N_ISLAND_1"
    assert island.to_node == "N_ISLAND_2"

    # Graph connectivity & directedness checks
    graph = build_networkx_graph(dataset)
    assert graph.graph["is_synthetic"] is True
    assert graph.number_of_nodes() == 10

    # Undirected S01 creates forward & reverse edges; directed S05 creates only forward edge
    assert graph.has_edge("N_HUB", "N_WEST_1")
    assert graph.has_edge("N_WEST_1", "N_HUB")
    assert graph.has_edge("N_CENTER", "N_DEST_A")
    assert not graph.has_edge("N_DEST_A", "N_CENTER")

    # Multiple simple paths exist from N_HUB to N_DEST_A
    simple_paths = list(nx.all_simple_paths(graph, source="N_HUB", target="N_DEST_A"))
    assert len(simple_paths) >= 2

    # Disconnected island has no path from hub
    assert not nx.has_path(graph, source="N_HUB", target="N_ISLAND_1")
    assert not nx.has_path(graph, source="N_HUB", target="N_ISLAND_2")


def test_synthetic_fixture_round_trip_preserves_null_unknowns() -> None:
    dataset = load_synthetic_dataset()
    serialized = dataset.model_dump_json()
    restored = PedestrianNetworkDataset.model_validate_json(serialized)

    assert restored == dataset
    restored_s10 = next(s for s in restored.segments if s.id == "S10")
    assert restored_s10.width_m is not None
    assert restored_s10.width_m.value is None
    assert restored_s10.width_m.status == EvidenceStatus.UNKNOWN
    assert restored_s10.slope_pct is None
    assert restored_s10.crossing_rating_0_100 is None
    assert restored_s10.network_rating_0_100 is None


def test_data_manifest_records_synthetic_separation_and_provenance() -> None:
    manifest_path = (
        Path(DEFAULT_SYNTHETIC_FIXTURE_PATH).parents[2]
        / "data"
        / "manifests"
        / "data_manifest.json"
    )
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    by_id = {d["dataset_id"]: d for d in manifest["datasets"]}
    assert "synthetic_urban_grid_v0_1" in by_id
    syn = by_id["synthetic_urban_grid_v0_1"]
    assert syn["is_synthetic"] is True
    assert syn["dataset_mode"] == "synthetic"
    assert syn["license_id"] == "CC0-1.0-SYNTHETIC"
    if manifest.get("real_data_imported"):
        osm = by_id["osm_sultanahmet_pedestrian_v1"]
        assert osm["is_synthetic"] is False
        assert osm["license_id"] == "ODbL-1.0"

