"""Unified2.0 local CLI. Optional capture is read-allowlisted, bounded, no retries."""
import argparse
import base64
import datetime as dt
import json
import sqlite3
from pathlib import Path
import subprocess
import sys
import urllib.request
import urllib.error

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from adapters import evidence_profiles as e
from adapters.lab_flow import run as lab_run
from adapters.lab_budget import Budget, NativeLab, BudgetError
from adapters.runner import replay as unified_replay
from adapters.runner import timeline

ENDPOINTS={'publicnode':'https://ethereum-rpc.publicnode.com','cloudflare':'https://cloudflare-eth.com'}

def read(path):
    p=Path(path);e.require(p.stat().st_size<=e.LIMIT,'INPUT_LIMIT');return e.loads(p.read_bytes())

def write_new(path,value):
    with Path(path).open('x',encoding='utf-8',newline='\n') as f:f.write(json.dumps(value,indent=2,ensure_ascii=True)+'\n')

def legacy(t,cli):
    return unified_replay(t,cli)

def capture(endpoint_names):
    names=endpoint_names.split(',');e.require(1<=len(names)<=2 and len(set(names))==len(names) and all(n in ENDPOINTS for n in names),'ENDPOINT_ALLOWLIST')
    now=lambda:dt.datetime.now(dt.timezone.utc).isoformat(timespec='microseconds').replace('+00:00','Z')
    rows=[];opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for name in names:
        for number,(method,params) in enumerate([('eth_chainId',[]),*[( 'eth_getBlockByNumber',[tag,False]) for tag in ('latest','safe','finalized')]],1):
            request=dict(jsonrpc='2.0',id=number,method=method,params=params);start=now();code=None;raw=b'';transport='response'
            req=urllib.request.Request(ENDPOINTS[name],data=e.canonical(request).encode(),headers={'Content-Type':'application/json','User-Agent':'SettlementTraceExplorer/2.0'})
            try:
                with opener.open(req,timeout=5) as r:code=r.status;raw=r.read(196609)
                if len(raw)>196608:raw=raw[:196608];transport='bodyLimit'
            except urllib.error.HTTPError as ex:code=ex.code;raw=ex.read(196608)
            except TimeoutError:transport='timeout'
            except OSError:transport='disconnected'
            rows.append(dict(id=name+'-'+str(number),endpoint=name,startedAt=start,observedAt=now(),request=request,httpStatus=code,transport=transport,rawBody=base64.b64encode(raw).decode()))
    return dict(apiVersion='2.0',profile=e.RPC,version='1.0',network='ethereum-mainnet/1',sdk='python-stdlib-jsonrpc/1',
                policy=dict(maxObservationAgeSeconds=60,maxBlockAgeSeconds=1800,lagBlocks=3,maxCompareSkewSeconds=10),evaluationAt=now(),observations=rows)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--journal-cli',default=str(ROOT/'artifacts/package/TraceCli.dll'));p.add_argument('--prepared',default=str(ROOT/'.local/dependencies/ledger-prepared'))
    p.add_argument('--cmp06-policy',help='Operator-owned pinned trust/full expected context, never read from the trace')
    sub=p.add_subparsers(dest='cmd',required=True)
    a=sub.add_parser('replay');a.add_argument('input');a.add_argument('--html')
    a=sub.add_parser('timeline');a.add_argument('input');a.add_argument('--html')
    a=sub.add_parser('capture-rpc');a.add_argument('output');a.add_argument('--endpoints',default='publicnode,cloudflare')
    a=sub.add_parser('record');a.add_argument('store');a.add_argument('identity');a.add_argument('input');a.add_argument('--create',action='store_true')
    a=sub.add_parser('read');a.add_argument('store');a.add_argument('identity');a.add_argument('--html')
    a=sub.add_parser('migrate-v1');a.add_argument('input');a.add_argument('output')
    a=sub.add_parser('lab');a.add_argument('store');a.add_argument('input');a.add_argument('--html')
    a=p.parse_args()
    if a.cmd=='timeline':result=timeline(read(a.input),a.journal_cli)
    elif a.cmd=='capture-rpc':
        e.require(not Path(a.output).exists(),'OUTPUT_EXISTS');t=capture(a.endpoints);write_new(a.output,t);result=e.replay(t)
    elif a.cmd=='migrate-v1':
        t=read(a.input);legacy(e.migrate_v1(t),a.journal_cli);result=e.migrate_v1(t);write_new(a.output,result)
    elif a.cmd=='record':
        r=e.Recorder(a.store)
        if a.create:r.create()
        result=dict(apiVersion='2.0',identity=a.identity,digest=r.append(a.identity,read(a.input)))
    elif a.cmd=='read':result=e.Recorder(a.store).read(a.identity)
    elif a.cmd=='lab':result=lab_run(read(a.input),Budget(a.store,NativeLab(a.journal_cli,a.prepared)))
    else:
        t=read(a.input)
        result=unified_replay(t,a.journal_cli,cmp06_policy=read(a.cmp06_policy) if a.cmp06_policy else None)
    if getattr(a,'html',None):
        with Path(a.html).open('x',encoding='utf-8',newline='\n') as f:f.write(e.to_html(result))
    print(json.dumps(result,indent=2,ensure_ascii=True));return 0

if __name__=='__main__':
    try:raise SystemExit(main())
    except (e.EvidenceError,BudgetError) as ex:
        print(json.dumps(dict(error=str(ex),status=getattr(ex,'status','INVALID'))),file=sys.stderr);raise SystemExit(2)
    except (OSError,sqlite3.Error,subprocess.TimeoutExpired):
        print('{"error":"IO_UNKNOWN","status":"UNKNOWN"}',file=sys.stderr);raise SystemExit(5)
