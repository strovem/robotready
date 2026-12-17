"""Recompute non-metric model summaries on pinned, licensed Commons thumbnails."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from robotready.providers.geo.area import AreaIndex
from robotready.providers.geo.atlas import load_city, ROOT
from robotready.providers.geo.photo import nearby
from robotready.providers.vision.detector import Detector


def build(directory):
    index = AreaIndex(load_city('osm_city_eskisehir'))
    detector = Detector()
    rows = json.loads((ROOT.parents[1]/'manifests/eskisehir_photos.json').read_text(encoding='utf8'))
    for row in rows:
        raw = (directory/f"{row['page']}.jpg").read_bytes()
        if sha256(raw).hexdigest() != row['sha256']:
            raise ValueError(f"Unexpected thumbnail for {row['page']}")
        result = detector.analyze_image_bytes(raw, source_reference=row['url'], license_id=row['license'])
        if result.is_mock:
            raise ValueError('Real detector required')
        row['nearby'] = nearby(index, row['lon'], row['lat'])
        row['vision'] = dict(model=result.model_id, revision=result.model_revision,
                             timestamp=result.inferred_at.isoformat(), license=result.weight_license,
                             uncertainty=result.uncertainty_note,
                             objects=[dict(label=b.label, score=round(b.score, 4)) for b in result.boxes])
        print(row['page'], row['nearby']['count'], len(result.boxes))
    (ROOT/'osm_city_eskisehir.photos.json').write_text(
        json.dumps(rows, ensure_ascii=False, indent=2)+'\n', encoding='utf8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    build(parser.parse_args().directory)
