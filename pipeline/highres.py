"""Native Copernicus GLO-90 pixel-point sampler and deterministic terrain cache.

Source COGs have 1200 rows; north includes integer latitude, south excluded.
East edge excluded, west included. Above latitude 50 degrees native columns
reduce to 800. Interpolate each latitude row on its own native longitude grid.
"""
from __future__ import annotations
import functools,gzip,hashlib,json,math,os,threading,time
from pathlib import Path
import numpy as np
import rasterio
from rasterio.windows import Window
from pipeline.dem import ROOT,sha
from pipeline.copernicus import DATA,LIST,select_tiles,tile_id,width_for_lat,validate_native_grid
from pipeline.terrain import tile_bounds,coordinates,encode_grid,decode_mesh,axis_indices,interpolate_window,coverage_ranges,layer,atomic,coarse_grid

BASE=Path(os.environ.get('CHINA_TERRAIN_V01_ROOT',str(ROOT.parent/'china-terrain')))
REGION=(70.,5.,140.,55.);MAXZOOM=12
NOTICE='produced using Copernicus WorldDEM™-90 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved. Geoid / offshore fallback: NOAA ETOPO 2022.'
def source_row(tick):
    lat=(int(tick)-1)//1200
    return lat,(lat+1)*1200-int(tick)

def snapped_floor(p):
    p=np.asarray(p,dtype=np.float64);rounded=np.rint(p);p=np.where(np.abs(p-rounded)<1e-8,rounded,p);lo=np.floor(p).astype(np.int64);return lo,p-lo

class NativeSampler:
    def __init__(self,loader,fallback,coastal_bathymetry=False):self.loader=loader;self.fallback=fallback;self.coastal_bathymetry=coastal_bathymetry
    def _rows(self,ticks,lon):
        ticks=np.asarray(ticks,np.int64);lon=np.asarray(lon,np.float64);out=np.empty((len(ticks),len(lon)),np.float64)
        lats=(ticks-1)//1200
        for lat in np.unique(lats):
            ri=np.where(lats==lat)[0];rs=(lat+1)*1200-ticks[ri];w=width_for_lat(int(lat));left,f=snapped_floor(lon*w)
            vals=[]
            for cols in (left,left+1):
                values=np.empty((len(ri),len(lon)),np.float64);degrees=cols//w
                for deg in np.unique(degrees):
                    ci=np.where(degrees==deg)[0];cs=cols[ci]-deg*w;a=self.loader(int(lat),int(deg))
                    if a is None:values[:,ci]=self.fallback(cols[ci]/w,ticks[ri]/1200)
                    else:
                        v=a[rs[:,None],cs[None,:]].astype(np.float64)
                        # GLO-90 coastal water is a flat zero-height surface, whereas
                        # missing ocean COGs use ETOPO bottom relief. For the render
                        # only, blend the exact native zero sample to 30s relief
                        # where ETOPO H is below -5m (full below -15m). No assertion
                        # that this heuristic is a true coastline. The point API
                        # always returns the original sample, including zero.
                        if self.coastal_bathymetry and np.any(v==0):
                            zero=v==0;rr=np.where(zero.any(axis=1))[0];cc=np.where(zero.any(axis=0))[0]
                            sea=self.fallback(cols[ci[cc]]/w,ticks[ri[rr]]/1200)
                            mix=sea*np.clip((-sea-5)/10,0,1)
                            vv=v[np.ix_(rr,cc)];v[np.ix_(rr,cc)]=np.where(vv==0,mix,vv)
                        values[:,ci]=v
                vals.append(values)
            out[ri]=(1-f[None,:])*vals[0]+f[None,:]*vals[1]
        return out
    def grid(self,lon,lat):
        lon=np.asarray(lon,np.float64);lat=np.asarray(lat,np.float64)
        low,f=snapped_floor(lat*1200)
        # Collapse duplicate sample rows and reuse source cache across tile boundaries.
        ticks,inv=np.unique(np.concatenate((low,low+1)),return_inverse=True);v=self._rows(ticks,lon)
        return (1-f[:,None])*v[inv[:len(low)]]+f[:,None]*v[inv[len(low):]]
    def point(self,lon,lat):
        k=int(math.floor(lat*1200+.5));la,row=source_row(k);w=width_for_lat(la);col=int(math.floor(lon*w+.5));lo=col//w;ix=col-lo*w
        a=self.loader(la,lo)
        if a is None:return None
        return dict(orthometric=float(a[row,ix]),centerLon=col/w,centerLat=k/1200,cell=dict(col=ix,row=row,tile=tile_id(la,lo)),source='Copernicus GLO-90',spacing_lat_arcsec=3,spacing_lon_arcsec=3600/w)

class RasterStore:
    def __init__(self,root=ROOT):
        self.root=Path(root);self.data=self.root/'data/copernicus';self.known=set(select_tiles((self.root/'manifests/copernicus-tileList.txt').read_text().splitlines()));self.lock=threading.RLock()
    @functools.lru_cache(maxsize=16)
    def _read(self,id):
        path=self.data/(id+'.tif');m=self.data/(id+'.json')
        if not path.exists() or not m.exists():raise FileNotFoundError(f'Official GLO-90 source missing/unverified: {id}')
        meta=json.loads(m.read_text());assert meta['id']==id and path.stat().st_size==meta['bytes']
        with rasterio.open(path) as d:
            a=d.read(1)
            if a.shape!=(meta['height'],meta['width']) or not np.isfinite(a).all():raise ValueError(id)
        a.flags.writeable=False;return a
    def get(self,lat,lon):
        if not (0<=lat<90 and 0<=lon<180):return None
        id=tile_id(lat,lon)
        if id not in self.known:return None
        with self.lock:return self._read(id)

class Etopo:
    def __init__(self,base=BASE):self.root=Path(base)/'data/raw'
    def sample(self,lon,lat,geoid=False):
        name='etopo-2022-30s-geoid.tif' if geoid else 'etopo-2022-30s.tif'
        with rasterio.Env(GDAL_CACHEMAX=32*1024**2),rasterio.open(self.root/name) as d:
            x0,x1,fx=axis_indices(lon,-180,120,d.width,True);y0,y1,fy=axis_indices(90-np.asarray(lat),0,120,d.height,False)
            left,top=int(x0.min()),int(y0.min());win=Window(left,top,int(x1.max()-left+1),int(y1.max()-top+1));a=d.read(1,window=win).astype(np.float64)
            return interpolate_window(a,x0-left,y0-top,fx,fy)
    def original_cell(self,lon,lat):
        with rasterio.open(self.root/'etopo-2022-30s.tif') as d:
            x,y=int(math.floor((lon+180)*120)),int(math.floor((90-lat)*120));h=float(d.read(1,window=Window(x,y,1,1))[0,0]);cx=-180+(x+.5)/120;cy=90-(y+.5)/120
        return dict(orthometric=h,centerLon=cx,centerLat=cy,cell=dict(col=x,row=y),source='NOAA ETOPO 2022 fallback',spacing_lat_arcsec=30,spacing_lon_arcsec=30)

class Hybrid:
    def __init__(self,root=ROOT,base=BASE):self.store=RasterStore(root);self.eto=Etopo(base);self.native=NativeSampler(self.store.get,self.eto.sample,coastal_bathymetry=True)
    def blend(self,original,xs,ys):
        out=np.asarray(original,dtype=np.float64).copy()
        # Blend to unchanged global context within 0.5 degree at AOI edge.
        # Re-evaluate ETOPO H/N inside blend using the identical fine sampler,
        # independent of the parent lattice's float32 storage.
        w,s,e,t=REGION;wx=np.clip(np.minimum(xs-w,e-xs)*2,0,1);wy=np.clip(np.minimum(ys-s,t-ys)*2,0,1)
        ix=np.where(wx>0)[0];iy=np.where(wy>0)[0]
        if len(ix) and len(iy):
            xx,yy=xs[ix],ys[iy];native=self.native.grid(xx,yy);base=self.eto.sample(xx,yy);g=self.eto.sample(xx,yy,geoid=True);weight=wy[iy,None]*wx[None,ix]
            out[np.ix_(iy,ix)]=(1-weight)*base+weight*native+g
        return out
    def grid(self,bounds,n=65):
        xs,ys=coordinates(bounds,n);original=self.eto.sample(xs,ys)+self.eto.sample(xs,ys,geoid=True)
        return self.blend(original,xs,ys)
    def coarse(self,z,x,y,lattice):
        b=tile_bounds(z,x,y);xs,ys=coordinates(b,65);return self.blend(coarse_grid(lattice,z,x,y),xs,ys)
    def query(self,lon,lat):
        w,s,e,t=REGION
        if not (w<=lon<e and s<lat<=t):return None
        q=self.native.point(lon,lat) or self.eto.original_cell(lon,lat)
        n=float(self.eto.sample(np.array([q['centerLon']]),np.array([q['centerLat']]),geoid=True)[0,0]);q.update(geoid=n,ellipsoidal=q['orthometric']+n,geoid_interpolated=True,datum='EGM2008')
        if q['source']=='Copernicus GLO-90' and q['orthometric']==0:
            sea=float(self.eto.sample(np.array([q['centerLon']]),np.array([q['centerLat']]))[0,0])
            if sea<-5:q.update(render_coastal_source='NOAA ETOPO 2022 30 arcsec; inferred zero-surface to relief blend',render_coastal_orthometric=sea*min(1,(-sea-5)/10))
        return q

def layer90():
    l=layer(MAXZOOM);l.update(name='China Terrain / Copernicus GLO-90 hybrid',version='2.0.0',attribution=NOTICE);return l

class TileCache:
    def __init__(self,root=ROOT,base=BASE,cache_budget=2*1024**3):
        self.root=Path(root);self.base=Path(base);self.hybrid=Hybrid(root,base);self.cache=Path(root)/'data/terrain90';self.cache.mkdir(parents=True,exist_ok=True)
        self.lattice=np.load(self.base/'data/terrain/coarse.npy',mmap_mode='r',allow_pickle=False);self.limit=cache_budget;self.bytes=sum(p.stat().st_size for p in self.cache.rglob('*.terrain'));self.write_lock=threading.Lock();self.semaphore=threading.BoundedSemaphore(2);self.locks=[threading.Lock() for _ in range(128)]
        manifest=self.root/'manifests/copernicus-verified.json';signature=dict(inventory=sha(self.root/'manifests/copernicus-tileList.txt'),encoder=sha(Path(__file__)),terrain_encoder=sha(Path(__file__).with_name('terrain.py')),source_manifest=sha(manifest) if manifest.exists() else 'pilot-only')
        sig=self.cache/'signature.json'
        if sig.exists() and json.loads(sig.read_text())!=signature:raise ValueError('Terrain cache source or encoder changed; choose new cache directory')
        if not sig.exists():atomic(sig,json.dumps(signature,indent=2).encode())
    def get(self,z,x,y):
        b=tile_bounds(z,x,y)
        if z>MAXZOOM:raise ValueError('Unsupported LOD')
        r=coverage_ranges(MAXZOOM)[z]
        if not(r['startX']<=x<=r['endX'] and r['startY']<=y<=r['endY']):raise ValueError('Outside availability')
        w,s,e,t=REGION;overlaps=b[0]<e and b[2]>w and b[1]<t and b[3]>s
        if z<=4 and not overlaps:return (self.base/'data/terrain'/str(z)/str(x)/f'{y}.terrain').read_bytes()
        p=self.cache/str(z)/str(x)/f'{y}.terrain'
        with self.locks[hash((z,x,y))%len(self.locks)]:
            if p.exists():return p.read_bytes()
            with self.semaphore:
                h=self.hybrid.coarse(z,x,y,self.lattice) if z<=4 else self.hybrid.grid(b);raw=encode_grid(b,h);m=decode_mesh(raw);assert m['vertices']==4225
                encoded=gzip.compress(raw,compresslevel=4,mtime=0)
            with self.write_lock:
                if self.bytes+len(encoded)<=self.limit:
                    p.parent.mkdir(parents=True,exist_ok=True);atomic(p,encoded);self.bytes+=len(encoded)
            return encoded
