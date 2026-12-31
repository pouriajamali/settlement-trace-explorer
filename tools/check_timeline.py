# Copyright (c) 2026 Pouria Jamali. SPDX-License-Identifier: MIT
"""Black-box timeline contract and HTML links against literal independent expected rows."""
import copy
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
OUT=Path(os.environ['G2_TEST_OUTPUT']);checks=[];actual=[]
def check(name,ok):
    if not ok:raise AssertionError(name)
    checks.append(name)
def cli(*args):
    return subprocess.run([sys.executable,'tools/evidence_cli.py',*map(str,args)],cwd=ROOT,capture_output=True,timeout=30)
class Page(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.ids=[];self.hrefs=[];self.tags=[];self.raw=[];self.active=False;self.safe=True
    def handle_starttag(self,tag,attrs):
        a=dict(attrs);self.tags.append(tag)
        if 'id' in a:self.ids.append(a['id'])
        if 'href' in a:self.hrefs.append(a['href'])
        if tag=='pre' and a.get('id')=='runner-result':self.active=True
        self.safe=self.safe and not any(k.lower().startswith('on') for k in a)
    def handle_endtag(self,tag):
        if tag=='pre':self.active=False
    def handle_data(self,s):
        if self.active:self.raw.append(s)
def main():
    cases=json.loads((ROOT/'fixtures/timeline/cases.json').read_bytes())['cases']
    dll=ROOT/'artifacts/package/TraceCli.dll'
    def run(name,t):
        f=OUT/(name+'.json');f.write_text(json.dumps(t),encoding='utf8');h=OUT/(name+'.html')
        p=cli('timeline',f,'--html',h);check(name+' CLI exit0',p.returncode==0)
        r=json.loads(p.stdout);page=Page();page.feed(h.read_text(encoding='utf8'))
        check(name+' shared viewer result',json.loads(''.join(page.raw))==r)
        check(name+' local links only',all(x.startswith('#') and x[1:] in page.ids for x in page.hrefs))
        check(name+' unique anchors',len(set(page.ids))==len(page.ids))
        check(name+' no active content',page.safe and not set(page.tags)&{'script','iframe','img','object','embed','form','button','input'})
        check(name+' no authority',r['resend']=='notAuthorized' and r['financialEffects']==0)
        check(name+' original bytes meaning',r['originalTrace']==t and r['legacyResult']['originalTrace']==t)
        check(name+' unchanged v1',r['legacyResult']==json.loads(subprocess.check_output(['dotnet',str(dll),'replay-stdin'],input=json.dumps(t).encode(),timeout=30)))
        # Resolve every source pointer independently in the original input.
        sources={e['ref']:e for e in r['evidence']};gaps={g['ref'] for g in r['gaps']}
        for ref,e in sources.items():
            i=int(e['sourcePointer'].rsplit('/',1)[1]);event=t['events'][i]
            check(name+' pointer '+ref,(e['eventId'],e['kind'],e['observedAt'])==(event['id'],event['kind'],event['observedAt']))
            check(name+' duplicate indices '+ref,all(t['events'][j]==event for j in e['occurrences']))
        for point in r['points']:
            i=point['index'];check(name+' actual observation time '+str(i),point['observedAt']==t['events'][i]['observedAt'])
            for axis,d in point['decisions'].items():
                check(name+' link '+str(i)+' '+axis,bool(d['evidenceRefs'] or d['gapRefs']) and all(x in sources for x in d['evidenceRefs']) and all(x in gaps for x in d['gapRefs']))
                check(name+' no future evidence '+str(i)+' '+axis,all(sources[x]['occurrences'][0]<=i for x in d['evidenceRefs']))
            check(name+' immutable resend '+str(i),point['decisions']['resend']['value']=='notAuthorized')
        if name in ('completed-missing-receipt-service-failed','conflicting-terminal-reports'):
            check(name+' deterministic restart',json.loads(cli('timeline',f).stdout)==r)
            original=h.read_bytes();p=cli('timeline',f,'--html',h)
            check(name+' refuses overwrite',p.returncode==5 and h.read_bytes()==original)
        return r
    for case in cases:
        name,t,expected=case['name'],case['trace'],case['expected'];r=run(name,t);d=r['final']
        for axis in ['route','delivery','service','onChainTruth']:check(name+' literal '+axis,d[axis]['value']==expected[axis])
        for axis,value in expected['knowledge'].items():check(name+' knowledge '+axis,d[axis]['knowledge']==value)
        for axis,value in expected['refs'].items():check(name+' refs '+axis,d[axis]['evidenceRefs']==value)
        for axis,value in expected['gaps'].items():check(name+' gaps '+axis,d[axis]['gapRefs']==value)
        check(name+' independent receipt gap',d['onChainTruth']['gapRefs']==['gap-chain'])
        actual.append(dict(name=name,expected=expected,actual={k:d[k] for k in ['route','delivery','service','onChainTruth']}))
        if name=='exact-duplicate':check('duplicate no second evidence',len(r['evidence'])==3 and r['points'][-1]['duplicate'] and r['points'][-1]['eventRef']=='event-0')
        if name=='completed-missing-receipt-service-failed':
            check('service absent before its event',r['points'][0]['decisions']['service']['value']=='unknown')
            check('timeout no failed route inference',r['points'][-1]['decisions']['route']['value']=='completed')
        if name=='conflicting-terminal-reports':check('legacy last-report preserved explicitly',r['legacyResult']['route']=='failed' and d['route']['knowledge']=='conflicting')
    base=copy.deepcopy(cases[0]['trace'])
    hostile=copy.deepcopy(base);hostile['events'][0]['id']='<script>alert(1)</script>';hostile['events'][0]['native']['untrusted']='<img src=x onerror=alert(1)>'
    run('html-escaping',hostile)
    equal=copy.deepcopy(base);equal['events'][1]['observedAt']=equal['events'][0]['observedAt'];r=run('equal-observation-times',equal)
    check('equal times retain input order',[p['eventRef'] for p in r['points']]==['event-0','event-1','event-2'])
    maximum=copy.deepcopy(base);maximum['events']=[dict(id='bounded-'+str(i),kind='timeout',observedAt='2026-11-23T10:00:00Z',native={}) for i in range(256)]
    start=time.monotonic();r=run('maximum-events',maximum);elapsed=time.monotonic()-start
    check('256 events supported',len(r['points'])==256 and len(r['evidence'])==256)
    for name,mutate,code in [
      ('too-many-events',lambda t:t['events'].extend([dict(id='extra',kind='timeout',observedAt='2026-11-23T10:00:00Z',native={})]*257),'EVENT_LIMIT'),
      ('identity-conflict',lambda t:t['events'].append(dict(t['events'][0],native={})), 'DUPLICATE_CONFLICT'),
      ('bad-time-order',lambda t:t['events'][1].update(observedAt='2026-11-23T09:00:00Z'),'TIME_ORDER'),
      ('invalid-input-profile',lambda t:t.update(traceVersion='9.0'),'PROFILE_UNSUPPORTED')]:
        t=copy.deepcopy(base);mutate(t);f=OUT/(name+'.json');f.write_text(json.dumps(t));p=cli('timeline',f,'--html',OUT/(name+'.html'))
        check(name+' exact error',p.returncode==2 and json.loads(p.stderr)['error']=='TIMELINE_'+code)
        check(name+' no misleading HTML',not (OUT/(name+'.html')).exists())
    for name,raw,code in [('invalid-json',b'{','JSON_INVALID'),('input-limit',b' '*(1024*1024+1),'INPUT_LIMIT'),('duplicate-property',b'{"traceVersion":"1.0","traceVersion":"1.0"}','JSON_DUPLICATE_PROPERTY')]:
        f=OUT/(name+'.json');f.write_bytes(raw);p=cli('timeline',f);check(name+' rejected',p.returncode==2 and json.loads(p.stderr)['error']==code)
    f=OUT/'missing.json';check('missing input UNKNOWN',cli('timeline',f).returncode==5)
    f=OUT/'completed-missing-receipt-service-failed.json';h=OUT/'missing-authority.html'
    p=cli('--journal-cli',OUT/'missing.dll','timeline',f,'--html',h)
    check('missing authority UNKNOWN',p.returncode==5 and json.loads(p.stderr)['status']=='UNKNOWN')
    check('missing authority no HTML',not h.exists())
    # Accepted frozen handoffs and historical examples are not silently changed.
    for name,digest in [('contracts/cmp02-v1/manifest.json','a382f393055df82526cf8c24041eda90781e948b98f8f0bb83fe8eab209c738c'),('contracts/evidence-v2/manifest.json','fdeae275b2dbeecbad7f2215335ebadc06f2ff571a5d4c8c474a6be4e91c3f60')]:
        check('frozen '+name,hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==digest)
    report=dict(schema='g2-timeline-local-tests/1.0',checks=len(checks),failures=0,literalCases=len(cases),expectedActual=actual,maximumEventsSeconds=round(elapsed,3),checksPassed=checks)
    (OUT/'result.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8');print(json.dumps({k:report[k] for k in ['checks','failures','literalCases','maximumEventsSeconds']}))
if __name__=='__main__':main()
