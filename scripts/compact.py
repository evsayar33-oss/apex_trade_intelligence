"""Lossless archive rotation; remove hot records only after downloading and validating release."""
import argparse,hashlib,gzip,json,os,subprocess,tempfile,zipfile
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from apex.state import atomic,read,size
from apex.strategies import digest

def run(root):
    if size(root)<24*1024*1024:return
    # Public evidence only. No raw hosted market data. Cold storage is finite too.
    paths=sorted((root/"evidence").glob("*/*.json.gz"),key=lambda p:p.stat().st_mtime)
    if not paths:return
    paths=paths[:min(1500,max(1,len(paths)//2))]
    manifest={str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    identity=digest(manifest);tag="evidence-"+identity[:24]
    index=read(root/"cold" / "index.json",[])
    if len(index)>=1000:raise RuntimeError("COLD_ARCHIVE_CAPACITY_REVIEW_REQUIRED")
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/f"{tag}.zip"
        with zipfile.ZipFile(path,"w",compression=zipfile.ZIP_STORED) as z:
            for p in paths:z.write(p,str(p.relative_to(root)))
            z.writestr("manifest.json",json.dumps(manifest,sort_keys=True))
        sha=hashlib.sha256(path.read_bytes()).hexdigest()
        repo=os.environ["GITHUB_REPOSITORY"]
        existing=subprocess.run(["gh","release","view",tag,"-R",repo],capture_output=True).returncode==0
        if not existing:
            subprocess.run(["gh","release","create",tag,str(path),"-R",repo,"--target",os.environ["GITHUB_SHA"],"--title","APEX evidence "+tag,"--notes","Content-addressed research evidence. SHA-256: "+sha],check=True)
        dest=Path(d)/"verified";dest.mkdir()
        subprocess.run(["gh","release","download",tag,"-R",repo,"--pattern",path.name,"--dir",str(dest)],check=True)
        downloaded=dest/path.name
        # ZIP timestamps may differ on retries; verify logical bytes and each entry.
        with zipfile.ZipFile(downloaded) as z:
            if json.loads(z.read("manifest.json"))!=manifest:raise RuntimeError("cold manifest mismatch")
            for name,expected in manifest.items():
                if hashlib.sha256(z.read(name)).hexdigest()!=expected:raise RuntimeError("cold content mismatch")
        if not any(x["tag"]==tag for x in index):
            index.append({"tag":tag,"file":path.name,"sha256":hashlib.sha256(downloaded.read_bytes()).hexdigest(),"receipt_count":len(paths),"manifest_digest":identity})
        from apex.restore import restore
        restore(downloaded,index,Path(d)/"restore-check")
        # Keep a canonical candidate index for duplicate prevention across cold rotation.
        ids=read(root/"cold"/"ids.json",{})
        for p in paths:
            if p.parent.name=="research":
                row=json.loads(gzip.decompress(p.read_bytes()))
                cell=row["cell"]
                known=set(ids.get(cell,[]));known.update(x["id"] for x in row["result"]["results"]);ids[cell]=sorted(known)
        atomic(root/"cold"/"ids.json",ids,limit=8*1024*1024)
        atomic(root/"cold"/"index.json",index,limit=2*1024*1024)
        for p in paths:p.unlink()
        print("Verified cold release",tag,len(paths))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",required=True);a=p.parse_args();run(Path(a.state))
