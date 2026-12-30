"""Independent completion audit: use inventory, sidecars and full local SHA/MD5 bytes."""
from pathlib import Path
import hashlib,json,sys,collections,time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from pipeline.copernicus import DATA,LIST,select_tiles,atomic_json
from pipeline.dem import ROOT,sha
m=json.loads((ROOT/'manifests/copernicus-verified.json').read_text())
ids=set(select_tiles(LIST.read_text().splitlines()))
rows={a['id']:a for a in m['tiles']}
assert ids==set(rows) and len(ids)==m['count']==len(m['tiles'])==2730 and not m['failed']
assert m['inventory_sha256']==sha(LIST)
assert {p.stem for p in DATA.glob('*.tif')}==ids and {p.stem for p in DATA.glob('*.json')}==ids
assert not list(DATA.glob('*.part'))
totals=collections.Counter();widths=collections.Counter();minh=10000;maxh=-12000;start=time.monotonic()
for i,k in enumerate(sorted(ids)):
    a=rows[k];f=DATA/(k+'.tif');s=DATA/(k+'.json')
    assert json.loads(s.read_text())==a,k
    h=hashlib.sha256();d=hashlib.md5();n=0
    with f.open('rb') as b:
        while z:=b.read(1024*1024):
            h.update(z);d.update(z);n+=len(z)
    assert n==a['bytes'] and h.hexdigest()==a['sha256'] and d.hexdigest()==a['md5']==a['etag'],k
    assert a['height']==1200 and a['width']==(800 if a['lat']>=50 else 1200) and a['cells']==a['height']*a['width'] and a['pixel_is_point'] and a['datum']=='EGM2008',k
    totals['bytes']+=n;totals['cells']+=a['cells'];widths[a['width']]+=1
    minh=min(minh,a['min']);maxh=max(maxh,a['max'])
    if (i+1)%100==0:
        atomic_json(ROOT/'reports/source-rehash-progress.json',dict(verified=i+1,total=2730))
        time.sleep(.2)
assert totals['bytes']==m['bytes'] and totals['cells']==m['cells']
o=dict(state='complete',verified=len(ids),missing=0,total_bytes=totals['bytes'],native_cells=totals['cells'],width_count=dict(widths),verified_range_m=[minh,maxh],manifest_sha256=sha(ROOT/'manifests/copernicus-verified.json'),seconds=round(time.monotonic()-start,1))
atomic_json(ROOT/'reports/source-rehash-audit.json',o);print(json.dumps(o,indent=2))
