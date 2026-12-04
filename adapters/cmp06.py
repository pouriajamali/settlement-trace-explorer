# Copyright (c) 2026 Pouria Jamali. SPDX-License-Identifier: MIT
"""G2 consumer of the unchanged public G6 verifier. No financial capabilities."""
import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
from . import evidence_profiles as e

ROOT=Path(__file__).resolve().parents[1]
PROFILE='vc-jws-eddsa-receipt/0.1.0'
RECEIPT='service-receipt/0.1.0'

def runtime():
    root=ROOT/'.local/dependencies/cmp06'
    lock=json.loads((ROOT/'profiles/cmp06-dependency.lock.json').read_bytes())
    e.require(lock['profile']==PROFILE and lock['joseVersion']=='6.2.18','CMP06_RUNTIME_PROFILE')
    for f in lock['files']:
        e.require(hashlib.sha256((root/f['path']).read_bytes()).hexdigest()==f['sha256'],'CMP06_RUNTIME_HASH')
    return root

def assess(trace,legacy_result,evidence,policy):
    e.fields(evidence,'profile receiptSchema token outputBase64 claim')
    e.require(evidence['profile']==PROFILE and evidence['receiptSchema']==RECEIPT,'CMP06_PROFILE')
    e.require(isinstance(evidence['token'],str) and len(evidence['token'])<=65536,'CMP06_TOKEN_LIMIT')
    e.require(isinstance(evidence['outputBase64'],str) and len(evidence['outputBase64'])<=131072,'CMP06_OUTPUT_LIMIT')
    e.require(isinstance(evidence['claim'],str),'CMP06_CLAIM')
    result=dict(profile=PROFILE,receiptSchema=RECEIPT,accepted=False,signature='UNKNOWN',binding='NOT_RUN',scope='NOT_RUN',
      requestedClaim=evidence['claim'],verifiedClaim='output-binding',
      service='unknown',execution='issuerAssertionOnly',quality='notProven',spendingAuthorization='notGranted',settlement='notVerified',
      financialEffects=0,resend='notAuthorized',verifierResult=None)
    if policy is None:return result|dict(reason='OPERATOR_POLICY_MISSING')
    e.fields(policy,'schema traceIntentDigest expected now trustedKeys')
    e.require(policy['schema']=='g2-cmp06-operator-policy/1.0','CMP06_POLICY_VERSION')
    e.require(isinstance(policy['trustedKeys'],list) and len(policy['trustedKeys'])<=16,'CMP06_TRUST_LIMIT')
    # Proof-supplied keys/context are never forwarded; only explicit operator policy.
    proof=dict(token=evidence['token'],outputBase64=evidence['outputBase64'],claim='output-binding',
               expected=policy['expected'],now=policy['now'],trustedKeys=policy['trustedKeys'])
    try:
        root=runtime()
        env=os.environ.copy();env.pop('NODE_OPTIONS',None);env.pop('NODE_PATH',None)
        p=subprocess.run(['node',str(root/'tools/receipt-bridge.mjs')],input=e.canonical(proof).encode(),capture_output=True,timeout=10,cwd=root,env=env)
        if p.returncode!=0:return result|dict(service='rejected',reason='REFERENCE_VERIFIER_INPUT_REJECTED')
        verified=e.loads(p.stdout)
        e.require(verified.get('profile')==PROFILE and type(verified.get('accepted')) is bool,'CMP06_VERIFIER_RESPONSE')
        for layer in ('signature','credential','binding','scope'):
            e.require(isinstance(verified.get(layer),dict) and isinstance(verified[layer].get('status'),str),'CMP06_VERIFIER_RESPONSE')
    except (OSError,subprocess.TimeoutExpired,ValueError,e.EvidenceError):
        return result|dict(reason='REFERENCE_VERIFIER_UNKNOWN')
    expected=policy['expected'];i=trace['intent']
    try:
        local=(policy['traceIntentDigest']==legacy_result['intentDigest'] and expected['requestId']==i['requestId']
          and expected['inputDigest']=='sha256:'+i['inputDigest'] and expected['outputDigest']=='sha256:'+i['expectedOutputDigest']
          and expected['model']['id']==i['model'] and expected['charge']==dict(asset=i['assetId'],unit='atomic:chain:'+str(i['destinationChain'])+':decimals:'+str(i['decimals']),amount=i['chargeAtomic']))
    except (KeyError,TypeError):local=False
    # Preserve cryptographic and verifier binding results even for unsupported
    # requested claims or a mismatch against the actual G2 intent.
    scope='SUPPORTED' if evidence['claim']=='output-binding' else 'UNSUPPORTED'
    accepted=(verified['accepted'] is True and all(verified[k]['status']=='PASS' for k in ('signature','credential','binding'))
              and verified['scope']['status']=='SUPPORTED' and local and scope=='SUPPORTED')
    return result|dict(accepted=accepted,signature=verified['signature']['status'],binding=verified['binding']['status'],
       traceBinding='PASS' if local else 'FAIL',scope=scope,service='boundSignedOutput' if accepted else 'rejected',
       reason='BOUND_SIGNED_OUTPUT_ONLY' if accepted else 'PROOF_OR_BINDING_OR_SCOPE_REJECTED',verifierResult=verified,
       trustDigest=e.digest(policy),outputSha256=hashlib.sha256(base64.b64decode(evidence['outputBase64'])).hexdigest())
