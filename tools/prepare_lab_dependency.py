"""Verify the pinned publisher signature/archive, inspect all members, extract once.
No downloads, installations, SDK rebuilds or changes to upstream files.
"""
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[1]
if not __debug__:raise SystemExit('Optimized Python mode is unsupported; verification assertions must remain enabled.')
lock=json.loads((ROOT/'profiles/lab-dependency.lock.json').read_text(encoding='utf8'))
def sha(data):return hashlib.sha256(data).hexdigest()
def prepare(downloads:Path,destination:Path):
    downloads=downloads.resolve(); destination=destination.resolve()
    assert destination.is_relative_to(ROOT.resolve()), 'Destination outside project'
    assert not destination.exists(), 'Use a fresh extraction directory'
    key=downloads/'SIGNING-PUBLIC-KEY.pub'
    fingerprint=subprocess.check_output(['ssh-keygen','-lf',str(key)],text=True).split()[1]
    assert fingerprint==lock['signingFingerprint'], 'Signing key fingerprint mismatch'
    signers=downloads/'g2-allowed-signers'
    with signers.open('x',encoding='utf8',newline='\n') as f:f.write('pouriajamali '+key.read_text().strip()+'\n')
    sums=(downloads/'SHA256SUMS.txt').read_bytes()
    signature=subprocess.run(['ssh-keygen','-Y','verify','-f',str(signers),'-I','pouriajamali','-n','file','-s',str(downloads/'SHA256SUMS.txt.sig')],input=sums,capture_output=True,timeout=15)
    assert signature.returncode==0, 'Checksum signature verification failed: '+signature.stderr.decode(errors='replace')
    expected=[line.split()[0] for line in sums.decode('ascii').splitlines() if line.split()[1]==lock['archive']]
    assert expected==[lock['archiveSha256']], 'Archive absent/duplicated/changed in signed manifest'
    archive=downloads/'ledger-win-x64.zip'
    assert sha(archive.read_bytes())==lock['archiveSha256'], 'Archive checksum mismatch'
    with zipfile.ZipFile(archive) as z:
        infos=z.infolist(); assert len(infos)<=1000 and sum(i.file_size for i in infos)<=256*1024*1024
        prefix=lock['archive'][:-4]+'/'
        paths=[]
        for i in infos:
            n=i.filename
            assert n.startswith(prefix) and '\\' not in n and ':' not in n and not n.endswith('/'), 'Unexpected archive entry'
            rel=PurePosixPath(n[len(prefix):])
            assert rel.parts and '..' not in rel.parts and not rel.is_absolute() and len(str(rel))<=240
            assert not stat.S_ISLNK(i.external_attr>>16), 'Archive symlink refused'
            paths.append(str(rel))
        assert len(set(x.casefold() for x in paths))==len(paths), 'Colliding archive paths'
        manifest=json.loads(z.read(prefix+'BUILD-MANIFEST.json'))
        assert manifest['sourceCommit']==lock['sourceCommit'] and manifest['sourceTree']==lock['manifestSourceTree']
        assert manifest['rid']=='win-x64' and manifest['selfContained'] is True
        declared={f['path']:f for f in manifest['files']}
        assert set(paths)==set(declared)|{'BUILD-MANIFEST.json'}, 'Manifest inventory mismatch'
        for path,entry in declared.items():
            data=z.read(prefix+path)
            assert len(data)==entry['bytes'] and sha(data)==entry['sha256'], 'Member digest mismatch: '+path
        assert declared['ledger.exe']['sha256']==lock['executableSha256']
        assert declared['ledger.dll']['sha256']==lock['assemblySha256']
        destination.mkdir(parents=True)
        for i,path in zip(infos,paths):
            target=destination.joinpath(*PurePosixPath(path).parts)
            assert target.resolve().is_relative_to(destination)
            target.parent.mkdir(parents=True,exist_ok=True)
            with target.open('xb') as f:f.write(z.read(i))
    report=dict(schema='g2-lab-artifact-verification-v1',signatureVerified=True,fingerprint=fingerprint,
        archiveSha256=lock['archiveSha256'],sourceCommit=lock['sourceCommit'],members=len(paths),manifestMembers=len(declared),
        extractedRoot=str(destination),trustLimit=lock['trustLimit'],baselineSourceModified=False)
    (destination/'G2-VERIFICATION.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8',newline='\n')
    print(json.dumps(report,indent=2))

if __name__=='__main__':
    if len(sys.argv)!=3:raise SystemExit('Usage: prepare_lab_dependency.py downloads-directory fresh-extraction-directory')
    prepare(Path(sys.argv[1]),Path(sys.argv[2]))
