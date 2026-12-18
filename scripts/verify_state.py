import sys,json,gzip,hashlib
from pathlib import Path
p=Path(sys.argv[1]);total=0
for f in p.rglob("*"):
    if f.is_file() and ".git" not in f.parts:
        total+=f.stat().st_size
        if f.stat().st_size>8*1024*1024:raise SystemExit("individual state file cap")
        if f.suffix==".json":json.loads(f.read_text())
        if f.suffix==".gz":
            raw=gzip.decompress(f.read_bytes())
            if hashlib.sha256(raw).hexdigest()!=f.name.split(".")[0]:raise SystemExit("receipt hash mismatch")
if total>96*1024*1024:raise SystemExit("state cap")
print(f"Verified state bytes {total}")
