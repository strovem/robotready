"""Build a Web Mercator overview from Natural Earth 1:10m vectors & 1:50m shaded relief."""
import json
import math
import sys
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from shapely.geometry import shape, box

out = Path(__file__).resolve().parents[1] / 'web/src/atlas'
root = Path(sys.argv[1])
def features(layer):
    return json.loads((root/f'{layer}.geojson').read_text())['features']


def merc(y):
    return math.asinh(math.tan(math.radians(y)))


def parts(g):
    if g.is_empty:
        return
    if g.geom_type.startswith('Multi') or g.geom_type == 'GeometryCollection':
        for sub in g.geoms:
            yield from parts(sub)
    else:
        yield g


bounds = box(12, 27, 60, 51)
w, h = 3840, 2480
mask = Image.new('L', (w, h))
draw = ImageDraw.Draw(mask)
lines = {}
for layer in ('countries','lakes','lines','roads'):
    lines[layer] = []
    for f in features(layer):
        p = f['properties']
        if layer == 'roads' and p['scalerank'] > 7:
            continue
        if layer == 'lines' and p['ADM0_A3'] != 'TUR':
            continue
        if not f['geometry']:
            continue
        g = shape(f['geometry'])
        if not bounds.intersects(g):
            continue
        for piece in parts(g.intersection(bounds).simplify(.007)):
            poly = piece.geom_type == 'Polygon'
            coords = list(piece.exterior.coords if poly else piece.coords)
            if len(coords) < 2:
                continue
            if poly:
                draw.polygon([((x-12)*w/48,(merc(51)-merc(y))*h/(merc(51)-merc(27))) for x,y in coords],
                             0 if layer=='lakes' else 255 if p['ADM0_A3']=='TUR' else 120)
            if piece.intersects(box(21,33,51,45)):
                lines[layer].append([[round(y,3),round(x,3)] for x,y in coords])

with zipfile.ZipFile(root/'sr.zip') as z:
    data = np.asarray(Image.open(z.open('SR_50M.tif')))
lat = np.degrees(np.arctan(np.sinh(np.linspace(merc(51),merc(27),h))))
relief = data[((90-lat)*data.shape[0]/180).astype(int),:][:,np.linspace(192,240, w).__mul__(data.shape[1]/360).astype(int)]
if relief.ndim == 3:
    relief=relief[:,:,0]
shade = (relief.astype(float)-np.median(relief))*0.55
colors=np.array([[170,211,229],[231,230,220],[241,241,227]])
land=np.array(mask)
pixels=colors[(land>0).astype(int)+(land>200)]+(shade*(land>0))[:,:,None]
Image.fromarray(pixels.clip(0,255).astype('uint8')).save(out/'terrain.webp',quality=90)
lines['places'] = sorted([[p['name_tr'] or p['name'],float(p['latitude']),float(p['longitude'])]
    for p in (f['properties'] for f in features('admin_1_states_provinces')) if p['adm0_a3']=='TUR'])
(out/'tr.json').write_text(json.dumps(lines,separators=(',',':'),ensure_ascii=False))
print({k:len(v) for k,v in lines.items()})
