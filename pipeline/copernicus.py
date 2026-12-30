"""Verified, resumable acquisition of the public Copernicus GLO-90 COGs."""
from __future__ import annotations
import argparse,concurrent.futures,hashlib,json,math,os,re,shutil,time,urllib.request
from pathlib import Path
import numpy as np
import rasterio
from pipeline.dem import ROOT,sha
BUCKET='https://copernicus-dem-90m.s3.amazonaws.com'
LIST=ROOT/'manifests/copernicus-tileList.txt';DATA=ROOT/'data/copernicus';REPORT=ROOT/'reports/copernicus-progress.json'
PATTERN=re.compile(r'Copernicus_DSM_COG_30_N(\d{2})_00_E(\d{3})_00_DEM')
DIRECT=urllib.request.build_opener(urllib.request.ProxyHandler({}))
PILOTS=[(27,86),(34,108),(32,90),(30,104),(38,116),(39,83),(42,89),(31,122),(51,124)]
def tile_id(lat,lon):
    if not (0<=lat<90 and 0<=lon<180):raise ValueError((lat,lon))
    return f'Copernicus_DSM_COG_30_N{lat:02}_00_E{lon:03}_00_DEM'
def parse_tile(s):
    m=PATTERN.fullmatch(s)
    if m is None:raise ValueError(s)
    return tuple(map(int,m.groups()))
def select_tiles(lines):
    chosen=[]
    for s in lines:
        s=s.strip();m=PATTERN.fullmatch(s)
        if m:
            lat,lon=map(int,m.groups())
            if 4<=lat<=55 and 69<=lon<=140:chosen.append(s)
    if len(set(chosen))!=len(chosen):raise ValueError('Duplicate source identifiers')
    return sorted(chosen,key=lambda s:(min((parse_tile(s)[0]-a)**2+(parse_tile(s)[1]-b)**2 for a,b in PILOTS),s))
def width_for_lat(lat):return 1200 if lat<50 else 800
# AWS grid is PixelIsPoint. North row is y=lat+1, west column x=lon.
# East and south repeated samples were removed from these COGs.
def validate_native_grid(lat,lon,w,h,t):
    expected=(1/width_for_lat(lat),0,lon-.5/width_for_lat(lat),0,-1/1200,lat+1+.5/1200)
    if (w,h)!=(width_for_lat(lat),1200) or not all(math.isclose(x,y,rel_tol=0,abs_tol=1e-8) for x,y in zip(tuple(t)[:6],expected)):raise ValueError(f'Unexpected GLO90 grid {lat},{lon} {w}x{h} {t}')
def atomic_json(path,data):
    path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(path.suffix+'.partial');tmp.write_text(json.dumps(data,indent=2),encoding='utf8')
    for n in range(10):
        try:os.replace(tmp,path);return
        except PermissionError:
            if n==9:raise
            time.sleep(.1*(n+1))
def validate_file(p,id,expected=None,etag=None):
    h=hashlib.sha256();md=hashlib.md5();length=0
    with p.open('rb') as f:
        if f.read(4) not in (b'II*\x00',b'MM\x00*'):raise ValueError('Not TIFF')
        f.seek(0)
        while b:=f.read(1024*1024):h.update(b);md.update(b);length+=len(b)
    if expected is not None and length!=expected:raise ValueError('Content-Length differs')
    if etag and re.fullmatch('[a-f0-9]{32}',etag) and md.hexdigest()!=etag:raise ValueError('S3 ETag MD5 differs')
    lat,lon=parse_tile(id)
    with rasterio.open(p) as ds:
        validate_native_grid(lat,lon,ds.width,ds.height,ds.transform)
        if ds.count!=1 or ds.dtypes!=('float32',) or ds.crs.to_epsg()!=4326 or ds.tags().get('AREA_OR_POINT')!='Point':raise ValueError('Wrong Copernicus band/CRS/sample convention')
        a=ds.read(1);mask=ds.read_masks(1)
        if not np.isfinite(a).all() or np.min(a)<-12000 or np.max(a)>10000 or not np.all(mask==255):raise ValueError('Invalid data samples')
        return dict(id=id,lat=lat,lon=lon,url=f'{BUCKET}/{id}/{id}.tif',bytes=length,sha256=h.hexdigest(),etag=etag,md5=md.hexdigest(),width=ds.width,height=ds.height,min=float(a.min()),max=float(a.max()),cells=int(a.size),datum='EGM2008',pixel_is_point=True)
def download_one(id):
    p=DATA/(id+'.tif');meta=DATA/(id+'.json');url=f'{BUCKET}/{id}/{id}.tif'
    if p.exists() and meta.exists():
        m=json.loads(meta.read_text());
        if m['id']!=id or p.stat().st_size!=m['bytes'] or sha(p)!=m['sha256']:raise ValueError(f'Cached source mismatch: {id}')
        return m
    if shutil.disk_usage(ROOT).free<20*1024**3:raise RuntimeError('Disk safety floor reached')
    last=None
    for attempt in range(5):
        try:
            if p.exists():
                # Pilot file before manifest: independently compare remote identity.
                with DIRECT.open(urllib.request.Request(url,method='HEAD'),timeout=40) as resp:
                    length=int(resp.headers['Content-Length']);etag=resp.headers.get('ETag','').strip('"')
                m=validate_file(p,id,length,etag)
            else:
                tmp=p.with_suffix('.download.part')
                with DIRECT.open(urllib.request.Request(url,headers={'User-Agent':'ChinaTerrain research pipeline/0.2'}),timeout=60) as resp:
                    length=int(resp.headers['Content-Length']);etag=resp.headers.get('ETag','').strip('"')
                    with tmp.open('wb') as f:shutil.copyfileobj(resp,f,1024*1024)
                m=validate_file(tmp,id,length,etag);os.replace(tmp,p)
            atomic_json(meta,m);return m
        except Exception as e:
            last=e;time.sleep(2**attempt)
    raise RuntimeError(f'{id}: {last}')
def acquire(workers=4):
    DATA.mkdir(parents=True,exist_ok=True);REPORT.parent.mkdir(exist_ok=True)
    if not LIST.exists():
        with DIRECT.open(BUCKET+'/tileList.txt',timeout=60) as r:
            content=r.read();etag=r.headers.get('ETag','').strip('"')
        if re.fullmatch('[a-f0-9]{32}',etag) and hashlib.md5(content).hexdigest()!=etag:raise ValueError('Inventory ETag differs')
        LIST.parent.mkdir(exist_ok=True);LIST.write_bytes(content)
    ids=select_tiles(LIST.read_text().splitlines());start=time.monotonic();done=[];fail=[]
    atomic_json(ROOT/'manifests/copernicus-selection.json',dict(source=BUCKET+'/tileList.txt',inventory_sha256=sha(LIST),selected=ids,count=len(ids),halo=dict(west=69,east=141,south=4,north=56),scope=dict(west=70,east=140,south=5,north=55)))
    def status(s):atomic_json(REPORT,dict(state=s,pid=os.getpid(),total=len(ids),verified=len(done),failures=fail,bytes=sum(x['bytes'] for x in done),cells=sum(x['cells'] for x in done),seconds=round(time.monotonic()-start,1)))
    status('acquiring')
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        tasks={pool.submit(download_one,id):id for id in ids}
        for f in concurrent.futures.as_completed(tasks):
            try:done.append(f.result())
            except Exception as e:fail.append(dict(id=tasks[f],error=str(e)))
            if (len(done)+len(fail))%10==0:status('acquiring')
    status('complete' if not fail else 'incomplete')
    atomic_json(ROOT/'manifests/copernicus-verified.json',dict(source=BUCKET,inventory_sha256=sha(LIST),tiles=sorted(done,key=lambda x:x['id']),count=len(done),failed=fail,bytes=sum(x['bytes'] for x in done),cells=sum(x['cells'] for x in done)))
    if fail:raise SystemExit(f'{len(fail)} failed: resume to verify only missing tiles')
    return len(done)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--workers',type=int,default=4);args=p.parse_args();print(acquire(args.workers),flush=True)

