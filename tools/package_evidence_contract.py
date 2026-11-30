"""Freeze owned schemas, synthetic consumer vectors and source hashes, local only."""
import hashlib
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'contracts/evidence-v2'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def put(name,v):(OUT/name).write_text(json.dumps(v,indent=2,sort_keys=True)+'\n',encoding='utf8',newline='\n')
def obj(properties):return dict(type='object',properties=properties,required=list(properties),additionalProperties=False)
def const(x):return dict(const=x)
def string():return dict(type='string')
def integer():return dict(type='integer')
def main():
    observation=obj(dict(id=string(),endpoint=string(),startedAt=dict(type='string',format='date-time'),observedAt=dict(type='string',format='date-time'),request=dict(type='object'),httpStatus=dict(type=['integer','null'],minimum=100,maximum=599),transport=dict(enum=['response','timeout','disconnected','bodyLimit']),rawBody=dict(type='string',contentEncoding='base64',maxLength=262144)))
    schema=lambda title,shape:dict(shape,**{'$schema':'https://json-schema.org/draft/2020-12/schema','$id':'https://example.invalid/settlement-trace/'+title,'title':title})
    common=dict(apiVersion=const('2.0'),version=const('1.0'))
    rpc=obj(common|dict(profile=const('ethereum-mainnet-jsonrpc-observation-v1'),network=const('ethereum-mainnet/1'),sdk=const('python-stdlib-jsonrpc/1'),policy=obj({k:dict(type='integer',minimum=0,maximum=100000 if k=='lagBlocks' else 86400) for k in ['maxObservationAgeSeconds','maxBlockAgeSeconds','lagBlocks','maxCompareSkewSeconds']}),evaluationAt=dict(type='string',format='date-time'),observations=dict(type='array',maxItems=64,items=observation)))
    trust=obj(dict(authority=const('circle-iris-report'),sourceDomain=const(0),destinationDomain=const(6),requiredFinality=dict(type='integer',minimum=1,maximum=2**32-1),cctpVersion=const(2)))
    cctp=obj(common|dict(profile=const('circle-iris-cctp-v2-observation-v1'),trust=trust,query=obj(dict(transactionHash=dict(type='string',pattern='^0x[0-9a-f]{64}$'),eventNonce=string())),observations=dict(type='array',maxItems=64,items=observation)))
    put('rpc.schema.json',schema('ethereum-mainnet-observation-v1',rpc));put('cctp.schema.json',schema('cctp-v2-observation-v1',cctp))
    task=obj(dict(requestId=string(),task=string(),model=string(),inputDigest=dict(type='string',pattern='^[0-9a-f]{64}$'),expectedOutputDigest=dict(type='string',pattern='^[0-9a-f]{64}$'),chargeMinor=dict(type='integer',minimum=1,maximum=10**12),unit=const('LAB'),scale=const(2)))
    session=obj(dict(apiVersion=const('2.0'),kind=const('lab-service-session'),task=task,service=obj(dict(bindingDigest=string(),state=dict(enum=['succeeded','failed','unknown']),outputDigest=string(),observedAt=dict(type='string',format='date-time'))),actions=dict(type='array',maxItems=64,items=obj(dict(requestId=string(),operation=dict(enum=['reserve','release','commit','refund']),reservationId=string(),amountMinor=dict(type='integer',minimum=0,maximum=10**12))))))
    put('lab-session.schema.json',schema('lab-session-v2',session))
    put('legacy-wrapper.schema.json',schema('legacy-wrapper-v2',obj(dict(apiVersion=const('2.0'),kind=const('legacy-lifi'),trace=dict(type='object')))))
    # Literal expected vectors were authored before runtime implementation tests.
    vectors=json.loads((ROOT/'fixtures/evidence-v2/cases.json').read_bytes());put('native-vectors.json',vectors)
    put('lab-session-example.json',json.loads((ROOT/'fixtures/evidence-v2/lab-session.json').read_bytes()))
    payload=[p for p in sorted(OUT.iterdir()) if p.is_file() and p.name not in ('manifest.json','manifest.sha256')]
    producers=['adapters/evidence_profiles.py','adapters/runner.py','adapters/lab_flow.py','tools/evidence_cli.py']
    manifest=dict(schema='g2-owned-evidence-contract-manifest-v1',apiVersion='2.0',profileVersion='1.0',files=[dict(path=p.name,sha256=sha(p),bytes=p.stat().st_size) for p in payload],
      producerSources=[dict(path=p,sha256=sha(ROOT/p)) for p in producers],acceptedCMP02=dict(path='contracts/cmp02-v1/manifest.json',sha256=sha(ROOT/'contracts/cmp02-v1/manifest.json')),
      consumers=dict(G4='NOT_YET_ADOPTED',G3='NOT_YET_ADOPTED',G6='NOT_YET_ADOPTED',G1='OPTIONAL_NOT_REOPENED'),scope='Synthetic/native-observation producer conformance; no deployed protocol certification, token accounting or independent consumer adoption.')
    put('manifest.json',manifest);(OUT/'manifest.sha256').write_text(sha(OUT/'manifest.json')+'  manifest.json\n',encoding='ascii',newline='\n')
    print(json.dumps(dict(manifestSha256=sha(OUT/'manifest.json'),files=len(payload))))
if __name__=='__main__':main()
