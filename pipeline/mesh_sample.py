"""Independently calculate quantized-mesh triangle height, not a source pixel."""
import json
import numpy as np
from pipeline.terrain import decode_mesh,tile_bounds
from pipeline.validate import REGIONS,read,tile_at

def interpolate(m,bounds,lon,lat):
    west,south,east,north=bounds
    q=np.asarray(m["quantized"][:2].T,dtype=np.float64)
    p=np.array([(lon-west)/(east-west)*32767,(lat-south)/(north-south)*32767])
    t=m["indices"]
    tri=q[t]
    a=tri[:,0]; b=tri[:,1]-a; c=tri[:,2]-a; d=p-a
    den=b[:,0]*c[:,1]-b[:,1]*c[:,0]
    with np.errstate(divide="ignore",invalid="ignore"):
        u=(d[:,0]*c[:,1]-d[:,1]*c[:,0])/den
        v=(b[:,0]*d[:,1]-b[:,1]*d[:,0])/den
    matches=np.flatnonzero((u>=-1e-8)&(v>=-1e-8)&(u+v<=1+1e-8))
    if not len(matches):raise ValueError("Point outside decoded triangles")
    i=matches[0];y=np.asarray(m["height"])[t[i]]
    return float(y[0]*(1-u[i]-v[i])+y[1]*u[i]+y[2]*v[i])

def samples():
    out=[]
    for name,lon,lat in REGIONS:
        t=tile_at(9,lon,lat);m=read(t)
        out.append(dict(name=name,lon=lon,lat=lat,tile=t,mesh_ellipsoid_m=interpolate(m,tile_bounds(*t),lon,lat)))
    return out
if __name__=="__main__":print(json.dumps(samples(),indent=2))
