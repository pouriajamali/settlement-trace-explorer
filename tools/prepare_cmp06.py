# Copyright (c) 2026 Pouria Jamali. SPDX-License-Identifier: MIT
"""Copy approved public G6 package and verified jose bytes into owned G2 storage.
No downloads, npm scripts, writes to G6, or changes to its source.
"""
import hashlib
import json
from pathlib import Path
import shutil
import sys
import zipfile
ROOT=Path(__file__).resolve().parents[1]
ARCHIVE_SHA='8f438d87f973211fbed93bff86773e8dedbd8e1007baab8707bad56f299f655d'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    archive,jose,inventory=map(Path,sys.argv[1:]);dest=ROOT/'.local/dependencies/cmp06'
    assert sha(archive)==ARCHIVE_SHA and not dest.exists()
    lock=json.loads(inventory.read_bytes());assert lock['version']=='6.2.18' and lock['license']=='MIT'
    for item in lock['files']:
        relative=Path(item['path']).relative_to('node_modules/jose');assert sha(jose/relative)==item['sha256']
    with zipfile.ZipFile(archive) as z:
        for i in z.infolist():
            p=Path(i.filename);assert not p.is_absolute() and '..' not in p.parts and ':' not in i.filename and '\\' not in i.filename
        assert sum(i.file_size for i in z.infolist())<4*1024*1024
        z.extractall(dest)
    manifest=json.loads((dest/'DELIVERY-MANIFEST.json').read_bytes())
    for item in manifest['files']:assert sha(dest/item['path'])==item['sha256']
    shutil.copytree(jose,dest/'node_modules/jose')
    files=[dict(path=p.relative_to(dest).as_posix(),sha256=sha(p)) for p in sorted(dest.rglob('*')) if p.is_file()]
    record=dict(schema='g2-cmp06-runtime-lock-v1',profile='vc-jws-eddsa-receipt/0.1.0',receipt='service-receipt/0.1.0',verifierReference='36f2cb3cb08e5a594cc0b34e7568f60d5cebdaa8',publicPackageCommit='940b8cd636def3bf93aa12375dfdacf469ef76df',archiveSha256=ARCHIVE_SHA,joseVersion='6.2.18',license='MIT',files=files)
    (ROOT/'profiles/cmp06-dependency.lock.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf8',newline='\n')
    print(json.dumps(dict(files=len(files),archiveSha256=ARCHIVE_SHA,verifierSha256=sha(dest/'src/profile.mjs'),contractSha256=sha(dest/'contracts/cmp06/receipt.schema.json'))))
if __name__=='__main__':main()
