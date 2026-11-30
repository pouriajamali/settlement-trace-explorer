"""Original synthetic native fixtures with literal, independently specified answers.
Never fetches live data or imports a production adapter.
"""
import base64
import copy
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'fixtures/evidence-v2'
RPC='ethereum-mainnet-jsonrpc-observation-v1';CCTP='circle-iris-cctp-v2-observation-v1'
T='2026-11-30T12:00:00Z';TS=1796040000
TX='0x'+'a'*64
def raw(o):return base64.b64encode(json.dumps(o,separators=(',',':')).encode()).decode()
def obs(identity='block',endpoint='a',method='eth_getBlockByNumber',params=None,result=None):
    return dict(id=identity,endpoint=endpoint,startedAt=T,observedAt=T,request=dict(jsonrpc='2.0',id=1,method=method,params=['latest',False] if params is None else params),httpStatus=200,transport='response',rawBody=raw(dict(jsonrpc='2.0',id=1,result=result)))
def chain(endpoint='a',n='0x1'):return obs('chain-'+endpoint,endpoint,'eth_chainId',[],n)
def block(height=100,h='1',parent='0',ts=TS):return dict(number=hex(height),hash='0x'+h*64,parentHash='0x'+parent*64,timestamp=hex(ts),extraNativeField='preserve <script>')
def rpc(rows):return dict(apiVersion='2.0',profile=RPC,version='1.0',network='ethereum-mainnet/1',sdk='python-stdlib-jsonrpc/1',policy=dict(maxObservationAgeSeconds=60,maxBlockAgeSeconds=120,lagBlocks=3,maxCompareSkewSeconds=10),evaluationAt=T,observations=rows)
def message(amount=5000,source=0,destination=6,threshold=2000,version=1):
    b=bytearray(376)
    for a,z,n in [(0,4,version),(4,8,source),(8,12,destination),(140,144,1000),(144,148,threshold),(148,152,1),(216,248,amount),(280,312,100),(312,344,10),(344,376,123456)]:b[a:z]=n.to_bytes(z-a,'big')
    b[152:184]=bytes.fromhex('11'*32);b[184:216]=bytes.fromhex('22'*32)
    return '0x'+b.hex()
def cctp(msg=None):
    m=dict(eventNonce='7',cctpVersion=2,status='complete',message=message() if msg is None else msg,attestation='0x1234',forwardState='EXECUTED_UNTRUSTED',arbitrary='preserve')
    o=dict(id='iris',endpoint='iris-synthetic',startedAt=T,observedAt=T,request=dict(method='GET',path='/v2/messages/0',transactionHash=TX),httpStatus=200,transport='response',rawBody=raw(dict(sourceTxHash=TX,messages=[m])))
    return dict(apiVersion='2.0',profile=CCTP,version='1.0',trust=dict(authority='circle-iris-report',sourceDomain=0,destinationDomain=6,requiredFinality=2000,cctpVersion=2),query=dict(transactionHash=TX,eventNonce='7'),observations=[o])
def main():
    OUT.mkdir(exist_ok=True)
    cases=[]
    def add(name,t,expected):cases.append(dict(id=name,input=t,expected=expected))
    def rcase(name,change,expected):
        t=rpc([chain(),obs(result=block())]);change(t);add(name,t,expected)
    rcase('rpc-current',lambda t:None,{'status':'observed','freshness':'current','expiry':'withinPolicy','height':100,'commitment':'providerReported:latest'})
    rcase('rpc-observation-expired',lambda t:t.update(evaluationAt='2026-11-30T12:02:00Z'),{'expiry':'expiredObservation','freshness':'current'})
    rcase('rpc-old-block',lambda t:t['observations'][-1].update(rawBody=raw(dict(jsonrpc='2.0',id=1,result=block(ts=TS-121)))),{'freshness':'staleBlock','status':'observed'})
    for tag in ('safe','finalized'):
        rcase('rpc-'+tag,lambda t,tag=tag:t['observations'][-1]['request'].update(params=[tag,False]),{'commitment':'providerReported:'+tag,'status':'observed'})
    rcase('rpc-null',lambda t:t['observations'][-1].update(rawBody=raw(dict(jsonrpc='2.0',id=1,result=None))),{'status':'missing','height':None})
    rcase('rpc-429',lambda t:t['observations'][-1].update(httpStatus=429),{'status':'rateLimited','height':None})
    rcase('rpc-error',lambda t:t['observations'][-1].update(rawBody=raw(dict(jsonrpc='2.0',id=1,error=dict(code=-32000,message='unknown')))),{'status':'rpcError'})
    rcase('rpc-truncated',lambda t:t['observations'][-1].update(rawBody=base64.b64encode(b'{"result":').decode()),{'status':'malformed'})
    rcase('rpc-wrong-response-id',lambda t:t['observations'][-1].update(rawBody=raw(dict(jsonrpc='2.0',id=99,result=block()))),{'status':'responseMismatch'})
    rcase('rpc-wrong-chain',lambda t:t['observations'][0].update(rawBody=raw(dict(jsonrpc='2.0',id=1,result='0x2'))),{'status':'chainUnbound','chainBinding':'mismatch','commitment':'unknown'})
    rcase('rpc-missing-chain',lambda t:t['observations'].pop(0),{'status':'chainUnbound','height':100})
    rcase('rpc-future-block',lambda t:t['observations'][-1].update(rawBody=raw(dict(jsonrpc='2.0',id=1,result=block(ts=TS+1)))),{'status':'clockUnknown','height':None})
    for transport in ('timeout','disconnected','bodyLimit'):
        rcase('rpc-'+transport,lambda t,transport=transport:t['observations'][-1].update(transport=transport),{'status':transport,'height':None})
    for name,b,expect in [('same-height-change',block(h='2'), 'sameHeightHashChanged'),('regression',block(height=99),'heightRegressed'),('parent-change',block(height=101,parent='f'),'parentMismatch')]:
        t=rpc([chain(),obs('old',result=block()),obs('new',result=b)]);add('rpc-'+name,t,{'reorg':expect})
    for name,second,time,expect in [('lag',90,T,'heightLag'),('equal',100,T,'withinPolicy'),('skew',100,'2026-11-30T12:00:20Z','timeSkew')]:
        t=rpc([chain(),obs(result=block()),chain('b'),obs('other','b',result=block(second))]);t['evaluationAt']=time;t['observations'][-1]['observedAt']=time
        add('rpc-compare-'+name,t,{'comparison':expect})
    t=rpc([chain(),obs(result=block()),chain('b'),obs('other','b',result=block(h='2'))]);add('rpc-compare-conflict',t,{'comparison':'hashConflict'})
    t=rpc([chain(),obs(result=block())]);t['observations'].append(copy.deepcopy(t['observations'][-1]));add('rpc-duplicate',t,{'duplicates':1})
    add('cctp-complete',cctp(),{'status':'observed','attestation':'reportedAvailable','verify':'notPerformed','execute':'unknown','receive':'unknown','amountBurnedAtomic':'5000','finality':'reportedThresholdMet'})
    add('cctp-uint256',cctp(message(2**256-1)),{'amountBurnedAtomic':str(2**256-1)})
    add('cctp-domain-mismatch',cctp(message(source=7)),{'status':'domainBindingUnknown','attestation':'unknown','receive':'unknown'})
    add('cctp-message-version',cctp(message(version=2)),{'status':'messageVersionUnknown'})
    add('cctp-short',cctp('0x1234'),{'status':'messageEncodingUnknown'})
    add('cctp-finality-below',cctp(message(threshold=1000)),{'finality':'reportedThresholdBelowRequired','receive':'unknown'})
    for name,field,value,expected in [('pending','status','pending',{'attestation':'pending','receive':'unknown'}),('unknown-status','status','NEW_STATE',{'status':'nativeStatusUnknown'}),('native-version','cctpVersion',3,{'status':'nativeVersionUnknown'}),('missing-attestation','attestation','PENDING',{'status':'attestationUnknown'})]:
        t=cctp();data=json.loads(base64.b64decode(t['observations'][0]['rawBody']));data['messages'][0][field]=value;t['observations'][0]['rawBody']=raw(data);add('cctp-'+name,t,expected)
    for name,mutate,expected in [('wrong-tx',lambda d:d.update(sourceTxHash='0x'+'b'*64),'txBindingUnknown'),('missing',lambda d:d.update(messages=[]),'messageMissing'),('ambiguous',lambda d:d['messages'].append(copy.deepcopy(d['messages'][0])),'ambiguousMessage')]:
        t=cctp();data=json.loads(base64.b64decode(t['observations'][0]['rawBody']));mutate(data);t['observations'][0]['rawBody']=raw(data);add('cctp-'+name,t,{'status':expected,'receive':'unknown'})
    for transport in ('timeout','disconnected'):
        t=cctp();t['observations'][0]['transport']=transport;add('cctp-'+transport,t,{'status':transport,'receive':'unknown'})
    t=cctp();t['observations'][0]['httpStatus']=429;add('cctp-rate-limit',t,{'status':'rateLimited','receive':'unknown'})
    t=cctp();t['observations'].append(copy.deepcopy(t['observations'][0]));add('cctp-duplicate',t,{'duplicates':1,'receive':'unknown'})
    t=cctp();later=copy.deepcopy(t['observations'][0]);later.update(id='iris-later',observedAt='2026-11-30T12:00:30Z');d=json.loads(base64.b64decode(t['observations'][0]['rawBody']));d['messages'][0]['status']='pending';t['observations'][0]['rawBody']=raw(d);t['observations'].append(later);add('cctp-delayed-attestation',t,{'attestation':'reportedAvailable','execute':'unknown','receive':'unknown'})
    t=cctp();t['observations'][0]['rawBody']=base64.b64encode(b'{').decode();add('cctp-malformed',t,{'status':'malformed','receive':'unknown'})
    (OUT/'cases.json').write_text(json.dumps(dict(schema='g2-independent-native-cases-v1',cases=cases),indent=2)+'\n',encoding='utf-8',newline='\n')
    (OUT/'rpc-demo.json').write_text(json.dumps(cases[0]['input'],indent=2)+'\n',encoding='utf-8',newline='\n')
    (OUT/'cctp-demo.json').write_text(json.dumps(cctp(),indent=2)+'\n',encoding='utf-8',newline='\n')
    task=dict(requestId='synthetic-task-1',task='summarize',model='fixture-model',inputDigest='a'*64,expectedOutputDigest='b'*64,chargeMinor=125,unit='LAB',scale=2)
    # Hash definition independent of production modules.
    import hashlib
    binding=hashlib.sha256(json.dumps(task,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    session=dict(apiVersion='2.0',kind='lab-service-session',task=task,service=dict(bindingDigest=binding,state='failed',outputDigest='b'*64,observedAt=T),actions=[dict(requestId=r,operation=o,reservationId='r1',amountMinor=n) for r,o,n in [('reserve1','reserve',125),('charge1','commit',0),('too-much','refund',126),('refund1','refund',125)]])
    (OUT/'lab-session.json').write_text(json.dumps(session,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps(dict(cases=len(cases),synthetic=True)))
if __name__=='__main__':main()
