"""Versioned, bounded, read-only native evidence projections. Python stdlib only.

Native JSON objects are interpreted conservatively; their exact UTF8 response is
retained as rawBody. No chain truth, signature verification or payment authority.
"""
import base64
import datetime as dt
import hashlib
import html
import json
import re
import sqlite3
import math
from contextlib import contextmanager, closing
from pathlib import Path

API = '2.0'
RPC = 'ethereum-mainnet-jsonrpc-observation-v1'
CCTP = 'circle-iris-cctp-v2-observation-v1'
LIMIT = 1024 * 1024

class EvidenceError(Exception):
    pass

def require(ok, code):
    if not ok: raise EvidenceError(code)

def canonical(o):
    return json.dumps(o,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False)

def digest(o):
    return hashlib.sha256(canonical(o).encode()).hexdigest()

def loads(raw):
    require(len(raw)<=LIMIT,'INPUT_LIMIT')
    def pairs(items):
        require(len(dict(items))==len(items),'JSON_DUPLICATE_PROPERTY')
        return dict(items)
    def no_constant(_): raise EvidenceError('JSON_NONFINITE')
    try:
        o=json.loads(raw,object_pairs_hook=pairs,parse_constant=no_constant)
        def depth(v,n=0):
            require(n<=20,'DEPTH_LIMIT')
            if isinstance(v,dict):
                for k,x in v.items(): require(isinstance(k,str),'KEY');depth(x,n+1)
            elif isinstance(v,list):
                for x in v:depth(x,n+1)
            elif isinstance(v,float):require(math.isfinite(v),'JSON_NONFINITE')
        depth(o)
        return o
    except (ValueError,RecursionError,UnicodeError):raise EvidenceError('JSON_INVALID') from None

def fields(o,names):
    require(isinstance(o,dict) and set(o)==set(names.split()),'SHAPE')

def integer(v,lo,hi):
    require(type(v) is int and lo<=v<=hi,'INTEGER')
    return v

def text(v):
    require(isinstance(v,str) and 1<=len(v)<=128 and all(32<=ord(c)<127 for c in v),'IDENTIFIER')
    return v

def stamp(s):
    require(isinstance(s,str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z',s),'TIME')
    try:return dt.datetime.fromisoformat(s[:-1]+'+00:00')
    except ValueError:raise EvidenceError('TIME') from None

def quantity(s):
    require(isinstance(s,str) and re.fullmatch(r'0x(?:0|[1-9a-f][0-9a-f]{0,63})',s),'QUANTITY')
    return int(s,16)

def hash32(s):
    require(isinstance(s,str) and re.fullmatch(r'0x[0-9a-f]{64}',s),'HASH')
    return s

def native(o):
    """Return decoded native response or a conservative transport status."""
    fields(o,'id endpoint startedAt observedAt request httpStatus transport rawBody')
    text(o['id']);text(o['endpoint']);start=stamp(o['startedAt']);end=stamp(o['observedAt'])
    require(end>=start,'TIME_ORDER')
    require(o['transport'] in ('response','timeout','disconnected','bodyLimit'),'TRANSPORT')
    require(o['httpStatus'] is None or type(o['httpStatus']) is int and 100<=o['httpStatus']<=599,'HTTP_STATUS')
    require(isinstance(o['request'],dict),'REQUEST')
    require(isinstance(o['rawBody'],str) and len(o['rawBody'])<=262144,'BODY_LIMIT')
    try:raw=base64.b64decode(o['rawBody'],validate=True)
    except (ValueError,TypeError):raise EvidenceError('BODY_BASE64') from None
    require(len(raw)<=196608,'BODY_LIMIT')
    if o['transport']!='response':return None,o['transport']
    if o['httpStatus']==429:return None,'rateLimited'
    if o['httpStatus']!=200:return None,'httpUnknown'
    try:return loads(raw),'response'
    except EvidenceError:return None,'malformed'

def observations(items):
    require(isinstance(items,list) and len(items)<=64,'OBSERVATION_LIMIT')
    seen={};unique=[];duplicates=0;last={}
    for o in items:
        require(isinstance(o,dict),'SHAPE');identity=text(o.get('id'))
        d=digest(o)
        if identity in seen:
            require(seen[identity]==d,'IDENTITY_CONFLICT');duplicates+=1;continue
        # Time order is per endpoint; sequential endpoints need not have equal
        # observation times. Canonical duplicate replay is exempt from ordering.
        when=stamp(o.get('observedAt'));endpoint=text(o.get('endpoint'))
        require(endpoint not in last or when>=last[endpoint],'TIME_ORDER')
        last[endpoint]=when;seen[identity]=d;unique.append(o)
    return unique,duplicates

def rpc_replay(t):
    fields(t,'apiVersion profile version network sdk policy evaluationAt observations')
    require(t['apiVersion']==API and t['profile']==RPC and t['version']=='1.0','PROFILE')
    require(t['network']=='ethereum-mainnet/1' and t['sdk']=='python-stdlib-jsonrpc/1','NETWORK_SDK')
    p=t['policy'];fields(p,'maxObservationAgeSeconds maxBlockAgeSeconds lagBlocks maxCompareSkewSeconds')
    for k in p:integer(p[k],0,86400 if k!='lagBlocks' else 100000)
    now=stamp(t['evaluationAt']);items,duplicates=observations(t['observations'])
    chain={};rows=[];history={};previous={}
    for o in items:
        data,status=native(o);q=o['request'];fields(q,'jsonrpc id method params')
        require(q['jsonrpc']=='2.0' and type(q['id']) is int and 0<=q['id']<=100000,'RPC_REQUEST')
        method=q['method'];params=q['params']
        require((method=='eth_chainId' and params==[]) or (method=='eth_getBlockByNumber' and isinstance(params,list) and len(params)==2 and params[0] in ('latest','safe','finalized') and params[1] is False),'METHOD_NOT_READ_ALLOWLIST')
        r=dict(evidenceId=o['id'],endpoint=o['endpoint'],method=method,tag=None if method=='eth_chainId' else params[0],status=status,
               observedAt=o['observedAt'],latencySeconds=(stamp(o['observedAt'])-stamp(o['startedAt'])).total_seconds(),
               observationAgeSeconds=(now-stamp(o['observedAt'])).total_seconds(),blockAgeSeconds=None,height=None,blockHash=None,
               commitment='unknown',freshness='unknown',expiry='unknown',reorg='unassessed',chainBinding='unknown',nativeSha256=hashlib.sha256(base64.b64decode(o['rawBody'])).hexdigest())
        try:
            require(isinstance(data,dict) and data.get('jsonrpc')=='2.0' and type(data.get('id')) is int and data['id']==q['id'],'responseMismatch')
            require(('result' in data)^('error' in data),'responseMismatch')
            if 'error' in data:raise EvidenceError('rpcError')
            value=data['result']
            if method=='eth_chainId':
                n=quantity(value);chain[o['endpoint']]=n
                r.update(status='observed' if n==1 else 'networkMismatch',chainBinding='mainnet' if n==1 else 'mismatch')
            else:
                require(isinstance(value,dict),'missing')
                height=quantity(value.get('number'));h=hash32(value.get('hash'));hash32(value.get('parentHash'));ts=quantity(value.get('timestamp'))
                block_time=dt.datetime.fromtimestamp(ts,dt.timezone.utc)
                age=(stamp(o['observedAt'])-block_time).total_seconds()
                require(age>=0 and r['observationAgeSeconds']>=0,'clockUnknown')
                r.update(status='observed',height=height,blockHash=h,blockAgeSeconds=age,
                         commitment='providerReported:'+params[0],freshness='staleBlock' if age>p['maxBlockAgeSeconds'] else 'current',
                         expiry='expiredObservation' if r['observationAgeSeconds']>p['maxObservationAgeSeconds'] else 'withinPolicy')
                key=(o['endpoint'],height)
                if key in history and history[key]!=h:r['reorg']='sameHeightHashChanged'
                else:r['reorg']='noConflictObserved'
                history[key]=h
                key=(o['endpoint'],params[0]);last=previous.get(key)
                if last and height<last['height']:r['reorg']='heightRegressed'
                elif last and height==last['height']+1 and value['parentHash']!=last['blockHash']:r['reorg']='parentMismatch'
                previous[key]=r
        except (EvidenceError,ValueError,OverflowError,OSError) as e:
            if status=='response':r['status']=str(e) if isinstance(e,EvidenceError) else 'nativeInvalid'
        rows.append(r)
    # A fresh chain declaration must precede a block observation on that endpoint.
    last_chain={}
    for r in rows:
        if r['method']=='eth_chainId':last_chain[r['endpoint']]=r
        else:
            c=last_chain.get(r['endpoint'])
            if c and c['status']=='observed' and 0<=(stamp(r['observedAt'])-stamp(c['observedAt'])).total_seconds()<=p['maxObservationAgeSeconds']:
                r['chainBinding']='mainnet'
            else:
                r['chainBinding']='unknown' if not c or c['status']!='networkMismatch' else 'mismatch'
                if r['status']=='observed':r['status']='chainUnbound';r['freshness']='unknown';r['commitment']='unknown'
    comparisons=[]
    latest={r['endpoint']:r for r in rows if r['tag']=='latest'}
    endpoints=sorted(latest)
    for i,a in enumerate(endpoints):
        for b in endpoints[i+1:]:
            left,right=latest[a],latest[b];skew=abs((stamp(left['observedAt'])-stamp(right['observedAt'])).total_seconds())
            gap=None;outcome='unknown'
            if all(r['status']=='observed' and r['expiry']=='withinPolicy' for r in (left,right)):
                gap=left['height']-right['height']
                outcome=('timeSkew' if skew>p['maxCompareSkewSeconds'] else
                         'hashConflict' if gap==0 and left['blockHash']!=right['blockHash'] else
                         'heightLag' if abs(gap)>p['lagBlocks'] else 'withinPolicy')
            comparisons.append(dict(left=left['evidenceId'],right=right['evidenceId'],timeSkewSeconds=skew,heightDifference=gap,status=outcome))
    return dict(apiVersion=API,profile=RPC,version='1.0',traceDigest=digest(t),duplicates=duplicates,observations=rows,comparisons=comparisons,
                chainTruth='notVerified',expiryMeaning='localObservationPolicyOnly',original=t)

def cctp_replay(t):
    fields(t,'apiVersion profile version trust query observations')
    require(t['apiVersion']==API and t['profile']==CCTP and t['version']=='1.0','PROFILE')
    trust=t['trust'];fields(trust,'authority sourceDomain destinationDomain requiredFinality cctpVersion')
    require(trust['authority']=='circle-iris-report' and type(trust['cctpVersion']) is int and trust['cctpVersion']==2,'TRUST_VERSION')
    for k in ('sourceDomain','destinationDomain'):integer(trust[k],0,2**32-1)
    require(trust['sourceDomain']!=trust['destinationDomain'],'DOMAIN')
    require((trust['sourceDomain'],trust['destinationDomain'])==(0,6),'DOMAIN_PROFILE_UNSUPPORTED')
    integer(trust['requiredFinality'],1,2**32-1)
    q=t['query'];fields(q,'transactionHash eventNonce');hash32(q['transactionHash']);text(q['eventNonce'])
    items,duplicates=observations(t['observations']);rows=[]
    for o in items:
        data,status=native(o);request=o['request'];fields(request,'method path transactionHash')
        require(request==dict(method='GET',path='/v2/messages/'+str(trust['sourceDomain']),transactionHash=q['transactionHash']),'QUERY_BINDING')
        r=dict(evidenceId=o['id'],observedAt=o['observedAt'],status=status,send='unknown',verify='notPerformed',execute='unknown',receive='unknown',
               attestation='unknown',finality='unknown',amountBurnedAtomic=None,feeExecutedAtomic=None,expirationBlock=None,expiry='destinationHeightNotObserved',
               messageSha256=None,trustDigest=digest(trust),amountUnit='sourceBurnTokenAtomic')
        try:
            require(isinstance(data,dict) and data.get('sourceTxHash')==q['transactionHash'],'txBindingUnknown')
            messages=data.get('messages');require(isinstance(messages,list) and len(messages)<=64,'messagesUnknown')
            selected=[m for m in messages if isinstance(m,dict) and m.get('eventNonce')==q['eventNonce']]
            require(len(selected)==1,'messageMissing' if not selected else 'ambiguousMessage')
            m=selected[0];require(type(m.get('cctpVersion')) is int and m['cctpVersion']==2,'nativeVersionUnknown')
            state=m.get('status');require(state in ('complete','pending'),'nativeStatusUnknown')
            r.update(status='observed',send='providerMessageObserved',attestation='pending' if state=='pending' else 'unknown')
            if state=='complete':
                msg=m.get('message');att=m.get('attestation')
                require(isinstance(msg,str) and re.fullmatch('0x(?:[0-9a-fA-F]{2}){376,65536}',msg),'messageEncodingUnknown')
                require(isinstance(att,str) and re.fullmatch('0x(?:[0-9a-fA-F]{2})+',att),'attestationUnknown')
                b=bytes.fromhex(msg[2:]);u=lambda a,z:int.from_bytes(b[a:z],'big')
                require(u(0,4)==1 and u(148,152)==1,'messageVersionUnknown')
                require(u(4,8)==trust['sourceDomain'] and u(8,12)==trust['destinationDomain'],'domainBindingUnknown')
                require(u(140,144)<=u(144,148),'thresholdContradiction')
                require(u(312,344)<=u(280,312),'feeContradiction')
                r.update(attestation='reportedAvailable',finality='reportedThresholdMet' if u(144,148)>=trust['requiredFinality'] else 'reportedThresholdBelowRequired',
                         amountBurnedAtomic=str(u(216,248)),feeExecutedAtomic=str(u(312,344)),expirationBlock=str(u(344,376)),
                         messageSha256=hashlib.sha256(b).hexdigest())
                # Body identifies source token/recipient, not a destination credit.
                r['burnTokenBytes32']='0x'+b[152:184].hex();r['mintRecipientBytes32']='0x'+b[184:216].hex()
        except EvidenceError as e:
            if status=='response':r['status']=str(e)
        rows.append(r)
    return dict(apiVersion=API,profile=CCTP,version='1.0',traceDigest=digest(t),duplicates=duplicates,observations=rows,
                resend='notAuthorized',cryptographicVerification='notPerformed',original=t)

def replay(t):
    require(isinstance(t,dict),'SHAPE')
    try:encoded=canonical(t).encode()
    except (ValueError,RecursionError,TypeError):raise EvidenceError('JSON_INVALID') from None
    require(len(encoded)<=LIMIT,'INPUT_LIMIT')
    if t.get('profile')==RPC:return rpc_replay(t)
    if t.get('profile')==CCTP:return cctp_replay(t)
    raise EvidenceError('PROFILE')

def to_html(result):
    if result.get('timelineVersion')=='1.0':
        from .timeline_view import to_html as timeline_html
        return timeline_html(result)
    escaped=html.escape(json.dumps(result,indent=2,ensure_ascii=True))
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
      '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">'
      '<title>Settlement evidence</title><style>body{font:16px system-ui;background:#101923;color:#e7eef5;margin:3rem;max-width:1100px}pre{white-space:pre-wrap;overflow-wrap:anywhere;padding:1.5rem;background:#172635}p{line-height:1.6}</style>'
      '<h1>Settlement evidence</h1><p>Observation, asset receipt, service outcome and synthetic LAB accounting are separate claims. '
      'Provider assertions are not consensus or signature verification. No payment or retry controls.</p>'
      '<details open><summary>Runner result and native evidence</summary><pre id="runner-result">'+escaped+'</pre></details></html>')

class Recorder:
    """Append-only version1 SQLite store; whole trace is the immutable payload."""
    def __init__(self,path):self.path=Path(path).resolve()
    def create(self):
        with self.path.open('xb'):pass
        with closing(sqlite3.connect(self.path)) as c:
            c.executescript('PRAGMA application_id=1194471986;PRAGMA user_version=1;PRAGMA journal_mode=DELETE;PRAGMA synchronous=FULL;'
              'CREATE TABLE evidence(id TEXT PRIMARY KEY,sha256 TEXT NOT NULL,payload TEXT NOT NULL) STRICT;'
              "CREATE TRIGGER no_update BEFORE UPDATE ON evidence BEGIN SELECT RAISE(ABORT,'immutable'); END;"
              "CREATE TRIGGER no_delete BEFORE DELETE ON evidence BEGIN SELECT RAISE(ABORT,'immutable'); END;")
        return self
    @contextmanager
    def _open(self):
        c=sqlite3.connect(self.path.as_uri()+'?mode=rw',uri=True,timeout=1)
        try:
            require(c.execute('PRAGMA application_id').fetchone()[0]==1194471986 and c.execute('PRAGMA user_version').fetchone()[0]==1,'STORE_VERSION')
            require(c.execute('PRAGMA journal_mode').fetchone()[0].lower()=='delete','STORE_JOURNAL_MODE')
            c.execute('PRAGMA synchronous=FULL')
            yield c
        finally:
            c.close()
    def append(self,identity,t,*,_probe=lambda _:None):
        text(identity);replay(t);body=canonical(t);require(len(body.encode())<=LIMIT,'INPUT_LIMIT')
        with self._open() as c:
            c.execute('BEGIN IMMEDIATE')
            row=c.execute('SELECT sha256,payload FROM evidence WHERE id=?',(identity,)).fetchone()
            if row:
                require(row==(digest(t),body),'IDENTITY_CONFLICT');return digest(t)
            count,size=c.execute('SELECT COUNT(*),COALESCE(SUM(length(payload)),0) FROM evidence').fetchone()
            require(count<128 and size+len(body)<=16*LIMIT,'STORE_LIMIT')
            c.execute('INSERT INTO evidence VALUES(?,?,?)',(identity,digest(t),body));_probe('before_commit');c.commit();_probe('after_commit')
        return digest(t)
    def read(self,identity):
        with self._open() as c:row=c.execute('SELECT payload,sha256 FROM evidence WHERE id=?',(text(identity),)).fetchone()
        require(row is not None,'EVIDENCE_MISSING');o=loads(row[0]);require(digest(o)==row[1],'STORE_DIGEST');return replay(o)

def migrate_v1(trace):
    """Lossless explicit wrapper, not a rewrite of old profile semantics."""
    require(isinstance(trace,dict) and trace.get('traceVersion')=='1.0' and trace.get('profile')=='lifi-status-observation-v1','MIGRATION_PROFILE')
    return dict(apiVersion=API,kind='legacy-lifi',trace=trace)
