"""Freeze a source/contract manifest. No upload, CI, secrets or binary package."""
import hashlib
import json
from pathlib import Path

root=Path(__file__).resolve().parents[1]
package=root/'contracts/cmp02-v1'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
files=[p for p in package.rglob('*') if p.is_file() and p.name not in ('manifest.json','manifest.sha256')]
if sum(p.stat().st_size for p in files)>1024*1024:raise RuntimeError('Contract package cap')
manifest=dict(schema='cmp02-contract-manifest-v1',profile='lab-budget-recovery-v1',version='1.0',unit='LAB',scale=2,
    producerSource=dict(path='adapters/lab_budget.py',sha256=sha(root/'adapters/lab_budget.py')),
    nativeDependency=dict(repository='pouriajamali/financial-reconciliation-ledger',tag='v0.1.0-preview.3',
      sourceCommit='36cfa2f042a50b2bffa9680dca09dd1d311fa430',archiveSha256='91e7bcf8f6b2e3c2480179123623b544837dc356f5719e67677870a2367b668a'),
    files=[dict(path=p.relative_to(package).as_posix(),bytes=p.stat().st_size,sha256=sha(p)) for p in sorted(files)],
    compatibility=dict(G2LocalPythonCLI='tested',G2LocalCSharpConsumer='tested',G3='not-adopted-or-tested',G6='not-adopted-or-tested'),
    scope='Synthetic local LAB policy/journal coordinator; separate transactions, no cross-file atomicity or live payment.')
(package/'manifest.json').write_text(json.dumps(manifest,sort_keys=True,indent=2)+'\n',encoding='utf8',newline='\n')
manifest_hash=sha(package/'manifest.json')
(package/'manifest.sha256').write_text(manifest_hash+'  manifest.json\n',encoding='ascii',newline='\n')
print(json.dumps(dict(manifestSha256=manifest_hash,files=len(files),bytes=sum(p.stat().st_size for p in files))))
