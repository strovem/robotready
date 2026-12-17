"""Image-plane coverage of detector boxes, without any ground-plane inference."""
import numpy as np
from pydantic import BaseModel


class BoxCoverage(BaseModel):
    box_index: int
    label: str
    sidewalk: float
    road: float
    steps: float


def axis_overlap(start, end, size):
    edges = np.linspace(0, 1, size + 1)
    return np.maximum(0, np.minimum(end, edges[1:]) - np.maximum(start, edges[:-1]))


def box_coverage(grid, boxes):
    height, width = grid.shape
    rows = []
    for index, box in enumerate(boxes):
        x, y, right, bottom = box.xyxy
        if not (0 <= x < right <= 1 and 0 <= y < bottom <= 1):
            raise ValueError("Expected normalized xyxy")
        weights = np.outer(axis_overlap(y, bottom, height), axis_overlap(x, right, width))
        areas = np.bincount(grid.ravel(), weights=weights.ravel(), minlength=4)
        fractions = areas / areas.sum()
        rows.append(BoxCoverage(box_index=index, label=box.label, sidewalk=fractions[1],
                                road=fractions[2], steps=fractions[3]))
    return rows
