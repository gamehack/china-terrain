"""Generate fresh independent native point and L12 mesh references for browser QA."""
import sys,json,gzip,math
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np,rasterio
from pipeline.dem import ROOT
from pipeline.highres import Hybrid,BASE
from pipeline.copernicus import DATA
from pipeline.terrain import tile_bounds,encode_grid,decode_mesh
from pipeline.mesh_sample import interpolate
AREAS=[('everest',86.925,27.988),('tibet',90.,32.),('sichuan',104.,30.7),('qinling',108.5,34.),('plain',116.,38.),('tarim',83.5,39.5),('turpan',89.2,42.8),('yangtze',122.,31.3),('northeast',124.25,51.25),('offshore',135.5,15.5)]
def refs():
    h=Hybrid();out=[]
    for name,lon,lat in AREAS:
        q=h.query(lon,lat);c=q['cell'];source='NOAA ETOPO 2022 fallback' if name=='offshore' else 'Copernicus GLO-90'
        assert q['source']==source,(name,q)
        path=DATA/(c['tile']+'.tif') if source=='Copernicus GLO-90' else BASE/'data/raw/etopo-2022-30s.tif'
        with rasterio.open(path) as d:
            H=float(d.read(1,window=rasterio.windows.Window(c['col'],c['row'],1,1))[0,0]);xy=d.xy(c['row'],c['col']);assert H==q['orthometric'] and max(abs(xy[0]-q['centerLon']),abs(xy[1]-q['centerLat']))<1e-10
        z=12;step=180/2**z;x=int((lon+180)//step);y=int((lat+90)//step);bounds=tile_bounds(z,x,y);grid=h.grid(bounds);m=decode_mesh(encode_grid(bounds,grid));actual=interpolate(m,bounds,lon,lat)
        cols=np.rint(m['quantized'][0]/32767*64).astype(int);rws=np.rint(m['quantized'][1]/32767*64).astype(int);err=float(np.max(np.abs(m['height']-grid[rws,cols])));assert err<=(grid.max()-grid.min())/32767+.002
        out.append(dict(name=name,lon=lon,lat=lat,source=q,meshHeight=actual,tile=[z,x,y],max_encoded_error=err))
    return out
if __name__=='__main__':
    m=json.loads((ROOT/'manifests/copernicus-verified.json').read_text());assert m['count']==2730 and not m['failed']
    r=refs();dst=ROOT/'reports/browser-qa90';dst.mkdir(parents=True,exist_ok=True)
    (dst/'mesh-reference.json').write_text(json.dumps(r,indent=2),encoding='utf8')
    template=(ROOT/'tests/browser-qa90.js').read_text(encoding='utf8');assert template.count('/*INDEPENDENT_REFERENCE*/null')==1
    (dst/'run-generated.js').write_text(template.replace('/*INDEPENDENT_REFERENCE*/null',json.dumps(r,ensure_ascii=True)),encoding='utf8');print('Independent references ready:',len(r))
