// Copyright (c) 2026 Pouria Jamali. SPDX-License-Identifier: MIT
// Original synthetic G2 fixture. Ephemeral private key stays in this process.
import { readFileSync, writeFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { resolve } from 'node:path';
import { createHash } from 'node:crypto';
const root=resolve('.local/dependencies/cmp06');
const {fixtureSigner,credentialFixture}=await import(pathToFileURL(resolve(root,'src/fixtures.mjs')));
const {exportJWK}=await import(pathToFileURL(resolve(root,'node_modules/jose/dist/webapi/index.js')));
const trace=JSON.parse(readFileSync('demo/trace.json'));
const hash=x=>createHash('sha256').update(x).digest('hex');
trace.intent.inputDigest=hash('hello');trace.intent.expectedOutputDigest=hash('HELLO');
const i=trace.intent,c=credentialFixture(),receipt=c.credentialSubject.serviceReceipt;
c.credentialSubject.id=receipt.requestId=i.requestId;
receipt.inputDigest='sha256:'+i.inputDigest;receipt.outputDigest='sha256:'+i.expectedOutputDigest;
receipt.model={id:i.model,version:'1.0.0'};
receipt.charge={asset:i.assetId,unit:`atomic:chain:${i.destinationChain}:decimals:${i.decimals}`,amount:i.chargeAtomic};
receipt.quote={id:'G2-synthetic-quote',...receipt.charge};
receipt.domain='urn:g2:synthetic-service';receipt.nonce='G2-synthetic-nonce';
receipt.observedAt='2026-12-04T12:00:00.000Z';c.validFrom='2026-12-04T00:00:00.000Z';c.validUntil='2026-12-05T00:00:00.000Z';
const signer=await fixtureSigner(),token=await signer.sign(c);
const expected=Object.fromEntries(['requestId','inputDigest','outputDigest','model','code','quote','charge','domain','nonce'].map(k=>[k,receipt[k]]));
const canonical=x=>Array.isArray(x)?'['+x.map(canonical).join(',')+']':x&&typeof x==='object'?'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canonical(x[k])).join(',')+'}':JSON.stringify(x);
const policy={schema:'g2-cmp06-operator-policy/1.0',traceIntentDigest:hash(canonical(i)),expected,now:receipt.observedAt,trustedKeys:[{kid:signer.trustedKeys[0].kid,issuer:signer.trustedKeys[0].issuer,publicKey:await exportJWK(signer.publicKey)}]};
const envelope={apiVersion:'2.0',kind:'cmp06-service-trace',trace,serviceEvidence:{profile:'vc-jws-eddsa-receipt/0.1.0',receiptSchema:'service-receipt/0.1.0',token,claim:'output-binding',outputBase64:Buffer.from('HELLO').toString('base64')}};
writeFileSync(process.argv[2],JSON.stringify({envelope,policy},null,2)+'\n',{flag:'wx'});
