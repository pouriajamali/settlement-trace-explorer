# Copyright (c) 2026 Pouria Jamali. SPDX-License-Identifier: MIT
"""Actual G2 entry-point consumption of pinned unchanged G6 verifier; no mocks."""
import base64
import copy
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import traceback
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from adapters.lab_budget import Budget,NativeLab
from adapters import evidence_profiles as e
OUT=Path(os.environ['G2_TEST_OUTPUT']);checks=[];cases=[]
def check(name,ok):
    if not ok:raise AssertionError(name)
    checks.append(name)
def run(args,**kw):
    p=subprocess.run(args,cwd=ROOT,capture_output=True,timeout=60,**kw)
    if p.returncode:raise AssertionError(p.stderr.decode(errors='replace')[-2000:])
    return p
def main():
    env=os.environ.copy();env.update(DOTNET_CLI_HOME=str(ROOT/'.local/dotnet'),NUGET_PACKAGES=str(ROOT/'.local/nuget'),TEMP=str(ROOT/'.local/tmp'),TMP=str(ROOT/'.local/tmp'),DOTNET_CLI_TELEMETRY_OPTOUT='1')
    os.environ.update(env)
    run(['dotnet','publish','src/TraceCli','-c','Release','--no-self-contained','-p:UseAppHost=false','-o','artifacts/package'],env=env)
    fixture=OUT/'fixture.json';run(['node','tools/make_cmp06_fixture.mjs',str(fixture)])
    f=json.loads(fixture.read_bytes());base,policy=f['envelope'],f['policy']
    b=Budget.create(OUT/'untouched-financial-store',1000,NativeLab(ROOT/'artifacts/package/TraceCli.dll',ROOT/'.local/dependencies/ledger-prepared'))
    files=[b.root/'budget.sqlite',b.root/'journal/book.sqlite'];before=[p.read_bytes() for p in files]
    def call(name,change=lambda a,p:None,expected=None,no_policy=False):
        a,p=copy.deepcopy(base),copy.deepcopy(policy);change(a,p)
        path=OUT/(name+'.json');operator=OUT/(name+'-operator.json');path.write_text(json.dumps(a));operator.write_text(json.dumps(p))
        args=[sys.executable,'tools/evidence_cli.py']+([] if no_policy else ['--cmp06-policy',str(operator)])+['replay',str(path),'--html',str(OUT/(name+'.html'))]
        result=run(args);r=json.loads(result.stdout);s=r['signedService']
        for key,value in expected.items():check(name+' '+key,s.get(key)==value)
        check(name+' no financial capability',s['spendingAuthorization']=='notGranted' and s['financialEffects']==0 and s['settlement']=='notVerified' and s['resend']=='notAuthorized')
        check(name+' original native preserved',r['original']==a and r['result']['originalTrace']==a['trace'])
        check(name+' payment axis unchanged',r['result']['route']=='completed' and r['conformance']['verify']=='notPerformed')
        check(name+' budgets unchanged',[p.read_bytes() for p in files]==before)
        cases.append(dict(name=name,expected=expected,actual={k:s.get(k) for k in expected}))
        (OUT/(name+'-result.json')).write_bytes(result.stdout)
        return r
    good=call('valid',expected=dict(accepted=True,signature='PASS',binding='PASS',traceBinding='PASS',scope='SUPPORTED',service='boundSignedOutput'))
    check('execution/quality distinct',good['signedService']['execution']=='issuerAssertionOnly' and good['signedService']['quality']=='notProven')
    def tamper(a,p):
        parts=a['serviceEvidence']['token'].split('.');body=json.loads(base64.urlsafe_b64decode(parts[1]+'=='));body['credentialSubject']['serviceReceipt']['nonce']='TAMPERED';parts[1]=base64.urlsafe_b64encode(json.dumps(body).encode()).decode().rstrip('=');a['serviceEvidence']['token']='.'.join(parts)
    call('tampered-signature',tamper,dict(accepted=False,signature='FAIL',binding='NOT_RUN'))
    call('invalid-key',lambda a,p:p['trustedKeys'][0]['publicKey'].update(x='not-a-key'),dict(accepted=False,signature='UNKNOWN'))
    call('unknown-kid',lambda a,p:p['trustedKeys'][0].update(kid='unknown'),dict(accepted=False,signature='NOT_RUN'))
    call('revoked',lambda a,p:p['trustedKeys'][0].update(revoked=True),dict(accepted=False,signature='PASS'))
    call('expired',lambda a,p:p.update(now='2026-12-06T00:00:00.000Z'),dict(accepted=False,signature='PASS'))
    call('wrong-request',lambda a,p:p['expected'].update(requestId='other'),dict(accepted=False,signature='PASS',binding='FAIL'))
    call('wrong-domain',lambda a,p:p['expected'].update(domain='urn:other'),dict(accepted=False,signature='PASS',binding='FAIL'))
    call('wrong-output',lambda a,p:a['serviceEvidence'].update(outputBase64=base64.b64encode(b'WRONG').decode()),dict(accepted=False,signature='PASS',binding='FAIL'))
    call('wrong-trace-context',lambda a,p:a['trace']['intent'].update(task='different-task'),dict(accepted=False,signature='PASS',binding='PASS',traceBinding='FAIL'))
    call('unsupported-quality-claim',lambda a,p:a['serviceEvidence'].update(claim='quality'),dict(accepted=False,signature='PASS',binding='PASS',scope='UNSUPPORTED'))
    call('unsupported-spend-claim',lambda a,p:a['serviceEvidence'].update(claim='authorize-payment'),dict(accepted=False,signature='PASS',scope='UNSUPPORTED'))
    call('missing-policy',expected=dict(accepted=False,signature='UNKNOWN',reason='OPERATOR_POLICY_MISSING'),no_policy=True)
    pinned=ROOT/'.local/dependencies/cmp06/src/profile.mjs';saved=pinned.read_bytes()
    try:
        pinned.write_bytes(saved+b'\n// changed local copy\n')
        call('changed-verifier',expected=dict(accepted=False,signature='UNKNOWN',reason='REFERENCE_VERIFIER_UNKNOWN'))
    finally:pinned.write_bytes(saved)
    a=copy.deepcopy(base);a['serviceEvidence']['trustedKeys']=policy['trustedKeys'];path=OUT/'embedded-trust.json';path.write_text(json.dumps(a))
    cp=subprocess.run([sys.executable,'tools/evidence_cli.py','replay',str(path)],cwd=ROOT,capture_output=True,timeout=15)
    check('reject embedded trust',cp.returncode==2 and json.loads(cp.stderr)['error']=='SHAPE')
    for path,table in [(files[0],'requests'),(files[1],'journal')]:
        with sqlite3.connect(path.as_uri()+'?mode=ro',uri=True) as c:check('independent zero '+table,c.execute('SELECT COUNT(*) FROM '+table).fetchone()[0]==0)
    # Existing native profiles and synthetic declarations traverse their original entry points.
    for name,args in [('trace',['dotnet','run','--project','tests/TraceChecks','-c','Release','--','fixtures/cases.json','artifacts']),('cli',[sys.executable,'tools/check_cli.py'])]:
        cp=run(args,env=env);(OUT/(name+'-stdout.json')).write_bytes(cp.stdout)
    sub=ROOT/'artifacts'/(OUT.name+'-regression');sub.mkdir();child_env=env|dict(G2_TEST_OUTPUT=str(sub))
    run([sys.executable,'tools/check_evidence_profiles.py','--worker'],env=child_env)
    old=json.loads((sub/'result.json').read_bytes());check('old312 checks',old['assertions']==312 and old['failures']==0)
    check('original trace428',json.loads((ROOT/'artifacts/verification.json').read_bytes())['checks']==428)
    check('original CLI10',json.loads((ROOT/'artifacts/cli-verification.json').read_bytes())['checks']==10)
    check('frozen CMP02 manifest',hashlib.sha256((ROOT/'contracts/cmp02-v1/manifest.json').read_bytes()).hexdigest()=='a382f393055df82526cf8c24041eda90781e948b98f8f0bb83fe8eab209c738c')
    check('frozen native manifest',hashlib.sha256((ROOT/'contracts/evidence-v2/manifest.json').read_bytes()).hexdigest()=='fdeae275b2dbeecbad7f2215335ebadc06f2ff571a5d4c8c474a6be4e91c3f60')
    report=dict(schema='g2-cmp06-consumer-tests-v1',assertions=len(checks),failures=0,cases=cases,checks=checks,regression=dict(trace=428,cli=10,evidence=312),financialDatabaseBytesUnchanged=[p.read_bytes() for p in files]==before,referenceRuntimeFiles=120)
    (OUT/'result.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(dict(assertions=len(checks),failures=0)))
if __name__=='__main__':
    try:main()
    except BaseException:(OUT/'failure.txt').write_text(traceback.format_exc());raise
