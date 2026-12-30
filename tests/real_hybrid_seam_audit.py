from pathlib import Path
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
from pipeline.highres import Hybrid
from pipeline.terrain import tile_bounds,coordinates
h=Hybrid();results=[]
assert h.query(122.999,31.3)['source']=='Copernicus GLO-90' and h.query(123.001,31.3)['source']=='NOAA ETOPO 2022 fallback'
# actual data across native longitude and latitude transitions, coast, AOI blend.
for name,lon,lat in [('native-50N-transition',124.0,50.0),('native-1deg-crossing',108.0,34.0),('coast-native-to-inventory-absent',123.0,31.3),('east-AOI-blend',139.99,40.0),('west-AOI-blend',70.0,34.0),('offshore',135.5,15.5)]:
 z=12;s=180/2**z;x=int((lon+180)//s);y=int((lat+90)//s);b=tile_bounds(z,x,y)
 n=h.grid(b);e=h.grid(tile_bounds(z,x+1,y));north=h.grid(tile_bounds(z,x,y+1));p=h.grid(tile_bounds(z-1,x//2,y//2));sx=(x%2)*32;sy=(y%2)*32
 deltas=[float(np.max(abs(n[:,-1]-e[:,0]))),float(np.max(abs(n[-1,:]-north[0,:]))),float(np.max(abs(p[sy:sy+33,sx:sx+33]-n[::2,::2])))]
 assert max(deltas)<1e-8,(name,deltas)
 results.append(dict(name=name,point=[lon,lat],bounds=b,east_edge_m=deltas[0],north_edge_m=deltas[1],parent_child_m=deltas[2],valid_finite=bool(np.isfinite(n).all())))
print(json.dumps(results,indent=2));Path('reports/full-native90-seam-audit.json').write_text(json.dumps(results,indent=2),encoding='utf8')

