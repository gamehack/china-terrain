from pathlib import Path
import sys;sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import json,hashlib,math
import numpy as np,rasterio
from pipeline.highres import Hybrid,BASE
from pipeline.terrain import tile_bounds,coordinates,encode_grid,decode_mesh
from pipeline.copernicus import DATA
from pipeline.dem import ROOT
h=Hybrid();rows=[]
for name,lon,lat in [('Everest',86.925,27.988),('Qinling',108.50,34.0),('Tibet',90.15,32.25),('Sichuan',104.15,30.7),('North China',116.25,38.25),('Tarim',83.5,39.5),('Turpan',89.2,42.8),('Northeast',124.25,51.25),('Yangtze estuary',122.25,31.25)]:
 try:
  q=h.query(lon,lat);c=q['cell'];assert q['source']=='Copernicus GLO-90'
  with rasterio.open(DATA/(c['tile']+'.tif')) as d:
   actual=float(d.read(1,window=rasterio.windows.Window(c['col'],c['row'],1,1))[0,0]);xy=d.xy(c['row'],c['col']);assert actual==q['orthometric'];assert max(abs(xy[0]-q['centerLon']),abs(xy[1]-q['centerLat']))<1e-10
  z=12;step=180/2**z;x=int((lon+180)//step);y=int((lat+90)//step);b=tile_bounds(z,x,y);n=h.grid(b);adj=h.grid(tile_bounds(z,x+1,y));assert np.array_equal(n[:,-1],adj[:,0]);parent=h.grid(tile_bounds(z-1,x//2,y//2));sx=(x%2)*32;sy=(y%2)*32;assert np.array_equal(parent[sy:sy+33,sx:sx+33],n[::2,::2]);mesh=decode_mesh(encode_grid(b,n));assert mesh['vertices']==4225
  cols=np.rint(mesh['quantized'][0]/32767*64).astype(int);rws=np.rint(mesh['quantized'][1]/32767*64).astype(int);err=float(np.max(np.abs(mesh['height']-n[rws,cols])));bound=(float(n.max()-n.min())/32767)+.002;assert err<=bound,(name,err,bound)
  xx,yy=coordinates(b,65);old=h.eto.sample(xx,yy)+h.eto.sample(xx,yy,geoid=True);rows.append(dict(name=name,source=q,tile=[z,x,y],actual_native_cell=actual,edge_max_m=float(abs(n[:,-1]-adj[:,0]).max()),parent_child_max_m=float(abs(parent[sy:sy+33,sx:sx+33]-n[::2,::2]).max()),native_range=[float(n.min()),float(n.max())],coarse_range=[float(old.min()),float(old.max())],rms_difference_m=float(np.sqrt(np.mean((n-old)**2))),vertices=mesh['vertices'],encoded_max_error_m=err,quantization_bound_m=bound))
 except FileNotFoundError as e:rows.append(dict(name=name,pending=str(e)))
print(json.dumps(rows,indent=2));(ROOT/'reports/pilot90-numeric.json').write_text(json.dumps(rows,indent=2),encoding='utf8')


