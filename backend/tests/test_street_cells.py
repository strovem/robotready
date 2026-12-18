"""Synthetic display cells require neither model weights nor a regional PBF."""
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace as Record

import pytest

builder = run_path(str(Path(__file__).resolve().parents[2] / "scripts/map_streets.py"))


def node(i, lon, **tags):
    return Record(id=i, location=Record(lat=39.78, lon=lon), tags=tags, is_node=lambda: True)


def way(i, ids, **tags):
    return Record(id=i, nodes=[Record(ref=j) for j in ids], tags=tags,
                  is_node=lambda: False, is_way=lambda: True)


def test_missing_refs_and_splits():
    points = [(39.8, 30 + i/10000) for i in range(120)]
    runs = list(builder["runs"]([*points, None, points[0], None, *points[:2]]))
    assert runs == [points[:48], points[47:95], points[94:], points[:2]]
    assert set(builder["cells"]([(39.8, 30.31), (39.8, 30.43)], 20)) == {
        "20-606-796", "20-607-796", "20-608-796"}


def test_display_levels_and_tag_whitelist():
    tiles, counts = builder["extract"]([
        node(1, 30.49, place="suburb", name="Örnek"), node(2, 30.51),
        way(3, [1, 2], highway="primary_link", name="Cadde", phone="private"),
        way(4, [1, 2], highway="residential"),
        way(5, [1, 2], highway="steps"),
        way(6, [1, 2], waterway="river"),
        way(7, [1, 2], highway="pedestrian", area="yes"),
        way(8, [1, 123, 2], highway="road"),
    ])
    assert counts == {0: 1, 1: 1, 2: 1}
    assert "private" not in str(tiles)
    for scale, levels in [(2, {0, 3}), (8, {0, 1, 3, 4}), (20, {0, 1, 2, 3, 4})]:
        assert {level for key, values in tiles.items() if key.startswith(str(scale) + "-")
                for _, level, _, _ in values} == levels
    with pytest.raises(ValueError):
        builder["extract"]([node(1, -45)])
