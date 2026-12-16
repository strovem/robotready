"""Synthetic pedestrian network fixture loader and NetworkX graph builder.

This module handles explicitly synthetic datasets only. Real geospatial imports
(GeoJSON/OSM) are deferred to Milestone M2 and must never be conflated with
synthetic test fixtures.
"""

from __future__ import annotations

from pathlib import Path

import networkx as nx

from robotready.models import PedestrianNetworkDataset

REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_SYNTHETIC_FIXTURE_PATH = (
    REPO_ROOT / "data" / "synthetic" / "synthetic_pedestrian_network.json"
)


def load_synthetic_dataset(
    path: Path | str | None = None,
) -> PedestrianNetworkDataset:
    """Load and validate an explicitly synthetic pedestrian network dataset."""
    fixture_path = Path(path) if path is not None else DEFAULT_SYNTHETIC_FIXTURE_PATH
    raw_json = fixture_path.read_text(encoding="utf-8")
    dataset = PedestrianNetworkDataset.model_validate_json(raw_json)
    if not dataset.is_synthetic:
        raise ValueError(
            f"Fixture at '{fixture_path}' is not explicitly labeled synthetic"
        )
    return dataset


def build_networkx_graph(dataset: PedestrianNetworkDataset) -> nx.MultiDiGraph:
    """Build a NetworkX MultiDiGraph preserving directionality and provenance.

    Undirected segments (directed=False) are added in both traversal directions
    with `traversal_direction` metadata so later routing respects explicit
    directedness without mutating original Segment models.
    """
    graph = nx.MultiDiGraph(
        dataset_id=dataset.dataset_id,
        dataset_mode=dataset.dataset_mode.value,
        is_synthetic=dataset.is_synthetic,
        attribution=dataset.attribution,
        license_id=dataset.license_id,
    )

    for node in dataset.nodes:
        graph.add_node(
            node.id,
            coordinates=node.coordinates,
            label=node.label,
        )

    for segment in dataset.segments:
        edge_attrs = {
            "segment_id": segment.id,
            "length_m": segment.length_m,
            "directed": segment.directed,
            "direction_uncertain": segment.direction_uncertain,
            "source_type": segment.source_type.value,
            "is_synthetic": dataset.is_synthetic,
            "segment": segment,
        }
        graph.add_edge(
            segment.from_node,
            segment.to_node,
            key=segment.id,
            traversal_direction="forward",
            **edge_attrs,
        )
        if not segment.directed:
            graph.add_edge(
                segment.to_node,
                segment.from_node,
                key=f"{segment.id}__reverse",
                traversal_direction="reverse",
                **edge_attrs,
            )

    return graph
