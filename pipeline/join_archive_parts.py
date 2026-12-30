"""Join validated parts into an offline archive; never extracts or overwrites files."""
import hashlib,json
from pathlib import Path
root=Path(__file__).resolve().parent
m=json.loads((root/"data-archive-manifest.json").read_text(encoding="utf8"))
target=root/m["name"]
if target.exists():raise SystemExit("Archive already exists; refusing overwrite")
for d in m["parts"]:
    p=root/d["name"]
    with p.open("rb") as f:
        if p.stat().st_size!=d["bytes"] or hashlib.file_digest(f,"sha256").hexdigest()!=d["sha256"]:raise SystemExit("Bad part: "+p.name)
h=hashlib.sha256()
with target.open("xb") as out:
    for d in m["parts"]:
        with (root/d["name"]).open("rb") as f:
            while chunk:=f.read(1024*1024):h.update(chunk);out.write(chunk)
if h.hexdigest()!=m["archive_sha256"]:raise SystemExit("Whole archive mismatch; preserve for diagnosis")
print("Verified:",target)
