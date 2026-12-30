"""Offline EPSG:4326 TMS terrain, from NOAA ETOPO DEM + companion geoid.

Geographic sample locations are nested across LODs. Render heights use WGS84
ellipsoidal meters; orthometric source is retained separately for point query.
The two hemispheres and levels 0-4 use genuine global samples; finer levels
are limited to the requested rectangular AOI (including intersecting tiles).
"""
from __future__ import annotations
import argparse, functools, gzip, hashlib, io, json, math, os, struct, time, warnings
from pathlib import Path
import numpy as np
import rasterio
from rasterio.windows import Window
from quantized_mesh_encoder import encode
from pipeline.dem import ROOT,sha,info,validate_grid,config
A=6378137.0
B=6356752.314245179
RADII=np.array([A,A,B],dtype=np.float64)
N=65
COARSE=4
REGION=(70.,5.,140.,55.)
def tile_bounds(z,x,y):
    if z<0 or not(0<=x<2**(z+1) and 0<=y<2**z):raise ValueError('Invalid geographic TMS tile')
    s=180./2**z
    return (-180+x*s,-90+y*s,-180+(x+1)*s,-90+(y+1)*s)
def coverage_ranges(maxzoom,region=REGION,coarse=COARSE):
    west,south,east,north=region
    if not(-180<=west<east<=180 and -90<=south<north<=90 and 0<=maxzoom<=15):raise ValueError('Invalid extent/zoom')
    out=[]
    for z in range(maxzoom+1):
        s=180./2**z
        if z<=coarse:out.append(dict(startX=0,endX=2**(z+1)-1,startY=0,endY=2**z-1))
        else:out.append(dict(startX=math.floor((west+180)/s),endX=math.ceil((east+180)/s)-1,startY=math.floor((south+90)/s),endY=math.ceil((north+90)/s)-1))
    return out
def axis_indices(coords,origin,scale,count,wrap):
    p=(np.asarray(coords,dtype=np.float64)-origin)*scale-.5
    if not wrap:p=np.clip(p,0,count-1)
    i=np.floor(p).astype(np.int64);f=p-i
    return (i%count,(i+1)%count,f) if wrap else (i,np.minimum(i+1,count-1),f)
def interpolate_window(arr,x,y,fx,fy):
    return (1-fy[:,None])*((1-fx[None,:])*arr[y[:,None],x[None,:]]+fx[None,:]*arr[y[:,None],x[None,:]+1])+fy[:,None]*((1-fx[None,:])*arr[y[:,None]+1,x[None,:]]+fx[None,:]*arr[y[:,None]+1,x[None,:]+1])
def coordinates(bounds,n):
    w,s,e,t=bounds
    return np.linspace(w,e,n),np.linspace(s,t,n)
@functools.lru_cache(maxsize=8)
def topology(n):
    y,x=np.meshgrid(np.arange(n-1),np.arange(n-1),indexing='ij')
    a=(y*n+x).ravel();b=a+1;c=a+n;d=c+1
    ts=np.stack((a,b,c,b,d,c),axis=-1).reshape(-1,3)
    _,first=np.unique(ts.ravel(),return_index=True)
    order=ts.ravel()[np.sort(first)]
    inv=np.empty(n*n,dtype=np.uint32);inv[order]=np.arange(n*n,dtype=np.uint32)
    return order,inv[ts]
def ecef(lon,lat,height):
    lo=np.radians(lon);la=np.radians(lat);e2=1-(B/A)**2
    norm=A/np.sqrt(1-e2*np.sin(la)**2)
    return np.stack(((norm+height)*np.cos(la)*np.cos(lo),(norm+height)*np.cos(la)*np.sin(lo),(norm*(1-e2)+height)*np.sin(la)),axis=-1)
def oct_normals(geo,positions):
    # Adjacent vertices give physically oriented face normals. Degenerate
    # polar vertices fall back to the geodetic outward normal.
    dx=np.gradient(geo,axis=1);dy=np.gradient(geo,axis=0)
    normal=np.cross(dx,dy);length=np.linalg.norm(normal,axis=-1)
    lo=np.radians(positions[...,0]);la=np.radians(positions[...,1])
    radial=np.stack((np.cos(la)*np.cos(lo),np.cos(la)*np.sin(lo),np.sin(la)),axis=-1)
    unit=np.divide(normal,length[...,None],out=radial.copy(),where=length[...,None]>1e-6)
    unit=np.where(np.sum(unit*radial,axis=-1)[...,None]<0,-unit,unit)
    p=unit/np.sum(np.abs(unit),axis=-1)[...,None]
    sign=lambda x:np.where(x>=0,1.,-1.)
    xy=np.where(p[...,2,None]<0,(1-np.abs(p[...,[1,0]]))*sign(p[...,:2]),p[...,:2])
    return np.rint(np.clip((xy*.5+.5)*255,0,255)).astype(np.uint8)
def horizon_scaled(geo,center,min_height,bounds):
    # Cesium uses the ellipsoid shrunk by negative minimumHeight for terrain
    # occlusion tests. Direction must be normalized *in scaled space*.
    radii=RADII+min(0.,min_height)
    vertices=geo.reshape(-1,3)/radii
    direction=center/radii;dn=np.linalg.norm(direction)
    if dn<1e-8:
        w,s,e,n=bounds;direction=ecef((w+e)/2,(s+n)/2,0.)/radii;dn=np.linalg.norm(direction)
    direction=direction/dn
    mag=np.linalg.norm(vertices,axis=1);unit=vertices/mag[:,None];clamped=np.maximum(mag,1.)
    ca=unit@direction;sa=np.linalg.norm(np.cross(unit,direction),axis=1)
    cb=1./clamped;sb=np.sqrt(np.maximum(clamped*clamped-1.,0.))*cb
    denom=ca*cb-sa*sb
    # Hemispheric/polar root extents may have no finite exact horizon point.
    # A large finite point in the hemisphere direction conservatively defers
    # culling near the horizon; actual client visibility is separately tested.
    if np.any(denom<=1e-8):return direction*1e8
    return direction/denom.min()
def encode_grid(bounds,heights):
    heights=np.asarray(heights,dtype=np.float64)
    if heights.ndim!=2 or heights.shape[0]!=heights.shape[1] or not 2<=heights.shape[0]<=255 or not np.isfinite(heights).all():raise ValueError('Invalid square height array')
    n=heights.shape[0];lon,lat=np.meshgrid(*coordinates(bounds,n))
    # Polar vertices must represent a single point; preserve exact sample rows.
    p=np.stack((lon,lat,heights),axis=-1)
    geo=ecef(lon,lat,heights)
    order,t=topology(n)
    buf=io.BytesIO()
    with warnings.catch_warnings():
        warnings.simplefilter('ignore',RuntimeWarning) # replace library header, including its unscaled HOP
        encode(buf,p.reshape(-1,3)[order],t,bounds=bounds,sphere_method='bounding_box')
    raw=bytearray(buf.getvalue())
    # Format header is ECEF center/bounding sphere, then ellipsoid-scaled HOP.
    # The pinned encoder computes HOP in ECEF meters; replace all geometry
    # header fields independently with float64 geometry and scaled HOP.
    flat=geo.reshape(-1,3);mn=float(heights.min());mx=float(heights.max())
    center=(flat.min(0)+flat.max(0))*.5;radius=float(np.linalg.norm(flat-center,axis=1).max())+.01
    horizon=horizon_scaled(geo,center,mn,bounds)
    struct.pack_into('<3d2f7d',raw,0,*center,mn,mx,*center,radius,*horizon)
    normal=oct_normals(geo,p).reshape(-1,2)[order].tobytes()
    raw.extend(struct.pack('<BI',1,len(normal)));raw.extend(normal)
    return bytes(raw)
def decode_mesh(data):
    if len(data)<96:raise ValueError('Truncated mesh')
    header=struct.unpack_from('<3d2f7d',data)
    mn,mx=header[3:5]
    if not np.isfinite(header).all() or mn>mx or header[8]<=0:raise ValueError('Invalid terrain header')
    count,=struct.unpack_from('<I',data,88)
    if not 4<=count<=65535:raise ValueError('Invalid vertex count')
    a=np.frombuffer(data,dtype='<u2',count=count*3,offset=92).astype(np.int64).reshape(3,count)
    q=np.cumsum((a>>1)^-(a&1),axis=1)
    if np.any((q<0)|(q>32767)):raise ValueError('Vertex delta outside quantization')
    offset=92+count*6;triangles,=struct.unpack_from('<I',data,offset);offset+=4
    c=np.frombuffer(data,dtype='<u2',count=triangles*3,offset=offset).astype(np.int64)
    high=np.cumsum(c==0)-(c==0)
    indices=high-c
    if np.any((indices<0)|(indices>=count)) or int((c==0).sum())!=count:raise ValueError('Invalid high-water indices')
    offset+=triangles*6
    edges=[]
    for axis,val in [(0,0),(1,0),(0,32767),(1,32767)]:
        k,=struct.unpack_from('<I',data,offset);offset+=4
        e=np.frombuffer(data,dtype='<u2',count=k,offset=offset);offset+=2*k
        if k<2 or np.any(e>=count) or not np.all(q[axis,e]==val):raise ValueError('Invalid edge buffer')
        edges.append(e)
    tag,n=struct.unpack_from('<BI',data,offset)
    if tag!=1 or n!=count*2 or offset+5+n!=len(data):raise ValueError('Invalid normal extension')
    return dict(header=header,vertices=count,triangles=triangles,quantized=q,height=mn+(mx-mn)*q[2]/32767,indices=indices.reshape(-1,3),edges=edges)
def global_lattice(dem,geoid,coarse=COARSE,n=N):
    # Exact same source grid center interpolation everywhere; no downsampled
    # artificial outside terrain. Read two scanlines at a time with GDAL cache.
    xs=np.linspace(-180,180,2**(coarse+1)*(n-1)+1)
    ys=np.linspace(-90,90,2**coarse*(n-1)+1)
    x0,x1,fx=axis_indices(xs,-180,120,dem.width,True)
    y0,y1,fy=axis_indices(90-ys,0,120,dem.height,False)
    out=np.empty((len(ys),len(xs)),dtype=np.float32)
    for i,(a,b,f) in enumerate(zip(y0,y1,fy)):
        merged=dem.read(1,window=Window(0,int(a),dem.width,int(b-a+1))).astype(np.float64)
        merged+=geoid.read(1,window=Window(0,int(a),dem.width,int(b-a+1)))
        assert np.isfinite(merged).all() and merged.min()>-99990
        if i==0 or i==len(ys)-1:out[i,:]=merged[0].mean()
        else:out[i]=(1-f)*((1-fx)*merged[0,x0]+fx*merged[0,x1])+f*((1-fx)*merged[-1,x0]+fx*merged[-1,x1])
    return out
def fine_grid(dem,geoid,bounds,n=N):
    lon,lat=coordinates(bounds,n)
    x0,x1,fx=axis_indices(lon,-180,120,dem.width,True)
    y0,y1,fy=axis_indices(90-lat,0,120,dem.height,False)
    # Finer coverage restricted to AOI, away from wrap and poles.
    if x1.max()-x0.min()>dem.width//2:raise ValueError('Fine AOI crosses antimeridian; split first')
    left,top=int(x0.min()),int(y0.min())
    win=Window(left,top,int(x1.max()-left+1),int(y1.max()-top+1))
    a=dem.read(1,window=win).astype(np.float64);a+=geoid.read(1,window=win)
    if not np.isfinite(a).all() or a.min()<=-99990:raise ValueError('Invalid NOAA heights')
    return interpolate_window(a,x0-left,y0-top,fx,fy)
def coarse_grid(lattice,z,x,y,coarse=COARSE,n=N):
    factor=2**(coarse-z);sx=x*(n-1)*factor;sy=y*(n-1)*factor
    return lattice[sy:sy+(n-1)*factor+1:factor,sx:sx+(n-1)*factor+1:factor]
def layer(maxzoom):
    return dict(tilejson='2.1.0',name='China Terrain / ETOPO 2022',format='quantized-mesh-1.0',version='1.0.0',scheme='tms',projection='EPSG:4326',bounds=[-180,-90,180,90],minzoom=0,maxzoom=maxzoom,tiles=['{z}/{x}/{y}.terrain'],extensions=['octvertexnormals'],available=[[r] for r in coverage_ranges(maxzoom)],attribution='NOAA NCEI ETOPO 2022 v1 surface + geoid; 30 arcsec; not for navigation')
def atomic(path,data):
    tmp=path.with_suffix(path.suffix+'.partial')
    tmp.write_bytes(data)
    # Windows may briefly hold a progress JSON open in a reader or scanner.
    # Retry the same atomic rename, never discard completed terrain tiles.
    for attempt in range(8):
        try:
            os.replace(tmp,path)
            return
        except PermissionError:
            if attempt==7:raise
            time.sleep(.05*(attempt+1))
def generate(maxzoom=9,output=None):
    cfg=config();output=Path(output or ROOT/'data/terrain');output.mkdir(parents=True,exist_ok=True)
    dp=ROOT/'data/raw/etopo-2022-30s.tif';gp=ROOT/'data/raw/etopo-2022-30s-geoid.tif'
    signatures={}
    for path,name in [(dp,'source'),(gp,'geoid')]:
        m=json.loads((ROOT/'manifests'/f'{name}.json').read_text(encoding='utf-8-sig'))
        if path.stat().st_size!=m['bytes'] or sha(path)!=m['sha256']:raise ValueError('Source checksum mismatch')
        validate_grid(info(path),dict(west=-180,east=180,south=-90,north=90),30)
        signatures[name]=m['sha256']
    signature=dict(sources=signatures,encoder=sha(Path(__file__)),maxzoom=maxzoom,n=N,coarse=COARSE)
    sigpath=output/'build-signature.json'
    if sigpath.exists():
        if json.loads(sigpath.read_text())!=signature:raise ValueError('Existing generation signature differs; preserve output')
    else:atomic(sigpath,json.dumps(signature,indent=2).encode())
    ranges=coverage_ranges(maxzoom);total=sum((r['endX']-r['startX']+1)*(r['endY']-r['startY']+1) for r in ranges)
    state=ROOT/'reports/terrain-progress.json';start=time.monotonic();done=0;written=0;bytes_total=0
    def progress(status):
        atomic(state,json.dumps(dict(status=status,pid=os.getpid(),total_tiles=total,verified_tiles=done,new_tiles=written,bytes=bytes_total,elapsed_s=round(time.monotonic()-start,1)),indent=2).encode())
    progress('building-coarse-lattice')
    with rasterio.Env(GDAL_CACHEMAX=160*1024*1024),rasterio.open(dp) as dem,rasterio.open(gp) as geoid:
        cache=output/'coarse.npy'
        if cache.exists():lattice=np.load(cache,allow_pickle=False)
        else:
            lattice=global_lattice(dem,geoid)
            with (output/'coarse.npy.partial').open('wb') as f:np.save(f,lattice,allow_pickle=False)
            os.replace(output/'coarse.npy.partial',cache)
        assert lattice.shape==(2**COARSE*(N-1)+1,2**(COARSE+1)*(N-1)+1) and np.isfinite(lattice).all()
        for z,r in enumerate(ranges):
            for y in range(r['startY'],r['endY']+1):
                for x in range(r['startX'],r['endX']+1):
                    dest=output/str(z)/str(x)/f'{y}.terrain';dest.parent.mkdir(parents=True,exist_ok=True)
                    if dest.exists():decode_mesh(gzip.decompress(dest.read_bytes()))
                    else:
                        bounds=tile_bounds(z,x,y);h=coarse_grid(lattice,z,x,y) if z<=COARSE else fine_grid(dem,geoid,bounds)
                        data=encode_grid(bounds,h);m=decode_mesh(data)
                        if m['vertices']!=N*N or m['triangles']!=2*(N-1)**2:raise ValueError('Mesh size mismatch')
                        atomic(dest,gzip.compress(data,compresslevel=4,mtime=0));written+=1
                    done+=1;bytes_total+=dest.stat().st_size
                    if done%100==0:progress('generating')
    if done!=total:raise ValueError('Incomplete generation')
    atomic(output/'layer.json',json.dumps(layer(maxzoom),indent=2).encode())
    progress('verified-pending-browser')
    return dict(tiles=done,bytes=bytes_total,output=str(output))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('command',choices=['terrain']);p.add_argument('--maxzoom',type=int,default=9);p.add_argument('--output');a=p.parse_args()
    print(json.dumps(generate(a.maxzoom,a.output),indent=2))
