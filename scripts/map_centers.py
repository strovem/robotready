"""Join OSM administrative centres to approximate Natural Earth provinces."""
import json
import sys
from pathlib import Path
import osmium
from shapely.geometry import shape, Point

path = Path(__file__).resolve().parents[1]/'web/src/atlas/tr.json'
atlas = json.loads(path.read_text())
provinces = {f['properties']['name_tr'] or f['properties']['name']:shape(f['geometry'])
             for f in json.loads(Path(sys.argv[2]).read_text())['features'] if f['properties']['adm0_a3']=='TUR'}
districts = {name:[] for name in provinces}
places = {name:[lat,lon] for name,lat,lon in atlas['places']}
nodes = {}
for obj in osmium.FileProcessor(osmium.io.File(sys.argv[1],'pbf'),osmium.osm.NODE|osmium.osm.RELATION).with_filter(
        osmium.filter.TagFilter(('place','city'),('place','town'),('place','suburb'),('place','district'),('place','municipality'),('place','county'),('admin_level','6'))):
    if 'name' not in obj.tags:
        continue
    name = obj.tags['name']
    if obj.is_node():
        lat,lon = obj.location.lat,obj.location.lon
        nodes[obj.id] = [lat,lon]
        if name in provinces and obj.tags.get('place') in ('city','town') and provinces[name].distance(Point(lon,lat)) < .03:
            places[name]=[lat,lon]
    elif obj.tags.get('admin_level')=='6' and obj.tags.get('boundary')=='administrative':
        for m in obj.members:
            if m.type=='n' and m.role in ('admin_centre','label') and m.ref in nodes:
                lat,lon=nodes[m.ref]
                province=min(provinces,key=lambda k:provinces[k].distance(Point(lon,lat)))
                if provinces[province].distance(Point(lon,lat))<.05:
                    districts[province].append([name,lat,lon])
                break
atlas['places']=[[k,*v] for k,v in places.items()]
atlas['districts']=districts
path.write_text(json.dumps(atlas,ensure_ascii=False,separators=(',',':')))
print(sum(map(len,districts.values())),districts['Eskişehir'])
