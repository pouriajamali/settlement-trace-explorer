"""Predeclared protocol tests against REAL control SQLite + pinned native journal.
All children are owned descendants of G2's kernel-limited test worker. Fault hooks
exist only here, not in the consumer CLI. Raw SQL observations are independent
of the coordinator's quota/status methods.
"""
import ctypes as C
from ctypes import wintypes as W
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time
import traceback
import uuid

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from adapters.lab_budget import Budget, BudgetError, NativeLab, PROFILE, VERSION, canonical, parse_intent

OUT=Path(os.environ.get('G2_TEST_OUTPUT',str(ROOT/'artifacts/budget-20261130'))).resolve()
if not OUT.is_relative_to((ROOT/'artifacts').resolve()):raise RuntimeError('Output outside project')
BACKEND=NativeLab(ROOT/'artifacts/package/TraceCli.dll',ROOT/'.local/dependencies/ledger-prepared')
BIND='a'*64
checks=[]; cases=[]; processes=[]

def check(name,value):
    if not value:raise AssertionError(name)
    checks.append(name)

def encode(i):return json.dumps(i).encode('utf8')

def intent(b,request,op,reservation,amount=0,**changes):
    return dict(profile=PROFILE,version=VERSION,storeId=b.meta['store_id'],requestId=request,
        operation=op,reservationId=reservation,amountMinor=amount,unit='LAB',scale=2,bindingDigest=BIND)|changes

def apply(b,*args,drive=True,**kw):return b.apply(encode(intent(b,*args,**kw)),drive=drive)

def oracle(root):
    root=Path(root)
    with sqlite3.connect((root/'budget.sqlite').as_uri()+'?mode=ro',uri=True) as c:
        reservations=c.execute('SELECT id,amount,state,binding FROM reservations ORDER BY id').fetchall()
        effects=c.execute('SELECT id,kind,reservation_id,amount,phase,fence,native_id,native_receipt,native_hash FROM effects ORDER BY id').fetchall()
        requests=c.execute('SELECT id,canonical,digest,receipt,receipt_hash FROM requests ORDER BY id').fetchall()
        cap=c.execute('SELECT cap FROM metadata').fetchone()[0]
    with sqlite3.connect((root/'journal/book.sqlite').as_uri()+'?mode=ro',uri=True) as n:
        journal=n.execute('SELECT seq,request_id,canonical,receipt,receipt_hash FROM journal ORDER BY seq').fetchall()
        splits=n.execute('SELECT seq,account,debit,credit FROM splits ORDER BY seq,account').fetchall()
    held=sum(r[1] for r in reservations if r[2] in ('RESERVED','COMMIT_PENDING'))
    gross=sum(r[1] for r in reservations if r[2]=='COMMITTED')
    refunded=sum(e[3] for e in effects if e[1]=='refund' and e[4]=='DONE')
    pending=sum(e[3] for e in effects if e[1]=='refund' and e[4]=='PENDING')
    return dict(reservations=reservations,effects=effects,requests=requests,journal=journal,splits=splits,
                held=held,net=gross-refunded,pending=pending,used=held+gross-refunded,cap=cap)

def invariant(name,b):
    o=oracle(b.root)
    check(name+' cap',0<=o['used']<=o['cap'])
    for r in o['reservations']:
        refunds=sum(e[3] for e in o['effects'] if e[1]=='refund' and e[2]==r[0])
        check(name+' cumulative-refund '+r[0],refunds<=r[1])
    return o

def new(name,cap=1000):return Budget.create(OUT/name,cap,BACKEND)

def error(name,fn,code,status=None):
    try:fn()
    except BudgetError as e:
        check(name,e.code==code and (status is None or e.status==status));return
    raise AssertionError(name+' unexpectedly accepted')

def child(args):
    p=subprocess.Popen([sys.executable,str(Path(__file__).resolve()),*map(str,args)],cwd=ROOT,
        stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    processes.append(p);return p

def wait_file(path,p,timeout=15):
    deadline=time.monotonic()+timeout
    while not path.exists():
        if p.poll() is not None:
            out,err=p.communicate();raise AssertionError('child exited before handshake '+out+err)
        if time.monotonic()>deadline:raise TimeoutError('owned child handshake')
        time.sleep(.01)

def read_ack(path,p,timeout=15):
    # Atomic publication prevents partial JSON; Windows can still briefly deny
    # opening a newly renamed file. Keep the same bounded handshake deadline.
    deadline=time.monotonic()+timeout
    while True:
        if p.poll() is not None:
            out,err=p.communicate();raise AssertionError('child exited before readable handshake '+out+err)
        try:return json.loads(path.read_text(encoding='utf8'))
        except (FileNotFoundError,PermissionError):
            if time.monotonic()>deadline:raise TimeoutError('owned child readable handshake')
            time.sleep(.01)

def race(b,name,items,drive=False):
    barrier=OUT/('race-'+name);barrier.mkdir()
    if drive:(barrier/'DRIVE').write_text('drive',encoding='ascii')
    children=[]
    for slot,i in enumerate(items):
        path=barrier/(str(slot)+'.json');path.write_text(json.dumps(i),encoding='utf8')
        p=child(['--race',b.root,path,barrier]);children.append((p,path.stem))
    for p,rid in children:wait_file(barrier/(rid+'.ready'),p)
    (barrier/'GO').write_text('go',encoding='ascii')
    result=[]
    for p,rid in children:
        out,err=p.communicate(timeout=35)
        check(name+' worker exit '+rid,p.returncode==0)
        result.append(json.loads(out))
    return result

def child_mode():
    mode=sys.argv[1]
    if mode=='--race':
        root,path,barrier=map(Path,sys.argv[2:5]);b=Budget(root,BACKEND)
        (barrier/(path.stem+'.ready')).write_text(str(os.getpid()),encoding='ascii')
        deadline=time.monotonic()+20
        while not (barrier/'GO').exists():
            if time.monotonic()>deadline:raise TimeoutError('race gate')
            time.sleep(.005)
        try:r=b.apply(path.read_bytes(),drive=(barrier/'DRIVE').exists())
        except BudgetError as e:r=dict(status=e.status,code=e.code)
        print(json.dumps(r));return
    if mode in ('--crash','--late'):
        root,path,stage,folder,nonce=sys.argv[2:7];folder=Path(folder)
        def probe(actual):
            if actual==stage:
                ack=dict(stage=actual,pid=os.getpid(),nonce=nonce)
                # The parent reads as soon as the marker appears. Publish only complete JSON.
                ready=(folder/'ACK')
                pending=ready.with_name(ready.name+'.tmp')
                pending.write_text(json.dumps(ack),encoding='utf8')
                pending.replace(ready)
                deadline=time.monotonic()+30
                while not (folder/'RELEASE').exists():
                    if time.monotonic()>deadline:raise TimeoutError('owned phase gate')
                    time.sleep(.01)
        b=Budget(root,BACKEND,_clock=lambda:1000,_probe=probe)
        print(json.dumps(b.apply(Path(path).read_bytes())))
        return
    raise RuntimeError('unsupported child mode')

def main():
    if not __debug__ or sys.platform!='win32':raise RuntimeError('bounded Windows worker required')
    k=C.WinDLL('kernel32',use_last_error=True);k.GetCurrentProcess.restype=W.HANDLE
    k.IsProcessInJob.argtypes=[W.HANDLE,W.HANDLE,C.POINTER(W.BOOL)];k.IsProcessInJob.restype=W.BOOL
    member=W.BOOL()
    check('actual worker job membership',bool(k.IsProcessInJob(k.GetCurrentProcess(),None,C.byref(member))) and bool(member.value))

    b=new('reserve-race')
    items=[intent(b,f'race-{n}','reserve',f'R-{n}',600) for n in range(8)]
    outcomes=race(b,'reserve',items)
    accepted=[(i,r) for i,r in zip(items,outcomes) if r['status']=='RESERVED']
    check('8-process cap race exactly one accepted',len(accepted)==1)
    check('8-process cap race seven saved denials',sum(r['status']=='REJECTED' for r in outcomes)==7)
    o=invariant('reserve race',b);check('race raw held600',o['held']==600 and len(o['journal'])==0)
    first_i,first_r=accepted[0]
    repeated=b.apply(json.dumps(dict(reversed(list(first_i.items())))).encode())
    check('canonical reorder exact receipt',repeated==first_r)
    check('independent canonical digest',json.loads(first_r['receipt'])['requestDigest']==hashlib.sha256(json.dumps(first_i,sort_keys=True,separators=(',',':')).encode()).hexdigest())
    error('identity amount conflict',lambda:b.apply(encode(first_i|dict(amountMinor=601))),'IDENTITY_CONFLICT','CONFLICT')
    error('identity binding conflict',lambda:b.apply(encode(first_i|dict(bindingDigest='b'*64))),'IDENTITY_CONFLICT','CONFLICT')
    check('reserve remaining400',apply(b,'second','reserve','second-R',400)['status']=='RESERVED')
    check('overcap one denied',apply(b,'over','reserve','over-R',1)['status']=='REJECTED')
    check('release original600',apply(b,'release','release',first_i['reservationId'])['status']=='RELEASED')
    check('commit remaining400',apply(b,'commit','commit','second-R')['status']=='COMMITTED')
    check('committed raw net400',invariant('commit400',b)['net']==400)
    check('release committed denied',apply(b,'bad-release','release','second-R')['status']=='REJECTED')
    denied=b.apply(encode(items[next(n for n,r in enumerate(outcomes) if r['status']=='REJECTED')]))
    check('saved denial does not change after budget frees',denied['status']=='REJECTED')
    cases.append(dict(name='reserve-race',workers=8,expectedAccepted=1,actualAccepted=len(accepted),usedMinor=400))

    d=new('duplicate-commit');apply(d,'reserve','reserve','R',600)
    same=intent(d,'same-effect','commit','R')
    results=race(d,'duplicate-commit',[same]*4,drive=True)
    check('duplicate workers return committed or unknown',all(r['status'] in ('COMMITTED','UNKNOWN') for r in results))
    check('at least one duplicate worker completes',any(r['status']=='COMMITTED' for r in results))
    resolved=d.recover('same-effect')
    check('duplicate workers exactly one native effect',len(oracle(d.root)['journal'])==1)
    check('all completed duplicate receipts identical',all(r==resolved for r in results if r['status']=='COMMITTED'))
    check('inspect exact saved receipt',d.inspect('same-effect')==resolved)
    cases.append(dict(name='duplicate-commit-race',workers=4,nativeEffects=1))

    a=new('release-commit-race');apply(a,'reserve','reserve','R',200)
    rr=race(a,'release-commit',[intent(a,'release','release','R'),intent(a,'commit','commit','R')])
    check('release versus commit has one admission',sum(r['status']!='REJECTED' for r in rr)==1)
    if rr[1]['status']=='UNKNOWN':
        check('winning commit recoverable',a.recover('commit')['status']=='COMMITTED')
    o=invariant('release commit race',a)
    check('release commit effect totals',o['used'] in (0,200) and len(o['journal'])==(1 if o['used']==200 else 0))
    cases.append(dict(name='release-commit-race',workers=2,usedMinor=o['used'],nativeEffects=len(o['journal'])))

    # Refund allocation includes pending requests, not just completed journal posts.
    f=new('refund-race');apply(f,'r','reserve','eligible',400);apply(f,'c','commit','eligible')
    refunds=[intent(f,f'F-{n}','refund','eligible',250) for n in range(4)]
    outcomes=race(f,'refund',refunds)
    pending=[i for i,r in zip(refunds,outcomes) if r['status']=='UNKNOWN']
    check('refund race one pending allocation',len(pending)==1)
    check('refund race three denials',sum(r['status']=='REJECTED' for r in outcomes)==3)
    o=invariant('pending refund',f);check('pending refund cannot free credit',o['used']==400 and o['pending']==250)
    check('eligible refund250 finalized',f.recover(pending[0]['requestId'])['status']=='REFUNDED')
    check('refund151 over remaining150 denied',apply(f,'too-much','refund','eligible',151)['status']=='REJECTED')
    check('refund remaining150',apply(f,'last','refund','eligible',150)['status']=='REFUNDED')
    check('fully refunded quota zero',invariant('fully refunded',f)['used']==0)
    check('exhausted refund denied',apply(f,'exhausted','refund','eligible',1)['status']=='REJECTED')
    check('wrong binding denied',apply(f,'wrong-bind','refund','eligible',1,bindingDigest='b'*64)['status']=='REJECTED')
    check('missing charge denied',apply(f,'missing','refund','missing-R',1)['status']=='REJECTED')
    stored=oracle(f.root);check('charge plus exactly two refund effects',len(stored['journal'])==3)
    for request in [pending[0]['requestId'],'last']:
        before=f.recover(request);after=Budget(f.root,BACKEND).recover(request)
        check('refund durable exact replay '+request,before==after)
    check('refund replay leaves three native rows',len(oracle(f.root)['journal'])==3)
    cases.append(dict(name='refund-race',workers=4,admitted250=1,totalRefundMinor=400,nativeEffects=3))

    # Unknowns follow ACTUAL native effects, using response-fault adapters only.
    class FaultResponse:
        def __init__(self,kind):self.kind=kind
        def post(self,*a):
            result=BACKEND.post(*a)
            if self.kind=='timeout':raise BudgetError('NATIVE_RESPONSE_TIMEOUT')
            if self.kind=='missing':return {}
            if self.kind=='wrong-binding':
                result['nativeReceipt']=result['nativeReceipt'].replace('"unit":"LAB"','"unit":"BAD"')
            return result
    for kind in ['timeout','missing','wrong-binding']:
        u=new('unknown-'+kind);apply(u,'reserve','reserve','R',300)
        req=intent(u,'effect','commit','R')
        uncertain=Budget(u.root,FaultResponse(kind),_clock=lambda:1000).apply(encode(req))
        check(kind+' response unknown',uncertain['status']=='UNKNOWN')
        o=oracle(u.root);check(kind+' actual journal effect with held budget',len(o['journal'])==1 and o['held']==300 and o['net']==0)
        check(kind+' cannot release uncertain reservation',apply(u,'release','release','R')['status']=='REJECTED')
        check(kind+' recover exact identity',Budget(u.root,BACKEND,_clock=lambda:100000).recover('effect')['status']=='COMMITTED')
        check(kind+' no second native effect',len(oracle(u.root)['journal'])==1)
        cases.append(dict(name='unknown-'+kind,expectedNative=1,actualNative=1,heldUntilRecovery=300))

    # A forged but shape/hash-consistent receipt cannot replace stored effect evidence.
    class NoEffect:
        def post(self,root,book_id,e):
            receipt=json.dumps(dict(schema='synthetic-post-receipt-v1',profile='synthetic-ledger-v1',bookId=book_id,
                requestId=e['native_id'],sequence=1,requestSha256=hashlib.sha256(e['native_json'].encode()).hexdigest(),
                unit='LAB',scale=2,totalDebitMinor=e['amount']),separators=(',',':'))
            return dict(nativeReceipt=receipt,nativeReceiptSha256=hashlib.sha256(receipt.encode()).hexdigest())
    missing=new('receipt-without-effect');apply(missing,'reserve','reserve','R',100)
    response=Budget(missing.root,NoEffect(),_clock=lambda:1000).apply(encode(intent(missing,'effect','commit','R')))
    check('self-asserted receipt without journal remains unknown',response.get('code')=='NATIVE_EFFECT_NOT_OBSERVED')
    check('self-asserted receipt cannot release held credit',oracle(missing.root)['held']==100 and len(oracle(missing.root)['journal'])==0)
    check('recovery creates actual effect once',Budget(missing.root,BACKEND,_clock=lambda:100000).recover('effect')['status']=='COMMITTED')
    check('actual recovered effect count1',len(oracle(missing.root)['journal'])==1)

    ur=new('unknown-refund');apply(ur,'r','reserve','R',500);apply(ur,'c','commit','R')
    response=Budget(ur.root,FaultResponse('timeout'),_clock=lambda:1000).apply(encode(intent(ur,'refund','refund','R',300)))
    check('lost refund response unknown',response['status']=='UNKNOWN')
    o=oracle(ur.root);check('uncertain refund does not free cap',o['net']==500 and o['pending']==300 and len(o['journal'])==2)
    check('uncertain refund holds refund entitlement',apply(ur,'over','refund','R',201)['status']=='REJECTED')
    recovered=Budget(ur.root,BACKEND,_clock=lambda:100000).recover('refund')
    check('refund recovery finalizes once',recovered['status']=='REFUNDED' and oracle(ur.root)['net']==200)
    check('refund replay no duplicate',ur.recover('refund')==recovered and len(oracle(ur.root)['journal'])==2)
    cases.append(dict(name='unknown-refund',nativeEffects=2,chargedUntilRecovery=500,chargedAfterRecovery=200))

    # Fencing: native effect identity remains safe even if an old dispatch is late.
    s=new('stale');apply(s,'reserve','reserve','R',200);apply(s,'commit','commit','R',drive=False)
    old=Budget(s.root,BACKEND,_clock=lambda:1000);ticket1=old._claim('commit')
    fresh=Budget(s.root,BACKEND,_clock=lambda:100000);ticket2=fresh._claim('commit')
    check('persistent fence increments',ticket2.fence==ticket1.fence+1)
    error('stale before dispatch refused',lambda:old._dispatch(ticket1),'STALE_WORKER')
    native=fresh._dispatch(ticket2);complete=fresh._finalize(ticket2,native)
    check('current fence finalizes',complete['status']=='COMMITTED')
    error('stale finalize refused',lambda:old._finalize(ticket1,native),'STALE_WORKER')
    check('stale test one native effect',len(oracle(s.root)['journal'])==1)

    late=new('late-dispatch');apply(late,'reserve','reserve','R',200)
    i=intent(late,'commit','commit','R');folder=OUT/'late-handshake';folder.mkdir();nonce=uuid.uuid4().hex
    path=folder/'intent.json';path.write_text(json.dumps(i),encoding='utf8')
    p=child(['--late',late.root,path,'before_native',folder,nonce])
    ack=read_ack(folder/'ACK',p);check('late worker phase/pid/nonce owned',ack==dict(stage='before_native',pid=p.pid,nonce=nonce))
    current=Budget(late.root,BACKEND,_clock=lambda:100000).recover('commit')
    check('new fence commits while old worker held',current['status']=='COMMITTED')
    (folder/'RELEASE').write_text('release',encoding='ascii');out,err=p.communicate(timeout=30)
    check('late worker returns unknown stale',p.returncode==0 and json.loads(out)['code']=='STALE_WORKER')
    check('late native replay did not duplicate effect',len(oracle(late.root)['journal'])==1)
    cases.append(dict(name='late-stale-dispatch',nativeEffects=1,staleFinalization='refused'))

    # Actual parent-owned kills with a held phase/PID/nonce handshake.
    crash_cases=[('reserve','admission_before_commit',0,0,0),('reserve','admission_after_commit',400,0,0),
        ('commit','admission_before_commit',400,0,0),('commit','admission_after_commit',400,0,0),
        ('commit','before_native',400,0,0),('commit','after_native',400,0,1),
        ('commit','finalize_before_commit',400,0,1),('commit','finalize_after_commit',0,400,1),
        ('refund','admission_before_commit',0,400,1),('refund','admission_after_commit',0,400,1),
        ('refund','before_native',0,400,1),('refund','after_native',0,400,2),
        ('refund','finalize_before_commit',0,400,2),('refund','finalize_after_commit',0,150,2)]
    for n,(op,stage,held,net,native_count) in enumerate(crash_cases):
        b=new('crash-'+str(n))
        if op in ('commit','refund'):apply(b,'reserve','reserve','R',400)
        if op=='refund':apply(b,'initial-commit','commit','R')
        request=intent(b,'operation',op,'R',400 if op=='reserve' else (250 if op=='refund' else 0))
        folder=OUT/('crash-handshake-'+str(n));folder.mkdir();nonce=uuid.uuid4().hex
        path=folder/'intent.json';path.write_text(json.dumps(request),encoding='utf8')
        p=child(['--crash',b.root,path,stage,folder,nonce])
        ack=read_ack(folder/'ACK',p)
        check('crash owned handshake '+str(n),ack==dict(stage=stage,pid=p.pid,nonce=nonce))
        p.kill();p.communicate(timeout=10);check('owned process killed '+str(n),p.returncode!=0)
        reopened=Budget(b.root,BACKEND,_clock=lambda:100000)
        reopened.status() # Normal owned SQLite hot-journal recovery if needed.
        o=oracle(b.root)
        check('crash expected raw held/net/native '+str(n),o['held']==held and o['net']==net and len(o['journal'])==native_count)
        result=reopened.apply(encode(request))
        check('restart resolves operation '+str(n),result['status']==dict(reserve='RESERVED',commit='COMMITTED',refund='REFUNDED')[op])
        check('restart exact durable replay '+str(n),reopened.apply(encode(request))==result)
        check('restart expected final native count '+str(n),len(oracle(b.root)['journal'])==dict(reserve=0,commit=1,refund=2)[op])
        invariant('crash recovery '+str(n),reopened)
        cases.append(dict(name='kill-'+op+'-'+stage,phase=stage,ownedPid=ack['pid'],heldBeforeRecovery=held,
            netBeforeRecovery=net,nativeBeforeRecovery=native_count,nativeAfterRecovery=dict(reserve=0,commit=1,refund=2)[op]))

    # Real control-DB lock -> UNKNOWN. No mock storage is involved.
    l=new('storage-lock')
    lock=sqlite3.connect(l.db);lock.execute('BEGIN IMMEDIATE')
    try:error('real control lock unknown',lambda:apply(l,'reserve','reserve','R',50),'STORAGE_UNKNOWN')
    finally:lock.rollback();lock.close()
    check('unknown lock made no reservation',len(oracle(l.root)['reservations'])==0)
    check('retry same request after lock',apply(l,'reserve','reserve','R',50)['status']=='RESERVED')

    # Invalid shape/units/fingerprints never becomes a supported financial claim.
    base=intent(l,'invalid','reserve','invalid-R',1)
    for n,change in enumerate([dict(unit='USD'),dict(scale=6),dict(amountMinor=1.0),dict(amountMinor=True),
        dict(amountMinor=-1),dict(amountMinor='1'),dict(bindingDigest='wrong'),dict(extra='field')]):
        try:parse_intent(encode(base|change))
        except BudgetError as e:check('invalid intent '+str(n),e.status=='INVALID')
        else:raise AssertionError('invalid accepted')
    error('wrong store refused',lambda:l.apply(encode(base|dict(storeId='b'*32))),'STORE_SCOPE','INVALID')
    duplicate=encode(base).decode().replace('"scale": 2','"scale": 2, "scale": 2')
    error('duplicate JSON property refused',lambda:parse_intent(duplicate.encode()),'DUPLICATE_PROPERTY','INVALID')
    negative_zero=encode(base|dict(operation='commit',amountMinor=0)).decode().replace('"amountMinor": 0','"amountMinor": -0')
    error('negative zero token refused',lambda:parse_intent(negative_zero.encode()),'INTEGER_ENCODING','INVALID')

    # Native foreign effect => HOLD, never free budget or invent reconciliation.
    x=new('foreign-effect');apply(x,'reserve','reserve','R',100)
    foreign=dict(id='foreign',kind='commit',amount=1,native_id='f'*64)
    BACKEND.post(x.root,x.meta['book_id'],foreign)
    before=oracle(x.root)
    error('foreign native effect HOLD',lambda:x.status(),'JOURNAL_UNPLANNED_OR_CONFLICTING','HOLD')
    error('foreign native effect prevents new admissions',lambda:apply(x,'reserve2','reserve','R2',10),'JOURNAL_UNPLANNED_OR_CONFLICTING','HOLD')
    check('HOLD leaves held quota unchanged',oracle(x.root)['held']==before['held']==100)

    # Export an actual synthetic consumer transcript; no G3/G6 code is touched.
    export=OUT/'consumer';export.mkdir()
    c=new('consumer-store');request=intent(c,'reserve','reserve','service-A',125)
    reserved=c.apply(encode(request));committed=apply(c,'commit','commit','service-A')
    negative=apply(c,'refund-too-much','refund','service-A',126)
    refunded=apply(c,'refund','refund','service-A',125)
    bundle=dict(profile=PROFILE,version=VERSION,unit='LAB',scale=2,reserveIntent=request,
        commitIntent=intent(c,'commit','commit','service-A'),reserve=reserved,commit=committed,
        rejectedRefund=negative,refund=refunded,finalQuota=c.status()['quota'],
        compatibility=dict(G3='not-adopted-or-tested',G6='not-adopted-or-tested',G2ConsumerFixture='locally-tested'))
    data=json.dumps(bundle,sort_keys=True,indent=2)+'\n'
    (export/'positive-negative-transcript.json').write_text(data,encoding='utf8',newline='\n')
    check('consumer final available equals cap',bundle['finalQuota']['availableMinor']==1000)
    for name in ('reserve','commit','rejectedRefund','refund'):
        result=bundle[name];check('consumer receipt digest '+name,hashlib.sha256(result['receipt'].encode()).hexdigest()==result['receiptSha256'])
    report=dict(schema='cmp02-budget-local-tests-v1',profile=PROFILE,version=VERSION,checks=len(checks),failed=0,
        checksPassed=checks,cases=cases,sqliteVersion=sqlite3.sqlite_version,host=sys.platform,
        baselineCommit='36cfa2f042a50b2bffa9680dca09dd1d311fa430',consumerTranscriptSha256=hashlib.sha256(data.encode()).hexdigest(),
        limits=['Local Windows, owned process interruption, two independent SQLite files; no global atomicity.',
            'Native internal pre-commit crash hook was not exposed/rebuilt; crash phases are coordinator boundaries.',
            'Fencing expiry tests inject logical time explicitly; actual leases still use persisted generation/expiry.',
            'No power-loss/hostile replacement/distributed-host proof, live money, AI, network or consumer adoption.'])
    (OUT/'budget-result.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8',newline='\n')

if __name__=='__main__':
    try:
        if len(sys.argv)>1 and sys.argv[1]!='--worker':child_mode()
        else:main()
    except BaseException as e:
        OUT.mkdir(parents=True,exist_ok=True)
        (OUT/('failure-'+str(os.getpid())+'.json')).write_text(json.dumps(dict(error=repr(e),checksPassed=checks,
            traceback=traceback.format_exc()),indent=2),encoding='utf8')
        for p in processes:
            if p.poll() is None:p.kill();p.wait(timeout=5)
        raise SystemExit(1)
