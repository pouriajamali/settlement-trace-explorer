"""Public Python2.0 runner API. The original C#v1 engine remains authoritative."""
import json
import subprocess
from . import evidence_profiles as e
from .lab_flow import run as run_lab

def replay(trace,legacy_cli):
    e.require(isinstance(trace,dict),'SHAPE')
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
