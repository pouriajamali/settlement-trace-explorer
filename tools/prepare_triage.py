"""Verify/copy existing licensed assets into G2; no downloads or G1 writes."""
import hashlib
import json
from pathlib import Path
import shutil
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[1]
MODEL='SmolLM2-135M-Instruct-Q4_K_M.gguf'
MODEL_HASH='2e8040ceae7815abe0dcb3540b9995eaa1fa0d2ca9e797d0a635ae4433c68c2d'
ENGINE_HASH='e00a9d36b67edec629ed2649e6cf34f3ebcc46aeafc65377e2b85ddb60a8e75d'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    source=Path(sys.argv[1]).resolve();destination=ROOT/'.local/ai'
    if destination.exists():raise SystemExit('Fresh G2 asset directory required')
    model=source/MODEL;archive=source/'llama-b12777-bin-win-cpu-x64.zip'
    if sha(model)!=MODEL_HASH or sha(archive)!=ENGINE_HASH:raise SystemExit('Asset pin mismatch')
    destination.mkdir();shutil.copy2(model,destination/MODEL)
    with zipfile.ZipFile(archive) as z:
        infos=z.infolist()
        if len(infos)>300 or sum(i.file_size for i in infos)>512*1024*1024:raise SystemExit('Archive bounds')
        for i in infos:
            p=Path(i.filename)
            if p.is_absolute() or '..' in p.parts or ':' in i.filename or '\\' in i.filename:raise SystemExit('Archive path')
        z.extractall(destination/'engine')
    inventory=[dict(path=p.relative_to(destination).as_posix(),sha256=sha(p),bytes=p.stat().st_size) for p in sorted(destination.rglob('*')) if p.is_file()]
    (destination/'assets.json').write_text(json.dumps(dict(modelSha256=MODEL_HASH,engineArchiveSha256=ENGINE_HASH,modelLicense='Apache-2.0',engineLicense='MIT',copiedReadOnly=True,files=inventory),indent=2)+'\n')
    print(json.dumps(dict(copiedFiles=len(inventory),modelSha256=sha(destination/MODEL))))
if __name__=='__main__':main()
