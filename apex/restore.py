"""Verify a cold release against its pinned state index before extracting to a new directory."""
import hashlib,json,gzip,zipfile,re
from pathlib import Path
from .strategies import digest

def restore(path,index,dest):
    record=next(x for x in index if x["file"]==path.name)
    if path.stat().st_size>110*1024**2 or hashlib.sha256(path.read_bytes()).hexdigest()!=record["sha256"]:
        raise ValueError("archive checksum")
    with zipfile.ZipFile(path) as z:
        manifest=json.loads(z.read("manifest.json"))
        if digest(manifest)!=record["manifest_digest"] or len(manifest)!=record["receipt_count"]:raise ValueError("manifest")
        if len(z.namelist())!=len(manifest)+1 or set(z.namelist())!=set(manifest)|{"manifest.json"}:raise ValueError("members")
        for name,expected in manifest.items():
            if not re.fullmatch(r"evidence/[a-z_]+/[0-9a-f]{64}\.json\.gz",name):raise ValueError("path")
            data=z.read(name)
            if hashlib.sha256(data).hexdigest()!=expected:raise ValueError("member")
            raw=gzip.decompress(data)
            if hashlib.sha256(raw).hexdigest()!=Path(name).name.split(".")[0]:raise ValueError("receipt")
            json.loads(raw)
        dest.mkdir(exist_ok=False)
        for name in manifest:
            p=dest/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(z.read(name))
if __name__=="__main__":
    import sys
    archive,index,dest=map(Path,sys.argv[1:])
    restore(archive,json.loads(index.read_text()),dest)
