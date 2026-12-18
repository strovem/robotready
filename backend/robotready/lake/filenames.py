"""Read coordinate pairs from basenames only. No geocoder or pixel access."""
import re
from collections import Counter

from .pose import Pose

# Require decimal degrees. Dates and integer sequence IDs are not coordinates.
_VALUE = re.compile(r"(?<![\d.])\d{2}[.,]\d{4,15}(?![\d.])")
_SEPARATOR = re.compile(r"[ _;,()\[\]]+(?:(?:lat(?:itude)?|lon(?:gitude)?|lng|enlem|boylam)[ _=]*)?", re.I)
_LABEL = re.compile(r"(lat(?:itude)?|lon(?:gitude)?|lng|enlem|boylam)[ _=]*$", re.I)
ORDERS = ("lat-lon", "lon-lat")


def axis(prefix):
    match = _LABEL.search(prefix)
    if match:
        return "lat" if match[1].lower().startswith(("lat", "enlem")) else "lon"
    return None


def parse(stem, order=None):
    """Return a pose only for one unambiguous decimal pair within Türkiye's envelope."""
    if order is not None and order not in ORDERS:
        raise ValueError("Invalid filename order")
    tokens = list(_VALUE.finditer(stem))
    if len(tokens) != 2:
        return None, "multiple_values" if len(tokens) > 2 else "unrecognized"
    a, b = tokens
    if not _SEPARATOR.fullmatch(stem[a.end():b.start()]) or any(
            t.start() and stem[t.start()-1] in "-−" for t in tokens):
        return None, "unrecognized"
    if re.match(r"[eE][+-]?\d|[SWsw](?:\W|_|$)", stem[b.end():]):
        return None, "unrecognized"
    first, second = (float(t[0].replace(",", ".")) for t in tokens)
    labels = axis(stem[:a.start()]), axis(stem[:b.start()])
    options = {}
    for candidate in ORDERS:
        lat, lon = (first, second) if candidate == "lat-lon" else (second, first)
        if not (35 <= lat <= 43 and 25 <= lon <= 46):
            continue
        if all(k is None or k == expected for k, expected in zip(labels, candidate.split("-"))):
            options[candidate] = Pose(lat=lat, lon=lon)
    if not options:
        return None, "outside_or_inconsistent"
    if order is not None:
        return (options[order], order) if order in options else (None, "order_mismatch")
    if len(options) != 1:
        return None, "ambiguous_order"
    selected = next(iter(options))
    return options[selected], selected


def report(paths, packs, limit, order=None):
    """Aggregate only. No filename list or positions retained."""
    counts, regions = Counter(), Counter()
    for path in paths:
        if counts["images"] == limit:
            counts["more_files"] = 1
            break
        counts["images"] += 1
        pose, reason = parse(path.stem, order)
        counts[reason] += 1
        if pose is None:
            continue
        counts["parsed"] += 1
        covered = False
        for key, pack in packs.items():
            w, s, e, n = pack["bbox"]
            if w <= pose.lon <= e and s <= pose.lat <= n:
                regions[key] += 1
                covered = True
        if not covered:
            counts["outside_packs"] += 1
    return dict(counts=dict(counts), inside_packs=dict(regions), pixels_read=False)
