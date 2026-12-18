"""Bounded append-only receipts and atomic snapshot; no silent truncation/deletion."""
import json,os,hashlib,gzip
from pathlib import Path
from datetime import datetime,timezone
from .config import MAX_STATE_BYTES,MAX_SNAPSHOT_BYTES
from .strategies import digest

def read(path,default):
    return json.loads(path.read_text()) if path.exists() else default

def _scalar(value):
    import numpy as np
    if isinstance(value,np.generic):
        result=value.item()
        if type(result) in (str,int,float,bool):return result
    raise TypeError("Unsupported evidence value type: "+type(value).__name__)
def canonical(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False,default=_scalar).encode()
def atomic(path,x,limit=MAX_SNAPSHOT_BYTES):
    raw=canonical(x)
    if len(raw)>limit:raise RuntimeError("CAPACITY_SNAPSHOT_LIMIT")
    path.parent.mkdir(parents=True,exist_ok=True)
    t=path.with_suffix(".tmp");t.write_bytes(raw+b"\n");os.replace(t,path)

def size(root):
    return sum(p.stat().st_size for p in root.rglob("*") if p.is_file() and ".git" not in p.parts)
def capacity(root):
    if size(root)>MAX_STATE_BYTES:raise RuntimeError("CAPACITY_STOP_RETAIN_ALL_STATE")
def append_receipt(root,kind,payload):
    """Immutable content-addressed, gzip-compressed receipt. Atomic; retry idempotent."""
    capacity(root);raw=canonical(payload);identity=hashlib.sha256(raw).hexdigest()
    d=root/"evidence"/kind;d.mkdir(parents=True,exist_ok=True)
    path=d/(identity+".json.gz");encoded=gzip.compress(raw,mtime=0)
    if path.exists():
        if gzip.decompress(path.read_bytes())!=raw:raise RuntimeError("RECEIPT_COLLISION")
    else:
        if size(root)+len(encoded)>MAX_STATE_BYTES:raise RuntimeError("CAPACITY_STOP_RETAIN_ALL_STATE")
        tmp=path.with_suffix(".tmp");tmp.write_bytes(encoded);os.replace(tmp,path)
    return identity

def verified_receipts(root,kind):
    for p in sorted((root/"evidence"/kind).glob("*.json.gz")):
        raw=gzip.decompress(p.read_bytes())
        if hashlib.sha256(raw).hexdigest()!=p.name.split(".")[0]:raise RuntimeError("RECEIPT_CORRUPT")
        yield json.loads(raw)

def initial():
    return {"schema":1,"cursor":0,"cells":{},"locks":{},"open_paper":{},"paper_summary":{},"health":{}}
