"""Independent data-level audit of tile availability, structure and real-source samples."""
import gzip,json,math,random,time
from pathlib import Path
import numpy as np
import rasterio
from rasterio.windows import Window
from pipeline.dem import ROOT,sha
from pipeline.terrain import decode_mesh,tile_bounds,ecef,coverage_ranges,N
REGIONS=[('Everest',86.925,27.988),('Tibet',90,32),('Sichuan',104,30.7),('Qinling',108.5,34),('North China Plain',116,38),('Tarim',83.5,39.5),('Turpan',89.2,42.8),('Yangtze mouth',122,31.3)]
def original_height(d,g,lon,lat):
    # independently index source centers, bilinear four cells.
    cx=(lon+180)*120-.5;cy=(90-lat)*120-.5
    x=math.floor(cx);y=math.floor(cy);u=cx-x;v=cy-y
    a=d.read(1,window=Window(x,y,2,2)).astype('float64')
    b=g.read(1,window=Window(x,y,2,2)).astype('float64')
    k=a+b
    return float(k[0,0]*(1-u)*(1-v)+k[0,1]*u*(1-v)+k[1,0]*(1-u)*v+k[1,1]*u*v)
def tile_at(z,lon,lat):
    s=180/2**z;return z,math.floor((lon+180)/s),math.floor((lat+90)/s)
def path(t):return ROOT/'data/terrain'/str(t[0])/str(t[1])/(str(t[2])+'.terrain')
def read(t):return decode_mesh(gzip.decompress(path(t).read_bytes()))
def error_bound(m):return (m['header'][4]-m['header'][3])/32767+.02
def indexed(m):
    q=m['quantized'];x=np.rint(q[0]*(N-1)/32767).astype(int);y=np.rint(q[1]*(N-1)/32767).astype(int)
    if len(set(zip(x,y)))!=N*N:raise ValueError('Grid vertex uniqueness failed')
    a=np.empty((N,N));a[y,x]=m['height'];return a
def audit():
    t0=time.monotonic();root=ROOT/'data/terrain'
    l=json.loads((root/'layer.json').read_text());assert l['scheme']=='tms' and l['projection']=='EPSG:4326' and l['maxzoom']==9
    assert l['available']==[[r] for r in coverage_ranges(9)]
    expected={(z,x,y) for z,r in enumerate(coverage_ranges(9)) for x in range(r['startX'],r['endX']+1) for y in range(r['startY'],r['endY']+1)}
    actual={tuple(int(v) for v in p.relative_to(root).with_suffix('').parts) for p in root.rglob('*.terrain')}
    assert actual==expected and len(actual)==39065
    assert not list(root.rglob('*.partial'))
    sizes=0;levels={};hmin=math.inf;hmax=-math.inf
    for z,x,y in sorted(expected):
        p=path((z,x,y));m=read((z,x,y))
        assert m['vertices']==4225 and m['triangles']==8192 and all(len(e)==65 for e in m['edges'])
        sizes+=p.stat().st_size;levels[z]=levels.get(z,0)+1;hmin=min(hmin,m['header'][3]);hmax=max(hmax,m['header'][4])
    samples=[]
    rng=random.Random(241)
    with rasterio.Env(GDAL_CACHEMAX=64*1024*1024),rasterio.open(ROOT/'data/raw/etopo-2022-30s.tif') as d,rasterio.open(ROOT/'data/raw/etopo-2022-30s-geoid.tif') as g:
        for name,lon,lat in REGIONS:
            t=tile_at(9,lon,lat);z,x,y=t;m=read(t);a=indexed(m);w,s,e,n=tile_bounds(*t)
            checks=[(0,0),(64,64),(32,32),(64,0),(0,64)]+[(rng.randrange(N),rng.randrange(N)) for _ in range(5)]
            errs=[abs(a[j,i]-original_height(d,g,w+(e-w)*i/64,s+(n-s)*j/64)) for j,i in checks]
            assert max(errs)<=error_bound(m),(name,max(errs),error_bound(m))
            right=(z,x+1,y);north=(z,x,y+1)
            seams=[]
            for other,sa,sb in [(right,a[:,-1],lambda b:b[:,0]),(north,a[-1,:],lambda b:b[0,:])]:
                if other in expected:
                    mm=read(other);err=float(np.max(np.abs(sa-sb(indexed(mm)))));assert err<=error_bound(m)+error_bound(mm);seams.append(err)
            parent=(z-1,x//2,y//2);mp=read(parent);pr=indexed(mp);px=x%2*32;py=y%2*32
            err=float(np.abs(a[::2,::2]-pr[py:py+33,px:px+33]).max())
            assert err<=error_bound(m)+error_bound(mp)
            # Also verify a cross-encoder boundary from coarse L4 lattice to fine L5.
            st=tile_at(5,lon,lat);sm=read(st);sp=read((4,st[1]//2,st[2]//2));xx=st[1]%2*32;yy=st[2]%2*32
            low=float(np.abs(indexed(sm)[::2,::2]-indexed(sp)[yy:yy+33,xx:xx+33]).max())
            assert low<=error_bound(sm)+error_bound(sp),(name,low)
            # Header sphere contains reconstructed vertices (allow only tiny arithmetic error).
            q=m['quantized'];xyz=ecef(w+(e-w)*q[0]/32767,s+(n-s)*q[1]/32767,m['height'])
            sphere_err=float(np.linalg.norm(xyz-np.array(m['header'][5:8]),axis=1).max()-m['header'][8])
            assert sphere_err<1
            samples.append(dict(name=name,tile=t,source_checks=len(checks),max_height_error_m=max(errs),same_level_seam_errors_m=seams,parent_child_error_m=err,coarse_fine_error_m=low,sphere_excess_m=sphere_err))
    # Source datum query blocks were bitwise verified at creation; check manifest.
    elevation=json.loads((ROOT/'data/elevation/index.json').read_text())
    assert elevation['cells']==50400000 and elevation['files']==792 and elevation['signature']['dem']==sha(ROOT/'data/processed/china-dem-900m.tif')
    report=dict(state='STRUCTURE_AND_SOURCE_VERIFIED_PENDING_BROWSER',tiles=len(actual),levels=levels,bytes=sizes,height_range_ellipsoid_m=[hmin,hmax],sample_regions=samples,source_vertex_checks=sum(x['source_checks'] for x in samples),elevation_blocks=elevation,elapsed_s=round(time.monotonic()-t0,1))
    (ROOT/'reports/terrain-audit.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    print(json.dumps(report,indent=2))
if __name__=='__main__':audit()
