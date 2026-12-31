"""Deterministic source package + hash-verified fresh build directory. No upload."""
import hashlib
import json
import os
import re
from pathlib import Path, PurePosixPath
import subprocess
import sys
import zipfile
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
def sha(raw):return hashlib.sha256(raw).hexdigest()
def main():
    suffix=sys.argv[1] if len(sys.argv)==2 else ''
    if not suffix.replace('-','').isalnum():raise SystemExit('Fresh safe output suffix required')
    out=ROOT/'artifacts'/suffix;out.mkdir();source=out/'source';source.mkdir()
    paths=subprocess.check_output(['git','ls-files','--cached','--others','--exclude-standard','-z'],cwd=ROOT).decode().split('\0')
    paths=sorted(set(p for p in paths if p))
    allowed_roots={'adapters','contracts','demo','docs','evaluation','fixtures','profiles','src','tests','tools','.github'}
    allowed_files={'.gitattributes','.gitignore','Directory.Build.props','global.json','NuGet.Config','LICENSE','README.md','CONTRIBUTING.md','SECURITY.md'}
    payload={}
    for name in paths:
        p=PurePosixPath(name)
        if p.parts[0] not in allowed_roots and name not in allowed_files:raise SystemExit('Unreviewed source path: '+name)
        if '..' in p.parts or name.startswith('.github/workflows/'):raise SystemExit('Active workflow/path forbidden')
        if '/bin/' in name or '/obj/' in name:raise SystemExit('Build output in source')
        raw=(ROOT/name).read_bytes()
        if len(raw)>2*1024*1024:raise SystemExit('Source file cap')
        for forbidden in (b'-----BEGIN '+b'PRIVATE KEY-----',b'-----BEGIN '+b'OPENSSH PRIVATE KEY-----'):
            if forbidden in raw:raise SystemExit('Private marker in '+name)
        if re.search(rb'gh[pousr]_[A-Za-z0-9]{30,}',raw):raise SystemExit('Credential marker in '+name)
        payload[name]=raw
    manifest=dict(schema='g2-source-package-manifest-v1',version='0.3.0-preview.1',files=[dict(path=n,sha256=sha(raw),bytes=len(raw)) for n,raw in payload.items()],excluded='Git database,active workflows,builds,books,local dependencies/models,captured native data and private coordination content')
    payload['source-manifest.json']=(json.dumps(manifest,sort_keys=True,indent=2)+'\n').encode()
    archive=out/'settlement-trace-explorer-0.3.0-preview.1-source.zip'
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for name,raw in payload.items():
            i=zipfile.ZipInfo(name,(2026,11,30,0,0,0));i.external_attr=0o100644<<16;i.compress_type=zipfile.ZIP_DEFLATED;z.writestr(i,raw)
    with zipfile.ZipFile(archive) as z:
        for name,raw in payload.items():
            if z.read(name)!=raw:raise SystemExit('Archive readback mismatch')
            p=source/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
    for item in manifest['files']:
        if sha((source/item['path']).read_bytes())!=item['sha256']:raise SystemExit('Extraction mismatch')
    os.environ['G2_REPRO_SOURCE']=str(source)
    os.environ['G2_REPRO_NATIVE']=str(ROOT/'.local/dependencies/ledger-prepared')
    from tools.run_lab_checks_windows import main as bounded
    proofs=[];stages=[]
    # Sequential component jobs retain the existing 2CPU/2GiB/32-process/180s
    # limits. The full pipeline is not claimed to fit one 180-second job.
    for stage in ('build','timeline','trace','evidence','journal','budget','wire'):
        os.environ['G2_REPRO_STAGE']=stage
        name=suffix+'-proof-'+stage
        bounded('check_clean_reproduction.py',name)
        proofs.append(str(ROOT/'artifacts'/name/'job-proof.json'))
        stages.append(json.loads((ROOT/'artifacts'/name/'result.json').read_bytes()))
    results={name:json.loads((source/'artifacts'/path).read_bytes()) for name,path in dict(timeline='timeline-clean/result.json',trace='verification.json',evidence='evidence-clean/result.json',journal='journal-clean/adapter-result.json',budget='budget-20261130-clean/budget-result.json').items()}
    aggregate=ROOT/'artifacts'/(suffix+'-proof');aggregate.mkdir()
    report=dict(schema='g2-clean-reproduction-validation-v1',stages=stages,commands=[c for s in stages for c in s['commands']],results=results,jobProofs=proofs,sourceUnchangedAfterTests=all(s['sourceUnchangedAfterTests'] for s in stages),contractFixtureRestored=all(s['contractFixtureRestored'] for s in stages),newCI=0,newNetworkRequests=0)
    (aggregate/'result.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
    record=dict(schema='g2-clean-reproduction-package-v1',archive=archive.name,sha256=sha(archive.read_bytes()),sourceManifestSha256=sha(payload['source-manifest.json']),files=len(manifest['files']),source=str(source),proof=str(aggregate/'result.json'),jobProofs=proofs)
    (out/'package-result.json').write_text(json.dumps(record,indent=2)+'\n');print(json.dumps(record))
if __name__=='__main__':main()
