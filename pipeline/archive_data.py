"""Build a private data-only offline terrain archive from verified material.
Raw worldwide TIFFs are reproducible from NOAA URLs and SHA256 in manifests.
No external upload is performed by this script.
"""
from pathlib import Path
import zipfile,json,hashlib,io,os
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"reports/archive-data-v0.1"
PART=72*1024*1024
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def build():
    OUT.mkdir(exist_ok=True)
    dest=OUT/"china-terrain-v0.1-data.zip"
    assert not dest.exists(),"Refuse to overwrite existing archive"
    roots=["data/terrain","data/elevation","data/processed/china-dem-900m.tif","manifests/source.json","manifests/geoid.json","manifests/dem.json","reports/terrain-audit.json","reports/browser-qa/mesh-reference.json","config/terrain-900m.yaml","docs/approved-spec.md"]
    members=[]
    for root in roots:
        p=ROOT/root
        members+=sorted(f for f in p.rglob("*") if f.is_file()) if p.is_dir() else [p]
    assert all(p.is_file() for p in members)
    assert sum(f.suffix=='.terrain' for f in members)==39065
    assert sum(f.suffix=='.bin' for f in members)==792
    assert not any(f.suffix in {'.part','.tmp','.partial'} for f in members)
    with zipfile.ZipFile(dest,'x',compression=zipfile.ZIP_STORED,allowZip64=True) as z:
        for p in members:z.write(p,p.relative_to(ROOT).as_posix())
    archive_sha=digest(dest)
    with zipfile.ZipFile(dest) as z:
        assert z.testzip() is None
        assert len(z.infolist())==len(members)
        for f in members:
            with z.open(f.relative_to(ROOT).as_posix()) as data:
                assert hashlib.file_digest(data,"sha256").hexdigest()==digest(f)
    parts=[];combined=hashlib.sha256()
    with dest.open("rb") as source:
        for idx in range(1,1000):
            p=OUT/("china-terrain-v0.1-data.zip.part%03d"%idx)
            chunk=source.read(PART)
            if not chunk:break
            with p.open("xb") as f:f.write(chunk)
            combined.update(chunk);parts.append(dict(name=p.name,bytes=p.stat().st_size,sha256=digest(p)))
    assert combined.hexdigest()==archive_sha
    result=dict(name=dest.name,archive_bytes=dest.stat().st_size,archive_sha256=archive_sha,members=len(members),tile_count=39065,elevation_blocks=792,parts=parts,scope="verified offline data; raw global NOAA TIFF files not bundled, reproducible via manifest official URLs")
    (OUT/"data-archive-manifest.json").write_text(json.dumps(result,indent=2),encoding="utf8")
    print(json.dumps(result,indent=2),flush=True)
if __name__=="__main__":build()
