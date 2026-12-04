# CMP06 consumer envelope1.0 (local G2 extension, 2026-12-04)

API2.0 `adapters.runner.replay` and the ordinary `tools/evidence_cli.py replay`
dispatch `kind=cmp06-service-trace`. This is a new, explicit envelope containing
`apiVersion=2.0`, `trace` (unchanged LI.FI trace1.0), and `serviceEvidence`:
profile `vc-jws-eddsa-receipt/0.1.0`, receiptSchema `service-receipt/0.1.0`, compact
JWS token, canonical outputBase64 and requested claim. Only `output-binding` is
supported. Other requested claims still receive separate signature/binding
results but are rejected by the G2 scope gate. No silent synthetic relabeling.

Supply trust separately through the operator-owned file `--cmp06-policy`. The
trace cannot provide keys, expected values, evaluation clock or signing mode.
Policy schema `g2-cmp06-operator-policy/1.0` has exactly traceIntentDigest, expected,
now and trustedKeys besides schema. expected is the full G6 nine-field context:
requestId, inputDigest, outputDigest, model(id/version), code(version/digest),
quote(id/asset/unit/amount), charge(asset/unit/amount), domain and nonce. The caller
must pin these values and trusted public issuer/Ed25519 JWKs independently of the
untrusted receipt. `now` is an operator-supplied evaluation clock, not token time.
This authenticates no operator policy issuer; protected policy ownership belongs
to the embedding application. No network key resolution is performed.

The unchanged reference `tools/receipt-bridge.mjs -> verifyPublicProof ->
verifyReceipt -> jose compactVerify` actually runs in Node22.14+. G2 constructs
only verification input; fixture/batch modes cannot be selected by evidence.
Each invocation checks all120 pinned runtime files, including the full G6
contract and jose6.2.18. It removes NODE_OPTIONS/NODE_PATH preload overrides and
has a10-second subprocess deadline. Missing/mutated dependencies, incomplete
responses or timeout produce UNKNOWN; malformed verifier input is rejected.
No npm scripts, downloads, wallet, sender or key retrieval run behind replay.

G2 also binds the policy's canonical traceIntentDigest to the actual C# result,
thereby including task/source/destination chain and all original intent fields.
It matches requestId, sha256-prefixed input/output digests, model.id and exact
charge asset/amount directly. Unit must equal
`atomic:chain:<destinationChain>:decimals:<decimals>`. This is an explicit token
observation unit, not LAB/scale2; no conversion/rescale occurs. Model version,
code, quote, domain and nonce have no legacy fields and are supplied/pinned by
the independent full policy context, then checked by G6. No field is invented
from a successful provider status. Actual output bytes must hash to outputDigest.

Results retain original trace/native provider evidence and original synthetic
service result unchanged. `signedService` separately contains signature,
credential/binding/reference result, traceBinding, scope and accepted status.
`boundSignedOutput` means only a locally trusted signature with matched public
context and supplied output bytes. It does not prove execution, inference,
quality, spending permission or settlement. spendingAuthorization=notGranted,
financialEffects=0 and resend=notAuthorized for every result, including valid.
The adapter has no budget/journal dispatch capability. Tests preserve actual
native/policy DB bytes and independently count zero request/effect rows.
G6's standalone verifier has no persistent nonce/replay store in this path;
repeat verification grants nothing and is not durable service replay protection.

## Offline setup and runnable synthetic example

From the G2 root on D, run `python tools/prepare_cmp06.py <public-contract.zip>
<verified-jose-directory> <G6-jose-lock.json>`. Source references are read-only;
all extracted/copied output stays in `.local/dependencies/cmp06` under G2.
Setup verifies every source member against DELIVERY-MANIFEST and every jose file
against its accepted runtime lock. It records profiles/cmp06-dependency.lock.json.
Fresh output required; no overwrite of a prepared installation. Both dependencies
are MIT; original LICENSE/NOTICE retained in the extracted package.

Obtain the matching [G6 runtime overlay](https://github.com/pouriajamali/proof-scope-gallery/blob/940b8cd636def3bf93aa12375dfdacf469ef76df/releases/1.0.0/proof-scope-gallery-1.0.0-windows-x64-runtime.zip) and [G6 jose lock](https://github.com/pouriajamali/proof-scope-gallery/blob/940b8cd636def3bf93aa12375dfdacf469ef76df/vendor/jose-lock.json) from the same public commit. The overlay contains the pinned `node_modules/jose` directory. Its SHA-256 is `73522989d043378118062390e2d64d27a42178191ed554832a228f531de81983`.

Public G6 package:
https://raw.githubusercontent.com/pouriajamali/proof-scope-gallery/940b8cd636def3bf93aa12375dfdacf469ef76df/releases/1.0.0/proof-scope-gallery-cmp06-0.1.0.zip

ZIP SHA256 `8f438d87f973211fbed93bff86773e8dedbd8e1007baab8707bad56f299f655d`.
Reference verifier commit `36f2cb3cb08e5a594cc0b34e7568f60d5cebdaa8`;
profile.mjs SHA256 `7bebe2c8c59edae4dec47c4d83010830b95c639abbd9370aaed3ef1182b62a63`;
receipt schema SHA256 `310d444404ca41d5b38d5e11f21bba130fd6142f05960268f113cdaf24a5c08d`.
jose version6.2.18, exact bytes pinned in the G2 lock. No model/key/private data
from another project is copied. Synthetic signing keys are ephemeral in memory.

```sh
node tools/make_cmp06_fixture.mjs artifacts/synthetic-proof.json
python -c "import json; from pathlib import Path; d=json.loads(Path('artifacts/synthetic-proof.json').read_bytes()); Path('artifacts/trace.json').write_text(json.dumps(d['envelope'])); Path('artifacts/operator.json').write_text(json.dumps(d['policy']))"
python tools/evidence_cli.py --cmp06-policy artifacts/operator.json replay artifacts/trace.json --html artifacts/signed.html
python -c "from tools.run_lab_checks_windows import main; main('check_cmp06.py','cmp06-fresh01')"
```

The fixture evaluates at2026-12-04T12:00:00.000Z inside its declared validity;
it is not a live issuer or current-time proof. Invalid signature/key, revoked key,
expired credential, wrong request/domain/output, different G2 task, unsupported
quality/payment claims and missing policy/dependency are checked through the real
CLI. Existing trace428, CLI10 and native/LAB312 regressions retain prior behavior.

Prior CMP02 and evidence-v2 contract manifests remain frozen. Their producer-source
hashes describe the earlier published release, not this additive envelope. Neither
legacy parser nor existing synthetic-declaration semantics is widened. This task
is local only: no CI, push, publication, G6/G3 code or shared registry modifications.
