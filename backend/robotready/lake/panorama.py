"""Explicit full-sphere input. Relative yaw 0 faces the centre of the source."""
from functools import lru_cache
from math import radians, tan

import numpy as np
from PIL import Image

SPEC = dict(projection="equirectangular", step=60, fov=80, size=448)


@lru_cache(maxsize=1)
def _rays():
    size = SPEC["size"]
    axis = ((np.arange(size)+0.5)*2/size-1)*tan(radians(SPEC["fov"]/2))
    # Level perspective, camera coordinates right/down/forward.
    return (np.arctan(axis)/(2*np.pi),
            np.arctan2(axis[:, None], np.hypot(1, axis))/np.pi)


def perspectives(image):
    if image.width != 2*image.height or image.mode != "RGB":
        raise ValueError("Expected full 2:1 RGB panorama")
    rgb = np.asarray(image)
    dx, dy = _rays()
    y = np.clip((dy+0.5)*image.height-0.5, 0, image.height-1)
    y0 = np.floor(y).astype(int)
    y1 = np.minimum(y0+1, image.height-1)
    fy = (y-y0)[..., None].astype(np.float32)
    for yaw in range(0, 360, SPEC["step"]):
        x = (dx+0.5+yaw/360)*image.width-0.5
        left = np.floor(x).astype(int)
        fx = (x-left)[:, None].astype(np.float32)
        x0, x1 = left % image.width, (left+1) % image.width
        top = rgb[y0,x0]*(1-fx) + rgb[y0,x1]*fx
        bottom = rgb[y1,x0]*(1-fx) + rgb[y1,x1]*fx
        yield yaw, Image.fromarray(np.rint(top*(1-fy)+bottom*fy).astype(np.uint8))
