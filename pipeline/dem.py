"""Deterministic DEM grid verification and crop via installed GDAL."""
import argparse, hashlib, json, math, os, shutil, subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
CONFIG=ROOT/'config'/'terrain-900m.yaml'
def expected_grid(region, arc_seconds):
    step=arc_seconds/3600
    sizes=((region['east']-region['west'])/step,(region['north']-region['south'])/step)
    if any(x<=0 or not math.isclose(x,round(x),abs_tol=1e-7) for x in sizes):
        raise ValueError('Bounds do not align with resolution')
    return tuple(round(x) for x in sizes)
def validate_grid(info,region,arc_seconds):
    if tuple(info['size'])!=expected_grid(region,arc_seconds):raise ValueError('Grid dimensions mismatch')
    step=arc_seconds/3600
    expected=(region['west'],step,0,region['north'],0,-step)
    if any(not math.isclose(x,y,rel_tol=0,abs_tol=1e-8) for x,y in zip(info['geoTransform'],expected,strict=True)):raise ValueError('Grid transform mismatch')
    wkt=info.get('coordinateSystem',{}).get('wkt','')
    # NOAA uses EPSG:9518 (compound WGS84 + EGM2008), whose child WKT
    # may not contain independent EPSG identifiers. Never accept an arbitrary
    # vertical datum merely because its horizontal component is WGS84.
    if wkt.startswith('COMPOUNDCRS['):
        valid=('GEOGCRS["WGS 84"' in wkt and 'VERTCRS["EGM2008 height"' in wkt and wkt.rstrip().endswith('ID["EPSG",9518]]'))
    else:
        valid=wkt.startswith('GEOGCRS[') and wkt.rstrip().endswith('ID["EPSG",4326]]')
    if not valid:raise ValueError('Expected geographic WGS84 or EPSG:9518 compound CRS')
    if len(info['bands'])!=1 or info['bands'][0]['type']!='Float32':raise ValueError('Expected single Float32 elevation band')
def tool(name):
    explicit=os.environ.get('CHINA_TERRAIN_GDAL_BIN')
    if explicit:
        p=Path(explicit)/(name+'.exe' if os.name=='nt' else name)
        if p.is_file():return str(p)
    t=shutil.which(name)
    if t:return t
    if os.name=='nt':
        candidates=sorted(Path(os.environ.get('ProgramFiles',r'C:\Program Files')).glob('QGIS */bin/'+name+'.exe'),reverse=True)
        if candidates:return str(candidates[0])
    raise RuntimeError(f'Missing GDAL tool: {name}')
def run(args):
    r=subprocess.run(args,check=True,capture_output=True,text=True,encoding='utf8',errors='replace')
    return r.stdout
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def info(path,stats=False):
    return json.loads(run([tool('gdalinfo'),'-json']+(['-stats'] if stats else [])+[str(path)]))
def config():
    return json.loads(CONFIG.read_text(encoding='utf-8-sig'))
def doctor():
    c=config()
    result={'gdal':run([tool('gdalinfo'),'--version']).strip(),'expected_crop_dimensions':expected_grid(c['region'],c['source']['resolution_arc_seconds']),'disk_free_bytes':shutil.disk_usage(ROOT).free,'raw_path':str(ROOT/'data/raw/etopo-2022-30s.tif')}
    return result
def preprocess():
    c=config();s=c['source'];r=c['region']
    raw=ROOT/'data/raw/etopo-2022-30s.tif';source_manifest=ROOT/'manifests/source.json'
    m=json.loads(source_manifest.read_text(encoding='utf-8-sig'))
    if raw.stat().st_size!=s['expected_bytes'] or sha(raw)!=m['sha256']:raise ValueError('Source hash/size verification failed')
    source_info=info(raw)
    validate_grid(source_info,{'west':-180,'east':180,'south':-90,'north':90},s['resolution_arc_seconds'])
    dest=ROOT/'data/processed/china-dem-900m.tif';dest.parent.mkdir(parents=True,exist_ok=True)
    report=ROOT/'reports/dem-info.json';pmanifest=ROOT/'manifests/dem.json'
    if dest.exists():
        pm=json.loads(pmanifest.read_text(encoding='utf-8-sig'))
        if sha(dest)!=pm['sha256'] or pm['source_sha256']!=m['sha256'] or pm['region']!=r:raise ValueError('Existing crop mismatch, preserve for inspection')
    else:
        tmp=dest.with_name(dest.stem+'.partial.tif')
        if tmp.exists():raise ValueError('Existing partial crop, inspect before retry')
        run([tool('gdal_translate'),'-projwin',str(r['west']),str(r['north']),str(r['east']),str(r['south']),'-of','GTiff','-co','COMPRESS=DEFLATE','-co','TILED=YES',str(raw),str(tmp)])
        validate_grid(info(tmp),r,s['resolution_arc_seconds'])
        tmp.rename(dest)
    actual=info(dest,stats=True);validate_grid(actual,r,s['resolution_arc_seconds'])
    pmanifest.write_text(json.dumps({'sha256':sha(dest),'bytes':dest.stat().st_size,'source_sha256':m['sha256'],'region':r,'dimensions':actual['size'],'vertical_reference':s['vertical_crs']},indent=2),encoding='utf8')
    report.write_text(json.dumps({'source_grid':source_info,'crop_grid':actual},indent=2),encoding='utf8')
    return {'crop':str(dest),'dimensions':actual['size'],'bytes':dest.stat().st_size,'stats':actual['bands'][0].get('metadata',{})}
def main():
    p=argparse.ArgumentParser();p.add_argument('command',choices=['doctor','preprocess']);a=p.parse_args()
    print(json.dumps(doctor() if a.command=='doctor' else preprocess(),indent=2))
if __name__=='__main__':main()
