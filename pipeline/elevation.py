"""Static block point query data: original EGM2008 H and geoid N, float32."""
import argparse,gzip,hashlib,json,math,os,struct
from pathlib import Path
import numpy as np
import rasterio
from rasterio.windows import Window
from pipeline.dem import ROOT,sha
BLOCK=256
def cell_at(lon,lat):
    if not (70<=lon<140 and 5<lat<=55):return None
    return math.floor((lon-70)*120+1e-8),math.floor((55-lat)*120+1e-8)
def encode_block(h,n):
    h=np.asarray(h,dtype='<f4');n=np.asarray(n,dtype='<f4')
    if h.shape!=n.shape or h.ndim!=2 or min(h.shape)<1 or max(h.shape)>BLOCK or not np.isfinite(h).all() or not np.isfinite(n).all():raise ValueError('Invalid elevation block')
    rows,cols=h.shape
    return struct.pack('<4sHH',b'CTE1',cols,rows)+np.stack((h,n),axis=-1).astype('<f4').tobytes()
def decode_block(raw):
    magic,w,h=struct.unpack_from('<4sHH',raw)
    if magic!=b'CTE1' or not(0<w<=BLOCK and 0<h<=BLOCK) or len(raw)!=8+w*h*8:raise ValueError('Invalid elevation block')
    a=np.frombuffer(raw,dtype='<f4',offset=8).reshape(h,w,2)
    return a[:,:,0],a[:,:,1]
def generate():
    root=ROOT/'data/elevation';root.mkdir(exist_ok=True)
    crop=ROOT/'data/processed/china-dem-900m.tif';geoid=ROOT/'data/raw/etopo-2022-30s-geoid.tif'
    sig=dict(dem=sha(crop),geoid=sha(geoid),encoder=sha(Path(__file__)))
    index=root/'index.json'
    if index.exists():
        prior=json.loads(index.read_text())
        if prior['signature']!=sig:raise ValueError('Existing elevation signature differs')
    files=0;count=0;total_bytes=0
    with rasterio.Env(GDAL_CACHEMAX=96*1024*1024),rasterio.open(crop) as dem,rasterio.open(geoid) as g:
        assert dem.width==8400 and dem.height==6000
        for y in range(0,dem.height,BLOCK):
            for x in range(0,dem.width,BLOCK):
                w=min(BLOCK,dem.width-x);h=min(BLOCK,dem.height-y)
                a=dem.read(1,window=Window(x,y,w,h));b=g.read(1,window=Window(x+30000,y+4200,w,h))
                p=root/str(x//BLOCK)/f'{y//BLOCK}.bin';p.parent.mkdir(exist_ok=True)
                if not p.exists():
                    raw=encode_block(a,b);tmp=p.with_suffix('.bin.partial');tmp.write_bytes(gzip.compress(raw,compresslevel=3,mtime=0));os.replace(tmp,p)
                aa,bb=decode_block(gzip.decompress(p.read_bytes()))
                assert np.array_equal(a.view(np.uint32),aa.view(np.uint32)) and np.array_equal(b.view(np.uint32),bb.view(np.uint32))
                files+=1;count+=a.size;total_bytes+=p.stat().st_size
    assert count==50400000 and files==792
    d=dict(format='CTE1',width=8400,height=6000,west=70,east=140,south=5,north=55,resolution_arcseconds=30,block_size=BLOCK,datum='EGM2008',geoid_formula='ellipsoid=H+N',files=files,cells=count,bytes=total_bytes,signature=sig)
    tmp=index.with_suffix('.json.partial');tmp.write_text(json.dumps(d,indent=2),encoding='utf8');os.replace(tmp,index)
    return d
if __name__=='__main__':print(json.dumps(generate(),indent=2))
