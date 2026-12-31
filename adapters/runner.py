"""Public Python2.0 runner API. The original C#v1 engine remains authoritative."""
import json
import subprocess
from . import evidence_profiles as e
from .lab_flow import run as run_lab

def timeline(trace,legacy_cli):
    """Timeline1.0 over the unchanged trace1.0 input; no financial dispatch."""
    e.require(isinstance(trace,dict),'SHAPE')
    raw=json.dumps(trace).encode();e.require(len(raw)<=e.LIMIT,'INPUT_LIMIT')
    p=subprocess.run(['dotnet',str(legacy_cli),'timeline-stdin'],input=raw,capture_output=True,timeout=30)
    if p.returncode!=0:
        if p.returncode!=2:raise OSError('Timeline authority outcome unknown')
        try:
            code=json.loads(p.stderr)['error']
            if not isinstance(code,str):raise ValueError('Invalid authority error')
        except (ValueError,KeyError,TypeError):raise OSError('Timeline authority outcome unknown') from None
        raise e.EvidenceError('TIMELINE_'+str(code)[:64])
    if len(p.stdout)>16*e.LIMIT:raise OSError('Timeline output limit')
    try:return json.loads(p.stdout)
    except ValueError:raise OSError('Timeline authority result unknown') from None

def replay(trace,legacy_cli,*,cmp06_policy=None):
    e.require(isinstance(trace,dict),'SHAPE')
    if trace.get('kind')=='cmp06-service-trace':
        e.require(len(e.canonical(trace).encode())<=e.LIMIT,'INPUT_LIMIT')
        e.fields(trace,'apiVersion kind trace serviceEvidence');e.require(trace['apiVersion']=='2.0','PROFILE')
        from .cmp06 import assess
        original=replay(dict(apiVersion='2.0',kind='legacy-lifi',trace=trace['trace']),legacy_cli)
        signed=assess(trace['trace'],original['result'],trace['serviceEvidence'],cmp06_policy)
        return dict(apiVersion='2.0',kind='cmp06-service-trace-result',result=original['result'],conformance=original['conformance'],signedService=signed,original=trace)
    if trace.get('kind')!='legacy-lifi':return e.replay(trace)
    e.fields(trace,'apiVersion kind trace');e.require(trace['apiVersion']=='2.0','PROFILE')
    raw=json.dumps(trace['trace']).encode();e.require(len(raw)<=e.LIMIT,'INPUT_LIMIT')
    p=subprocess.run(['dotnet',str(legacy_cli),'replay-stdin'],input=raw,capture_output=True,timeout=30)
    if p.returncode!=0:
        try:code=json.loads(p.stderr)['error']
        except (ValueError,KeyError,TypeError):code='UNKNOWN'
        raise e.EvidenceError('LEGACY_'+str(code)[:64])
    result=e.loads(p.stdout)
    provider=[x for x in trace['trace']['events'] if x['kind']=='provider']
    send='unknown'
    if provider:
        sending=provider[-1]['native'].get('sending')
        if isinstance(sending,dict) and isinstance(sending.get('txHash'),str) and sending['txHash']:send='providerSourceTxReported'
    return dict(apiVersion='2.0',kind='legacy-lifi-result',result=result,
                conformance=dict(profile='lifi-status-observation-v1',providerAPI='v1/status',trust='providerReportOnly',
                  send=send,verify='notPerformed',execute='unknown',receive=result['delivery'],route=result['route'],timeoutMeaning='observationDeadlineOnly',resend='notAuthorized'),original=trace)
