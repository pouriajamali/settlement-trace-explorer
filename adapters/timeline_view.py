# Copyright (c) 2026 Pouria Jamali. SPDX-License-Identifier: MIT
"""Script-free timeline view of the exact shared result, with local evidence links."""
import html
import json

def to_html(result):
    def esc(v):return html.escape(str(v),quote=True)
    def links(d):
        return ' '.join('<a href="#'+esc(r)+'">'+esc(r)+'</a>' for r in d['evidenceRefs']+d['gapRefs'])
    def decisions(rows):
        return '<table><thead><tr><th>Claim</th><th>Value / knowledge</th><th>Decision → evidence or gap</th></tr></thead><tbody>'+''.join(
            '<tr><th>'+esc(k)+'</th><td><strong>'+esc(d['value'])+'</strong><br>'+esc(d['knowledge'])+'</td><td>'+links(d)+'<p>'+esc(d['reason'])+'</p></td></tr>' for k,d in rows.items())+'</tbody></table>'
    body='<h1>One timeline. Separate claims.</h1><p>Offline synthetic evidence • Timeline1.0 • Pouria Jamali</p>'
    body+='<p>Route completion, a receiving report and service failure are separate. No independent asset receipt or finality verification. No resend or financial authority.</p>'
    body+='<nav><a href="#final">Final decisions</a> · <a href="#timeline">Observation timeline</a> · <a href="#evidence">Native evidence</a> · <a href="#gaps">Missing evidence / policy</a></nav>'
    body+='<h2 id="final">Final decisions</h2>'+decisions(result['final'])
    body+='<h2 id="timeline">Observation timeline</h2><p>Recorded observation order, including duplicates. Observation time is not chain inclusion or execution time. Timeout is an observation deadline, not proof of failure.</p>'
    if not result['points']:body+='<p>No observations. All unknown decisions link to the explicit evidence gaps below.</p>'
    for p in result['points']:
        body+='<section id="point-'+str(p['index'])+'"><h3>'+esc(p['observedAt'])+' · <a href="#'+esc(p['eventRef'])+'">'+esc(p['eventRef'])+'</a>'+(' · exact duplicate' if p['duplicate'] else '')+'</h3>'+decisions(p['decisions'])+'</section>'
    body+='<h2 id="evidence">Native evidence</h2>'
    for e in result['evidence']:
        event=result['originalTrace']['events'][e['occurrences'][0]]
        body+='<section id="'+esc(e['ref'])+'"><h3>'+esc(e['eventId'])+' · '+esc(e['kind'])+'</h3><p>'+esc(e['observedAt'])+' · JSON pointer <code>'+esc(e['sourcePointer'])+'</code> · occurrences '+esc(e['occurrences'])+'</p><pre>'+esc(json.dumps(event,indent=2,ensure_ascii=True))+'</pre><a href="#final">Back to final decisions</a></section>'
    body+='<h2 id="gaps">Missing evidence / policy</h2>'+''.join('<p id="'+esc(g['ref'])+'"><strong>'+esc(g['ref'])+'</strong>: '+esc(g['explanation'])+'</p>' for g in result['gaps'])
    body+='<details><summary>Exact runner result and original trace</summary><pre id="runner-result">'+esc(json.dumps(result,indent=2,ensure_ascii=True))+'</pre></details>'
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
      '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">'
      '<title>Settlement evidence timeline</title><style>body{font:16px system-ui;background:#101923;color:#e7eef5;margin:auto;padding:24px;max-width:1100px}h1{font-size:clamp(28px,5vw,44px)}p{line-height:1.6}a{color:#8ad6bd}table{border-collapse:collapse;width:100%;margin:20px 0}th,td{text-align:left;vertical-align:top;padding:12px;border-bottom:1px solid #334452;overflow-wrap:anywhere}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#172635;padding:16px;font-size:13px}section{border-left:3px solid #334452;padding-left:16px;margin:24px 0}:target{outline:2px solid #8ad6bd;scroll-margin:12px}nav{line-height:2}summary{cursor:pointer}</style>'+body+'</html>')
