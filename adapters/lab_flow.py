"""Synthetic service task -> accepted CMP02 policy -> actual native journal.
The v1 budget implementation and its contract bytes remain unchanged.
"""
import sqlite3
from . import evidence_profiles as e
from .lab_budget import Budget, BudgetError, parse_intent, canonical as budget_canonical, PROFILE, VERSION

def validate(spec):
    e.fields(spec,'apiVersion kind task service actions')
    e.require(spec['apiVersion']=='2.0' and spec['kind']=='lab-service-session','PROFILE')
    task=spec['task'];e.fields(task,'requestId task model inputDigest expectedOutputDigest chargeMinor unit scale')
    for k in ('requestId','task','model'):e.text(task[k])
    for k in ('inputDigest','expectedOutputDigest'):
        e.require(isinstance(task[k],str) and __import__('re').fullmatch('[0-9a-f]{64}',task[k]),'TASK_DIGEST')
    e.integer(task['chargeMinor'],1,10**12);e.require(task['unit']=='LAB' and type(task['scale']) is int and task['scale']==2,'TASK_UNIT')
    binding=e.digest(task);s=spec['service'];e.fields(s,'bindingDigest state outputDigest observedAt')
    e.stamp(s['observedAt']);e.require(s['state'] in ('succeeded','failed','unknown'),'SERVICE_STATE')
    e.require(isinstance(s['bindingDigest'],str) and isinstance(s['outputDigest'],str),'SERVICE_BINDING')
    e.require(isinstance(spec['actions'],list) and len(spec['actions'])<=64,'ACTION_LIMIT')
    for action in spec['actions']:
        e.fields(action,'requestId operation reservationId amountMinor')
        e.require(action['operation'] in ('reserve','release','commit','refund'),'OPERATION')
        e.integer(action['amountMinor'],0,10**12)
        e.require(action['operation']!='reserve' or action['amountMinor']==task['chargeMinor'],'TASK_CHARGE')
    return binding

def run(spec,budget):
    binding=validate(spec);receipts=[]
    intents=[dict(profile=PROFILE,version=VERSION,storeId=budget.meta['store_id'],unit='LAB',scale=2,bindingDigest=binding,**a) for a in spec['actions']]
    # Syntax-check the full list before performing the first side effect. The
    # list remains a sequence of idempotent intents, not a cross-intent transaction.
    for i in intents:parse_intent(budget_canonical(i).encode())
    for i in intents:
        try:result=budget.apply(budget_canonical(i).encode())
        except BudgetError as ex:
            if ex.status not in ('UNKNOWN',):raise
            result=dict(status=ex.status,code=ex.code,requestId=i['requestId'])
        receipts.append(result)
        if result['status']=='UNKNOWN':break
    # status audits native/policy correspondence; raw SQL is read-only evidence,
    # not a substitute for the independently asserted test oracle.
    status=budget.status()
    with sqlite3.connect((budget.root/'journal/book.sqlite').as_uri()+'?mode=ro',uri=True) as c:
        c.row_factory=sqlite3.Row
        rows=[dict(r) for r in c.execute('SELECT seq,request_id,canonical,receipt,receipt_hash FROM journal ORDER BY seq')]
    s=spec['service']
    service=('bindingMismatch' if s['bindingDigest']!=binding or s['outputDigest']!=spec['task']['expectedOutputDigest'] else
             dict(succeeded='reportedSucceeded',failed='reportedFailed',unknown='unknown')[s['state']])
    return dict(apiVersion='2.0',kind='lab-service-session-result',profile=PROFILE,contractVersion=VERSION,
                bindingDigest=binding,unit='LAB',scale=2,service=service,serviceVerification='syntheticDeclarationOnly',
                receipts=receipts,processedActions=len(receipts),remainingActions=len(intents)-len(receipts),budget=status,nativeJournal=rows,original=spec,assetTransfer='notApplicable',resend='notAuthorized')
