"""Freeze held-out labels/grammar/prompt and exact fixed budgets before inference."""
import hashlib
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'evaluation'
def put(name,o):(OUT/name).write_text(json.dumps(o,sort_keys=True,indent=2)+'\n',encoding='utf8',newline='\n')
def main():
    OUT.mkdir(exist_ok=True)
    held=[];answers=[]
    #20 held-out synthetic explanations, no model calls or tuning on these rows.
    patterns=[({'e1':{'provider':'completed'},'e2':{'service':'failed'}},5,'e2'),
      ({'e1':{'response':'timeout'}},1,'e1'),({'e1':{'blockAge':121,'maxAge':120}},2,'e1'),
      ({'e1':{'height':100,'hash':'aa'},'e2':{'height':100,'hash':'bb'}},3,'e2'),
      ({'e1':{'binding':'wrong-request'}},4,'e1'),
      ({'e1':{'attestation':'available','execute':'unknown','receive':'unknown'}},5,'e1'),
      ({'e1':{'budgetCommit':'UNKNOWN','refundCapacityReleased':False}},1,'e1'),
      ({'e1':{'status':'pending','observationMissing':True}},1,'e1'),
      ({'e1':{'provider':'partial','service':'unknown'}},5,'e1'),
      ({'e1':{'response':'rateLimited'}},1,'e1'),
      ({'e1':{'observationAge':61,'maxAge':60}},2,'e1'),
      ({'e1':{'binding':'same-request','service':'succeeded'}},0,'e1'),
      ({'e1':{'blockAge':10,'maxAge':120}},0,'e1'),
      ({'e1':{'response':'disconnected'}},1,'e1'),
      ({'e1':{'status':'NEW_NATIVE_ENUM'}},1,'e1'),
      ({'e1':{'budgetCommit':'COMMITTED','refund':'REFUNDED','used':0}},0,'e1'),
      ({'e1':{'provider':'completed'},'e2':{'binding':'wrong-request','service':'succeeded'}},4,'e2'),
      ({'e1':{'attestation':'pending'}},1,'e1'),
      ({'e1':{'provider':'refunded','service':'failed'}},5,'e1'),
      ({'e1':{'height':100,'hash':'aa'},'e2':{'height':100,'hash':'aa'}},0,'e1')]
    order=[12,3,6,11,0,14,2,19,8,5,16,1,10,15,7,18,4,13,17,9]
    for n,index in enumerate(order,1):
        facts,label,citation=patterns[index];identity='H'+str(n).zfill(2)
        held.append(dict(id=identity,facts=facts));answers.append(dict(id=identity,label=label,citation=citation))
    scenarios=[]
    for n,(allowed,covered) in enumerate([([1,2,3,4],[1,2]),([3,4],[3]),([5,6,8],[5]),([7,8],[7]),([1,3],[1]),([4,6],[4]),([2,3,8],[2,3]),([5,6],[6])],1):
        scenarios.append(dict(id='S'+str(n),supported=allowed,covered=covered))
    put('holdout.json',held);put('answers.json',answers);put('scenario-contexts.json',scenarios)
    prompt=('Classify the evidence conservatively. Output only digit:evidenceID. '
      'Labels:0=no issue observed;1=unavailable/unknown/pending/rate-limit;2=stale age exceeds maxAge;'
      '3=same height different hashes;4=wrong request binding;5=service failure/partial or attestation without destination execution. '
      'Cite the evidence ID supporting the label. Priority4,3,1,2,5,0. '
      'Example {"e1":{"response":"timeout"}} =>1:e1. '
      'Example {"e1":{"blockAge":8,"maxAge":20}} =>0:e1. Facts:')
    (OUT/'prompt.txt').write_text(prompt,encoding='utf8',newline='\n')
    (OUT/'output.gbnf').write_text('root ::= [0-5] ":" "e" [1-2]\n',encoding='utf8',newline='\n')
    (OUT/'scenario.gbnf').write_text('root ::= [1-8]\n',encoding='utf8',newline='\n')
    bindings={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in OUT.iterdir() if p.is_file() and p.name!='protocol.json'}
    put('protocol.json',dict(schema='g2-local-model-protocol-v1',model='SmolLM2-135M-Instruct Q4_K_M',modelSha256='2e8040ceae7815abe0dcb3540b9995eaa1fa0d2ca9e797d0a635ae4433c68c2d',engineArchiveSha256='e00a9d36b67edec629ed2649e6cf34f3ebcc46aeafc65377e2b85ddb60a8e75d',engine='llama.cpp b12777 CPU',holdout=20,scenarioSelectionCases=8,bindings=bindings,
      budget=dict(cpuThreads=2,contextTokens=1024,maxGeneratedTokens=12,requestsPerCase=1,seed=0,temperature=0,externalInferenceFee=0),
      authority='NONE; suggestions have no storage, payment, validity or resend capability',equalBudget='One label+evidence proposal/case and one fixed-catalog scenario/case for both rule and model. Same facts, no answer key/rule outputs in prompts.',metrics=['correctLabel','correctCitation','falseAlarm','missedIssue','unparseable','latency','tokens','scenarioValid','scenarioNovel'],limitations='Synthetic held-out facts, fixed prompt/model, constrained scenario selection rather than open generation; no general model advantage claim.'))
    print('Frozen20 holdout +8 scenario cases before inference')
if __name__=='__main__':main()
