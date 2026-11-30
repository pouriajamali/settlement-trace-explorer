"""Consumer wire/CLI readback checks over the already-created actual store.
Does not recreate the journal or mutate any completed decision.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from adapters.lab_budget import parse_intent, BudgetError

run_name=sys.argv[1] if len(sys.argv)==2 else 'budget-20261130-final'
if not run_name.startswith('budget-20261130') or not run_name.replace('-','').isalnum():raise RuntimeError('Owned run name required')
out=ROOT/'artifacts'/run_name
package=ROOT/'contracts/cmp02-v1'
bundle=json.loads((package/'examples/positive-negative-transcript.json').read_text(encoding='utf8'))
base=bundle['reserveIntent'];checks=[]
def check(name,ok):
    if not ok:raise AssertionError(name)
    checks.append(name)
changes=[('old-profile',dict(profile='lab-service-credit-journal-v1'),'PROFILE_UNIT'),
    ('wrong-unit',dict(unit='USD'),'PROFILE_UNIT'),('wrong-scale',dict(scale=6),'PROFILE_UNIT'),
    ('string-amount',dict(amountMinor='125'),'AMOUNT'),('float-amount',dict(amountMinor=125.0),'AMOUNT'),
    ('boolean-amount',dict(amountMinor=True),'AMOUNT'),('zero-reserve',dict(amountMinor=0),'OPERATION_AMOUNT'),
    ('nonzero-commit',dict(operation='commit'),'OPERATION_AMOUNT'),('extra-field',dict(extra='field'),'INTENT_SHAPE'),
    ('bad-binding',dict(bindingDigest='bad'),'BINDING_DIGEST'),('bad-id',dict(requestId=' bad'),'IDENTITY'),
    ('bad-store',dict(storeId='bad'),'STORE_ID'),('negative-amount',dict(amountMinor=-1),'INTEGER_ENCODING')]
vectors=[]
for name,change,expected in changes:
    raw=json.dumps(base|change,separators=(',',':'))
    vectors.append(dict(name=name,wireJson=raw,expectedStatus='INVALID',expectedCode=expected))
raw=json.dumps(base|dict(operation='commit',amountMinor=0),separators=(',',':')).replace('"amountMinor":0','"amountMinor":-0')
vectors.append(dict(name='negative-zero',wireJson=raw,expectedStatus='INVALID',expectedCode='INTEGER_ENCODING'))
raw=json.dumps(base,separators=(',',':')).replace('"scale":2','"scale":2,"scale":2')
vectors.append(dict(name='duplicate-key',wireJson=raw,expectedStatus='INVALID',expectedCode='DUPLICATE_PROPERTY'))
for v in vectors:
    try:parse_intent(v['wireJson'].encode())
    except BudgetError as e:check(v['name'],e.status==v['expectedStatus'] and e.code==v['expectedCode'])
    else:raise AssertionError(v['name']+' accepted')
(package/'examples/negative-wire-vectors.json').write_text(json.dumps(dict(profile='lab-budget-recovery-v1',version='1.0',vectors=vectors),indent=2)+'\n',encoding='utf8',newline='\n')

root=out/'consumer-store'
prefix=[sys.executable,str(ROOT/'tools/lab_budget_cli.py'),'--journal-cli',str(ROOT/'artifacts/package/TraceCli.dll'),
        '--prepared',str(ROOT/'.local/dependencies/ledger-prepared')]
def run(*args):return subprocess.run(prefix+list(map(str,args)),cwd=ROOT,capture_output=True,text=True,timeout=10)
r=run('status',root);check('CLI status success',r.returncode==0)
check('CLI current quota0',json.loads(r.stdout)['quota']['usedMinor']==0)
r=run('inspect',root,'commit');check('CLI inspect exact receipt',r.returncode==0 and json.loads(r.stdout)==bundle['commit'])
r=run('recover',root,'commit');check('CLI recover exact receipt',r.returncode==0 and json.loads(r.stdout)==bundle['commit'])
input_file=out/'cli-replay-intent.json';input_file.write_text(json.dumps(base),encoding='utf8')
r=run('apply',root,input_file);check('CLI same request replay',r.returncode==0 and json.loads(r.stdout)==bundle['reserve'])
check('historical quota differs from live quota',json.loads(bundle['commit']['receipt'])['quotaAtDecision']['usedMinor']==125)
input_file=out/'cli-conflict-intent.json';input_file.write_text(json.dumps(base|dict(amountMinor=126)),encoding='utf8')
r=run('apply',root,input_file);check('CLI conflict4',r.returncode==4 and json.loads(r.stderr)==dict(status='CONFLICT',code='IDENTITY_CONFLICT'))
input_file=out/'cli-invalid-intent.json';input_file.write_text(vectors[0]['wireJson'],encoding='utf8')
r=run('apply',root,input_file);check('CLI invalid2',r.returncode==2 and json.loads(r.stderr)['status']=='INVALID')
r=run('inspect',root,'missing');check('CLI missing request invalid',r.returncode==2 and json.loads(r.stderr)['code']=='REQUEST_MISSING')
for name in ['reserve','commit','rejectedRefund','refund']:
    result=bundle[name]
    check('consumer exact hash '+name,hashlib.sha256(result['receipt'].encode()).hexdigest()==result['receiptSha256'])
report=dict(schema='cmp02-contract-cli-checks-v1',checks=len(checks),failed=0,checksPassed=checks,
    negativeVectors=len(vectors),scope='G2-local parser/CLI and consumer-byte contract; no G3/G6 repository adoption')
(out/'contract-cli-result.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8',newline='\n')
print(json.dumps(report,indent=2))
