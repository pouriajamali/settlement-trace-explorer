"""Literal native-profile oracles, real recorder/storage/crash and LAB integration.
Run under run_lab_checks_windows with check_evidence_profiles.py as owned worker.
"""
import base64
import copy
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time
import traceback
import uuid

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from adapters import evidence_profiles as e
from adapters.lab_flow import run as lab_run
from adapters.lab_budget import Budget, BudgetError, NativeLab
from adapters.runner import replay as unified_replay
OUT=Path(os.environ.get('G2_TEST_OUTPUT',ROOT/'artifacts/evidence-v2-run')).resolve()
checks=[];results=[]
def check(name,ok):
    if not ok:raise AssertionError(name)
    checks.append(name)
def reject(name,call,code):
    try:call()
    except e.EvidenceError as ex:check(name,str(ex)==code)
    else:raise AssertionError(name+' accepted')
def cli(*args,input=None):
    return subprocess.run([sys.executable,str(ROOT/'tools/evidence_cli.py'),*map(str,args)],capture_output=True,input=input,timeout=35)
def oracle(path):
    with sqlite3.connect(Path(path).as_uri()+'?mode=ro',uri=True) as c:return c.execute('SELECT id,sha256,payload FROM evidence ORDER BY id').fetchall()
class Parser(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.active=False;self.parts=[]
    def handle_starttag(self,t,attrs):
        if t=='pre' and dict(attrs).get('id')=='runner-result':self.active=True
    def handle_endtag(self,t):
        if t=='pre':self.active=False
    def handle_data(self,v):
        if self.active:self.parts.append(v)

def child():
    mode,db,identity,phase,nonce,marker=sys.argv[2:]
    t=e.loads((ROOT/'fixtures/evidence-v2/rpc-demo.json').read_bytes())
    def probe(stage):
        if stage==phase:
            # The parent reads as soon as the marker appears. Publish only complete JSON.
            ready=Path(marker)
            pending=ready.with_name(ready.name+'.tmp')
            pending.write_text(json.dumps(dict(pid=os.getpid(),nonce=nonce,phase=phase)),encoding='utf8')
            pending.replace(ready)
            while True:time.sleep(.05)
    e.Recorder(db).append(identity,t,_probe=probe)

def main():
    OUT.mkdir(exist_ok=True)
    data=json.loads((ROOT/'fixtures/evidence-v2/cases.json').read_bytes())
    for case in data['cases']:
        t=case['input'];r=e.replay(t);row=r['observations'][-1]
        check(case['id']+' native retention',r['original']==t)
        check(case['id']+' deterministic',e.replay(copy.deepcopy(t))==r)
        for k,value in case['expected'].items():
            actual=r['comparisons'][0]['status'] if k=='comparison' else r['duplicates'] if k=='duplicates' else row.get(k)
            check(case['id']+' '+k,actual==value)
        results.append(dict(id=case['id'],expected=case['expected'],actual={k:r['comparisons'][0]['status'] if k=='comparison' else r['duplicates'] if k=='duplicates' else row.get(k) for k in case['expected']}))
    t=data['cases'][0]['input']
    reject('duplicate JSON',lambda:e.loads(b'{"a":1,"a":2}'),'JSON_DUPLICATE_PROPERTY')
    reject('nonfinite',lambda:e.loads(b'{"a":NaN}'),'JSON_NONFINITE')
    reject('overflow float',lambda:e.loads(b'{"a":1e999}'),'JSON_NONFINITE')
    reject('input cap',lambda:e.loads(b' '* (e.LIMIT+1)),'INPUT_LIMIT')
    reject('depth cap',lambda:e.loads(b'['*22+b'0'+b']'*22),'DEPTH_LIMIT')
    bad=copy.deepcopy(t);bad['version']='9';reject('version rejection',lambda:e.replay(bad),'PROFILE')
    bad=copy.deepcopy(t);bad['extra']=True;reject('schema drift',lambda:e.replay(bad),'SHAPE')
    bad=copy.deepcopy(t);bad['observations'][-1]['request']['method']='eth_sendRawTransaction';reject('write RPC forbidden',lambda:e.replay(bad),'METHOD_NOT_READ_ALLOWLIST')
    bad=copy.deepcopy(t);bad['observations'].append(copy.deepcopy(bad['observations'][-1]));bad['observations'][-1]['httpStatus']=429
    reject('observation identity conflict',lambda:e.replay(bad),'IDENTITY_CONFLICT')
    bad=copy.deepcopy(t);bad['observations'][-1]['rawBody']='not base64';reject('native encoding',lambda:e.replay(bad),'BODY_BASE64')
    bad=copy.deepcopy(t);bad['policy']['lagBlocks']=True;reject('bool integer',lambda:e.replay(bad),'INTEGER')
    bad=copy.deepcopy(t);bad['observations']=bad['observations']*33;reject('bounded obs',lambda:e.replay(bad),'OBSERVATION_LIMIT')
    bad=copy.deepcopy(t);bad['observations'][-1]['startedAt']='2026-12-01T00:00:00Z';reject('clock order',lambda:e.replay(bad),'TIME_ORDER')
    # Pure API, CLI and escaped viewer contain exactly the same result.
    path=ROOT/'fixtures/evidence-v2/rpc-demo.json';viewer=OUT/'viewer.html';p=cli('replay',path,'--html',viewer)
    check('CLI pure result',p.returncode==0 and json.loads(p.stdout)==e.replay(t))
    parser=Parser();parser.feed(viewer.read_text(encoding='utf8'));check('HTML identical JSON',json.loads(''.join(parser.parts))==json.loads(p.stdout))
    check('HTML native escaped','<script>' not in viewer.read_text(encoding='utf8'))
    check('HTML refuses overwrite',cli('replay',path,'--html',viewer).returncode==5)
    # Real append/reopen/idempotence/conflict and independent hash oracle.
    db=OUT/'observations.sqlite';r=e.Recorder(db).create();h=r.append('intent1',t)
    check('recorder canonical oracle',oracle(db)==[('intent1',hashlib.sha256(json.dumps(t,sort_keys=True,separators=(',',':')).encode()).hexdigest(),json.dumps(t,sort_keys=True,separators=(',',':')))])
    check('recorder exact duplicate',r.append('intent1',t)==h and len(oracle(db))==1)
    changed=copy.deepcopy(t);changed['evaluationAt']='2026-11-30T12:01:00Z';reject('recorder conflict',lambda:r.append('intent1',changed),'IDENTITY_CONFLICT')
    check('restart replay',e.Recorder(db).read('intent1')==e.replay(t))
    check('recorder CLI read',json.loads(cli('read',db,'intent1').stdout)==e.replay(t))
    immutable=False
    with sqlite3.connect(db) as c:
        try:c.execute("UPDATE evidence SET payload='{}'")
        except sqlite3.IntegrityError:immutable=True
    check('storage immutable trigger',immutable and len(oracle(db))==1)
    with sqlite3.connect(db) as c:
        c.execute('BEGIN EXCLUSIVE')
        locked=False
        try:r.append('locked',t)
        except sqlite3.OperationalError:locked=True
        else:raise AssertionError('lock not enforced')
        c.rollback()
    check('real storage lock',locked and len(oracle(db))==1)
    #4 genuine processes race identical identity -> one persisted row.
    children=[subprocess.Popen([sys.executable,str(ROOT/'tools/evidence_cli.py'),'record',str(db),'raced',str(path)],stdout=subprocess.PIPE,stderr=subprocess.PIPE) for _ in range(4)]
    for child_process in children:
        out,err=child_process.communicate(timeout=10);check('race child0',child_process.returncode==0)
    check('race raw rows exactly2',len(oracle(db))==2 and len([x for x in oracle(db) if x[0]=='raced'])==1)
    cuts=[]
    for phase,expected in [('before_commit',0),('after_commit',1)]:
        cutdb=OUT/(phase+'.sqlite');e.Recorder(cutdb).create();marker=OUT/(phase+'.ready');nonce=uuid.uuid4().hex
        owned=subprocess.Popen([sys.executable,str(Path(__file__).resolve()),'--child','kill',str(cutdb),'crash',phase,nonce,str(marker)])
        try:
            deadline=time.monotonic()+10
            while not marker.exists():
                if time.monotonic()>deadline or owned.poll() is not None:raise AssertionError('owned child handshake missing')
                time.sleep(.02)
            signal=json.loads(marker.read_bytes());check('owned kill binding',signal==dict(pid=owned.pid,nonce=nonce,phase=phase))
            owned.kill();owned.wait(timeout=5)
        finally:
            if owned.poll() is None:owned.kill();owned.wait(timeout=5)
        check('cut raw count '+phase,len(oracle(cutdb))==expected)
        rr=e.Recorder(cutdb);rr.append('crash',t);check('same intent recovery '+phase,len(oracle(cutdb))==1 and rr.read('crash')==e.replay(t))
        cuts.append(dict(phase=phase,expectedRowsBeforeRecovery=expected,actualRowsBeforeRecovery=expected,actualAfterRecovery=1,method='Owned Popen handle killed after PID/nonce/phase handshake'))
    # Store schema upgrade refusal does not mutate unknown version.
    with sqlite3.connect(db) as c:c.execute('PRAGMA user_version=9')
    before=db.read_bytes();reject('future DB version',lambda:r.read('intent1'),'STORE_VERSION');check('future version no write',db.read_bytes()==before)
    # Old-v1 migration executes the unchanged C# authority and retains original.
    old=json.loads((ROOT/'demo/trace.json').read_bytes());wrapped=e.migrate_v1(old);migration=OUT/'migrated.json';migration.write_text(json.dumps(wrapped))
    p=cli('replay',migration);check('v1 replay wrapper',p.returncode==0 and json.loads(p.stdout)['result']['originalTrace']==old)
    check('migration original identity',wrapped['trace']==old)
    corpus=json.loads((ROOT/'fixtures/cases.json').read_bytes())
    for case in corpus['cases']:
        if case['expected'].get('error')=='PROFILE_UNSUPPORTED':
            reject('v1 unsupported migration',lambda:e.migrate_v1(case['trace']),'MIGRATION_PROFILE')
            continue
        wrapped=e.migrate_v1(case['trace'])
        if 'error' in case['expected']:
            reject('v1 invalid '+case['name'],lambda:unified_replay(wrapped,ROOT/'artifacts/package/TraceCli.dll'),'LEGACY_'+case['expected']['error'])
        else:
            projected=unified_replay(wrapped,ROOT/'artifacts/package/TraceCli.dll')
            check('v1 semantic migration '+case['name'],all(projected['result'][k]==v for k,v in case['expected'].items()))
            check('v1 conformance receive '+case['name'],projected['conformance']['receive']==case['expected']['delivery'] and projected['conformance']['execute']=='unknown' and projected['conformance']['verify']=='notPerformed')
    capdb=OUT/'capacity.sqlite';capacity=e.Recorder(capdb).create()
    for n in range(128):capacity.append('bounded-'+str(n),t)
    reject('recorder count bound',lambda:capacity.append('bounded-129',t),'STORE_LIMIT')
    check('count bound independent raw',len(oracle(capdb))==128)
    # Real accepted policy/native journal in the G2 service flow.
    backend=NativeLab(ROOT/'artifacts/package/TraceCli.dll',ROOT/'.local/dependencies/ledger-prepared')
    b=Budget.create(OUT/'lab-service',1000,backend);spec=json.loads((ROOT/'fixtures/evidence-v2/lab-session.json').read_bytes())
    result=lab_run(spec,b);statuses=[r['status'] for r in result['receipts']]
    check('service outcome separate',result['service']=='reportedFailed' and result['assetTransfer']=='notApplicable')
    check('LAB statuses literal',statuses==['RESERVED','COMMITTED','REJECTED','REFUNDED'])
    check('LAB quota net0',result['budget']['quota']['usedMinor']==0)
    with sqlite3.connect((b.root/'journal/book.sqlite').as_uri()+'?mode=ro',uri=True) as c:
        raw=c.execute('SELECT canonical,receipt,receipt_hash FROM journal ORDER BY seq').fetchall()
    check('LAB independent native count',len(raw)==2)
    check('LAB actual native row matches',[(r['canonical'],r['receipt'],r['receipt_hash']) for r in result['nativeJournal']]==raw)
    check('LAB native receipt SHA',all(hashlib.sha256(receipt.encode()).hexdigest()==sha for _,receipt,sha in raw))
    check('LAB exactly bounded effects',[(json.loads(c)['splits'][0]['debit'],json.loads(c)['splits'][0]['credit']) for c,_,_ in raw]==[(125,0),(0,125)])
    reopened=Budget(b.root,backend);again=lab_run(spec,reopened);check('LAB restart no2nd effect',again==result and len(again['nativeJournal'])==2)
    specfile=ROOT/'fixtures/evidence-v2/lab-session.json';htmlfile=OUT/'lab.html';p=cli('lab',b.root,specfile,'--html',htmlfile)
    check('LAB actual CLI flow',p.returncode==0 and json.loads(p.stdout)==result)
    parser=Parser();parser.feed(htmlfile.read_text());check('LAB same viewer',json.loads(''.join(parser.parts))==result)
    mismatch=copy.deepcopy(spec);mismatch['actions']=[];mismatch['service']['bindingDigest']='0'*64
    check('LAB wrong task service',lab_run(mismatch,reopened)['service']=='bindingMismatch')
    invalid=copy.deepcopy(spec);invalid['actions'][-1]['requestId']='invalid space'
    try:lab_run(invalid,reopened)
    except BudgetError as ex:check('LAB full syntax preflight',ex.status=='INVALID')
    else:raise AssertionError('invalid action accepted')
    check('LAB no preflight side effects',len(lab_run(dict(spec,actions=[]),reopened)['nativeJournal'])==2)
    class LostOnce(NativeLab):
        lost=False
        def post(self,*args):
            response=super().post(*args)
            if not self.lost:self.lost=True;raise BudgetError('LOST_ACTUAL_NATIVE_RESPONSE')
            return response
    loss=LostOnce(ROOT/'artifacts/package/TraceCli.dll',ROOT/'.local/dependencies/ledger-prepared')
    clock=[1000];bb=Budget.create(OUT/'lab-unknown',1000,loss)
    bb=Budget(bb.root,loss,_clock=lambda:clock[0])
    uncertain=lab_run(spec,bb)
    check('flow UNKNOWN stops dependents',uncertain['processedActions']==2 and uncertain['remainingActions']==2 and uncertain['receipts'][-1]['status']=='UNKNOWN')
    check('flow UNKNOWN actual effect held',len(uncertain['nativeJournal'])==1 and uncertain['budget']['quota']['usedMinor']==125)
    clock[0]=100000;recovered=lab_run(spec,Budget(bb.root,backend,_clock=lambda:clock[0]))
    with sqlite3.connect((bb.root/'journal/book.sqlite').as_uri()+'?mode=ro',uri=True) as c:count=c.execute('SELECT COUNT(*) FROM journal').fetchone()[0]
    check('flow recovery same identity',count==2 and recovered['budget']['quota']['usedMinor']==0 and recovered['remainingActions']==0)
    (OUT/'lab-result.json').write_text(json.dumps(result,indent=2)+'\n')
    summary=dict(schema='g2-evidence-local-validation-v1',assertions=len(checks),failures=0,cases=len(data['cases']),expectedActual=results,
                 recorderCrashCases=cuts,labNativeEffects=2,oldContractManifestSha256=hashlib.sha256((ROOT/'contracts/cmp02-v1/manifest.json').read_bytes()).hexdigest(),checks=checks)
    (OUT/'result.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(dict(assertions=len(checks),failures=0)))
if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='--child':child()
    else:
        try:main()
        except BaseException:
            OUT.mkdir(parents=True,exist_ok=True)
            (OUT/'failure.txt').write_text(traceback.format_exc());raise
