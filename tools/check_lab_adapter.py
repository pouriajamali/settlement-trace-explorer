"""Actual pinned CLI/storage tests. Launched only by owned suspended-worker Job.
The SQL oracle is Python sqlite3, independent of the wrapper and baseline parser.
No funds/keys/RPCs; no reservation or full-refund eligibility claim.
"""
import ctypes as C
from ctypes import wintypes as W
import hashlib
import json
import os
from pathlib import Path
import platform
import sqlite3
import subprocess
import sys
import traceback

ROOT=Path(__file__).resolve().parents[1]
OUT=Path(os.environ.get('G2_TEST_OUTPUT',str(ROOT/'artifacts/lab-local'))).resolve()
if not OUT.is_relative_to((ROOT/'artifacts').resolve()):raise RuntimeError('Output outside owned artifacts')
PREPARED=ROOT/'.local/dependencies/ledger-prepared'
CLI=ROOT/'artifacts/package/TraceCli.dll'
checks=[]
def check(name,ok):
    if not ok:raise AssertionError(name)
    checks.append(name)
def invoke(*args):
    return subprocess.run(['dotnet',str(CLI),*map(str,args)],cwd=OUT,capture_output=True,text=True,timeout=30)
def native(*args):
    return subprocess.run([str(PREPARED/'ledger.exe'),*map(str,args)],cwd=OUT,capture_output=True,text=True,timeout=20)
def body(cp):return json.loads(cp.stdout)
def sha(data):return hashlib.sha256(data).hexdigest()

def main():
    if not __debug__:raise RuntimeError('Optimized mode unsupported')
    if sys.argv[1:]!=['--worker'] or sys.platform!='win32':raise RuntimeError('Use Windows Job launcher')
    k=C.WinDLL('kernel32',use_last_error=True)
    k.GetCurrentProcess.restype=W.HANDLE
    k.IsProcessInJob.argtypes=[W.HANDLE,W.HANDLE,C.POINTER(W.BOOL)];k.IsProcessInJob.restype=W.BOOL
    yes=W.BOOL()
    check('worker-kernel-job-membership',bool(k.IsProcessInJob(k.GetCurrentProcess(),None,C.byref(yes))) and bool(yes.value))
    check('baseline-version',native('--version').stdout.strip()=='Financial Reconciliation Ledger 0.1.0-preview.3')
    book=OUT/'book';scratch=OUT/'inputs'
    cp=invoke('lab-init',PREPARED,book);check('init-accepted',cp.returncode==0)
    book_id=body(cp)['bookId']
    intent=dict(profile='lab-service-credit-journal-v1',version='1.0',bookId=book_id,effectId='charge-A',operation='charge',unit='LAB',scale=2,amountMinor=125)
    serial=0
    def post(data,book_path=book):
        nonlocal serial
        serial+=1;path=OUT/f'intent-{serial}.json';path.write_text(json.dumps(data),encoding='utf8')
        return invoke('lab-post',PREPARED,book_path,path,scratch)
    def database():return sqlite3.connect((book/'book.sqlite').as_uri()+'?mode=ro',uri=True)
    def rows():
        with database() as db:return db.execute('select seq,request_id,canonical,receipt,receipt_hash from journal order by seq').fetchall()
    first=post(intent);check('charge-accepted',first.returncode==0);one=body(first)
    check('new-native-post',one['disposition']=='posted' and one['sequence']==1)
    check('native-receipt-hash',sha(one['nativeReceipt'].encode())==one['nativeReceiptSha256'])
    check('no-reservation-or-budget-inference',one['reservation']=='unsupported' and one['aggregateBudget']=='notEnforced')
    check('no-chain-or-service-inference',one['onChainTruth']=='unchanged' and one['serviceDelivery']=='unchanged')
    expected_digest=sha(json.dumps(intent,sort_keys=True,separators=(',',':')).encode())
    check('independent-intent-digest',one['intentDigest']==expected_digest)
    again=post(dict(reversed(list(intent.items()))));check('reopen-replay-accepted',again.returncode==0);two=body(again)
    check('exact-native-receipt-replay',two['disposition']=='replayed' and two['nativeReceipt']==one['nativeReceipt'] and two['nativeReceiptSha256']==one['nativeReceiptSha256'])
    check('replay-keeps-one-stored-effect',len(rows())==1)
    for name,change in [('amount',dict(amountMinor=126)),('operation',dict(operation='refund'))]:
        conflict=post(intent|change)
        check('changed-'+name+'-conflicts',conflict.returncode==4 and json.loads(conflict.stderr)['error']=='REQUEST_ID_CONFLICT')
        check('changed-'+name+'-no-new-effect',len(rows())==1)
    refund=post(intent|dict(effectId='refund-A',operation='refund'))
    check('reverse-declaration-accepted',refund.returncode==0 and body(refund)['sequence']==2)
    check('refund-eligibility-remains-unchecked',body(refund)['refundEligibility']=='notChecked')
    # Native child commits; caller intentionally discards its response. It exits
    # before a fresh wrapper process recovers the SAME saved intent and identity.
    lost=intent|dict(effectId='lost-A',amountMinor=77)
    native_post=dict(profile='synthetic-ledger-v1',bookId=book_id,requestId='lost-A',unit='LAB',scale=2,
       splits=[dict(account='cash',debit=77,credit=0),dict(account='clearing',debit=0,credit=77)])
    lost_path=OUT/'lost-native.json';lost_path.write_text(json.dumps(native_post),encoding='utf8')
    dropped=native('post',book,lost_path);check('lost-response-child-exited-after-commit',dropped.returncode==0)
    del dropped
    committed=rows();check('lost-response-effect-exists',len(committed)==3 and committed[-1][1]=='lost-A')
    recovered=post(lost);check('explicit-same-id-recovery',recovered.returncode==0 and body(recovered)['disposition']=='replayed')
    check('recovery-returns-exact-stored-receipt',body(recovered)['nativeReceipt']==committed[-1][3] and body(recovered)['nativeReceiptSha256']==committed[-1][4])
    check('recovery-does-not-duplicate',len(rows())==3)
    invalid=[dict(unit='USD'),dict(scale=6),dict(amountMinor=0),dict(amountMinor=-1),dict(amountMinor=10**12+1),
             dict(amountMinor='125'),dict(amountMinor=125.0),dict(reservation='reserve'),dict(refundOf='charge-A'),
             dict(chainId=137),dict(model='new-model'),dict(operation='reserve')]
    for n,change in enumerate(invalid):
        bad=post(intent|dict(effectId=f'invalid-{n}')|change)
        check('invalid-intent-refused-'+str(n),bad.returncode==2)
    check('invalid-inputs-no-journal-change',len(rows())==3)
    # Actual SQLite lock contention, not a reservation race proof.
    busy=intent|dict(effectId='busy-A',amountMinor=33)
    locker=sqlite3.connect(book/'book.sqlite');locker.execute('begin immediate')
    try:
        cp=post(busy)
        check('storage-lock-is-unknown-not-failed',cp.returncode==5 and json.loads(cp.stderr)['outcome']=='unknown')
    finally:locker.rollback();locker.close()
    check('lock-contention-no-new-effect',len(rows())==3)
    check('same-id-after-lock-release',post(busy).returncode==0)
    with database() as db:
        entries=db.execute('select seq,request_id,canonical,receipt,receipt_hash from journal order by seq').fetchall()
        splits=db.execute('select seq,account,debit,credit from splits order by seq,account').fetchall()
    check('independent-stored-count',len(entries)==4 and len(splits)==8)
    check('independent-sequences',[e[0] for e in entries]==[1,2,3,4])
    balances={a:sum(dr-cr for _,account,dr,cr in splits if account==a) for a in ['cash','clearing']}
    check('independent-balances',balances==dict(cash=110,clearing=-110))
    for seq,request,canonical,receipt,digest in entries:
        check('stored-receipt-hash-'+request,sha(receipt.encode())==digest)
        s=json.loads(receipt)
        check('stored-request-binding-'+request,s['requestSha256']==sha(canonical.encode()) and s['sequence']==seq)
    statement=dict(schema='synthetic-statement-v1',bookId=book_id,unit='LAB',scale=2,throughSequence=4,
       rows=[dict(requestId=r,amountMinor=a) for r,a in [('charge-A',125),('refund-A',125),('lost-A',77),('busy-A',33)]])
    statement_path=OUT/'statement.json';statement_path.write_text(json.dumps(statement),encoding='utf8')
    db_before=sha((book/'book.sqlite').read_bytes())
    reconciliation=native('reconcile',book,statement_path,OUT/'reconciliation')
    check('actual-native-reconciliation',reconciliation.returncode==0 and body(reconciliation)['outcome']=='pass')
    check('reconciliation-keeps-db-bytes',sha((book/'book.sqlite').read_bytes())==db_before)
    unsupported=OUT/'unsupported-book';unsupported.mkdir()
    unknown=post(intent,unsupported)
    check('unsupported-storage-remains-unknown',unknown.returncode==5 and json.loads(unknown.stderr)['outcome']=='unknown')
    check('unsupported-storage-does-not-change-owned-book',len(rows())==4)
    report=dict(schema='g2-lab-adapter-check-v1',outcome='pass',checks=len(checks),failed=0,checksPassed=checks,
        profile='lab-service-credit-journal-v1',version='1.0',baselineTag='v0.1.0-preview.3',baselineSourceCommit='36cfa2f042a50b2bffa9680dca09dd1d311fa430',
        host=platform.platform(),nativePosts=4,nativeSplits=8,balancesDebitMinusCredit=balances,
        releaseArchiveSha256='91e7bcf8f6b2e3c2480179123623b544837dc356f5719e67677870a2367b668a',
        limits=['No reservation or aggregate budget enforcement.','Refund is reverse declaration, not eligibility-bound return.',
        'Response intentionally lost after completed native child commit; no pre-commit interruption or power-loss proof.',
        'One SQLite lock-contention case, not concurrent reservation/race certification.','No G3/G6 compatibility, chain settlement, live service or cryptographic verification.'])
    (OUT/'adapter-result.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8',newline='\n')

if __name__=='__main__':
    try:main()
    except BaseException as e:
        OUT.mkdir(parents=True,exist_ok=True)
        (OUT/'adapter-failure.json').write_text(json.dumps(dict(outcome='failed',checksPassed=checks,error=repr(e),traceback=traceback.format_exc()),indent=2),encoding='utf8')
        raise SystemExit(1)
