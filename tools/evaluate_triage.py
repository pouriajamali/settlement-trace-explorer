"""Actual offline small-model versus deterministic triage; bounded owned Job only."""
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time
import traceback
import urllib.request
ROOT=Path(__file__).resolve().parents[1]
OUT=Path(os.environ['G2_TEST_OUTPUT']);EVAL=ROOT/'evaluation';ASSETS=ROOT/'.local/ai'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_bytes())
def rule(facts):
    for label in [4,3,1,2,5]:
        for identity,f in facts.items():
            if label==4 and f.get('binding')=='wrong-request':return label,identity
            if label==3 and identity=='e2' and f.get('height')==facts.get('e1',{}).get('height') and f.get('hash')!=facts.get('e1',{}).get('hash'):return label,identity
            if label==1 and (f.get('response') in ('timeout','disconnected','rateLimited') or f.get('budgetCommit')=='UNKNOWN' or f.get('status') in ('pending','NEW_NATIVE_ENUM') or f.get('attestation')=='pending'):return label,identity
            if label==2 and max(f.get('blockAge',0),f.get('observationAge',0))>f.get('maxAge',10**9):return label,identity
            if label==5 and (f.get('service')=='failed' or f.get('provider')=='partial' or f.get('attestation')=='available'):return label,identity
    return 0,'e1'
def main():
    OUT.mkdir(exist_ok=True);protocol=read(EVAL/'protocol.json')
    for name,h in protocol['bindings'].items():assert sha(EVAL/name)==h,'Protocol file changed'
    assets=read(ASSETS/'assets.json')
    assert assets['modelSha256']==protocol['modelSha256'] and assets['engineArchiveSha256']==protocol['engineArchiveSha256']
    for item in assets['files']:assert sha(ASSETS/item['path'])==item['sha256'],'Asset changed'
    exe=list((ASSETS/'engine').rglob('llama-server.exe'));assert len(exe)==1;exe=exe[0]
    version=subprocess.run([str(exe),'--version'],capture_output=True,timeout=15);assert version.returncode==0 and b'12777' in version.stdout+version.stderr
    (OUT/'engine-version.txt').write_bytes(version.stdout+version.stderr)
    with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    def request(route,data=None,timeout=15):
        body=None if data is None else json.dumps(data).encode()
        req=urllib.request.Request('http://127.0.0.1:'+str(port)+route,data=body,headers={'Content-Type':'application/json'})
        with opener.open(req,timeout=timeout) as r:raw=r.read(65537)
        assert len(raw)<=65536
        return json.loads(raw)
    answers={r['id']:r for r in read(EVAL/'answers.json')};rows=[];scenario_rows=[];start=time.perf_counter()
    env=os.environ.copy();env.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',LLAMA_CACHE=str(ROOT/'.local/tmp'),TEMP=str(ROOT/'.local/tmp'),TMP=str(ROOT/'.local/tmp'))
    def completion(prompt,grammar):
        before=time.perf_counter();response=request('/completion',dict(prompt='<|im_start|>user\n'+prompt+'<|im_end|>\n<|im_start|>assistant\n',grammar=grammar,temperature=0,seed=0,n_predict=12,cache_prompt=False),25)
        return dict(raw=response['content'].strip(),milliseconds=round((time.perf_counter()-before)*1000,3),promptTokens=response.get('tokens_evaluated'),generatedTokens=response.get('tokens_predicted'))
    with (OUT/'engine.log').open('xb') as log:
        process=subprocess.Popen([str(exe),'--model',str(ASSETS/'SmolLM2-135M-Instruct-Q4_K_M.gguf'),'--host','127.0.0.1','--port',str(port),'--threads','2','--ctx-size','1024','--parallel','1','--n-gpu-layers','0','--no-webui'],cwd=exe.parent,env=env,stdout=log,stderr=subprocess.STDOUT)
        try:
            deadline=time.monotonic()+40
            while True:
                assert process.poll() is None and time.monotonic()<deadline,'model startup'
                try:
                    if request('/health',timeout=1).get('status')=='ok':break
                except OSError:time.sleep(.15)
            for case in read(EVAL/'holdout.json'):
                before=time.perf_counter();label,citation=rule(case['facts']);rule_ms=round((time.perf_counter()-before)*1000,6)
                prediction=completion((EVAL/'prompt.txt').read_text()+json.dumps(case['facts'],sort_keys=True,separators=(',',':')),(EVAL/'output.gbnf').read_text())
                match=re.fullmatch(r'([0-5]):(e[12])',prediction['raw'])
                prediction.update(label=int(match[1]) if match else None,citation=match[2] if match else None)
                rows.append(dict(id=case['id'],expected=answers[case['id']],rule=dict(label=label,citation=citation,milliseconds=rule_ms),model=prediction))
            for case in read(EVAL/'scenario-contexts.json'):
                before=time.perf_counter();choice=next(x for x in case['supported'] if x not in case['covered']);rule_ms=(time.perf_counter()-before)*1000
                prediction=completion('Choose one supported scenario number that is not already covered. Output only its digit. '+json.dumps(case),(EVAL/'scenario.gbnf').read_text())
                try:selected=int(prediction['raw'])
                except ValueError:selected=None
                scenario_rows.append(dict(id=case['id'],context=case,rule=dict(choice=choice,valid=True,novel=True,milliseconds=rule_ms),model=prediction|dict(choice=selected,valid=selected in case['supported'],novel=selected in case['supported'] and selected not in case['covered'])))
        finally:
            if process.poll() is None:process.terminate()
            try:process.wait(timeout=5)
            except subprocess.TimeoutExpired:process.kill();process.wait(timeout=5)
    def score(who):
        return dict(correctLabel=sum(x[who]['label']==x['expected']['label'] for x in rows),correctCitation=sum(x[who]['citation']==x['expected']['citation'] for x in rows),
          falseAlarm=sum(x['expected']['label']==0 and x[who]['label'] not in (0,None) for x in rows),missedIssue=sum(x['expected']['label']!=0 and x[who]['label']==0 for x in rows),
          explanationErrors=sum(x[who]['label']!=x['expected']['label'] for x in rows),unparseable=sum(x[who]['label'] is None for x in rows),sumMilliseconds=sum(x[who]['milliseconds'] for x in rows),
          scenarioValid=sum(x[who]['valid'] for x in scenario_rows),scenarioNovel=sum(x[who]['novel'] for x in scenario_rows))
    result=dict(schema='g2-local-model-evaluation-v1',protocolSha256=sha(EVAL/'protocol.json'),modelSha256=protocol['modelSha256'],model=score('model'),rule=score('rule'),cases=rows,scenarios=scenario_rows,
      remoteInferenceRequests=0,externalInferenceFee=0,electricityCost='notMeasured',wallMillisecondsIncludingStartup=round((time.perf_counter()-start)*1000,3),serverStopped=process.poll() is not None,
      generatedTokens=sum(x['model'].get('generatedTokens',0) for x in rows+scenario_rows),authority='NONE',decision='Keep deterministic template; this bounded evaluation is not evidence to delegate validity or payment decisions.')
    (OUT/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:result[k] for k in ['model','rule','wallMillisecondsIncludingStartup','serverStopped']}))
if __name__=='__main__':
    try:main()
    except BaseException:
        (OUT/'failure.txt').write_text(traceback.format_exc());raise
