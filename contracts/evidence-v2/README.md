# G2 evidence API2.0 / CMP01 and CMP03 contract1.0

This package adds explicit native observation profiles. It does not change C#
trace1.0 or the separately frozen CMP02 LAB1.0 manifest. All amounts remain in
their own native units. Consumers: CMP01 G4 (G1 optional, not reopened); CMP02
G3/G6; CMP03 G4/G6. Local producer checks do not establish adoption in those repos.

## API and CLI

Python3.13 standard library, SQLite>=3.37. `adapters.runner.replay(trace, cliPath)`
accepts RPC/CCTP envelopes or a legacy wrapper. It delegates legacy parsing to the
original .NET10 C# API, `SettlementTrace.Replay.Run(byte[])`, through bounded stdin.
`adapters.lab_flow.run(spec, Budget(...))` executes explicit synthetic LAB intents
and returns their actual stored receipts and raw native journal rows. This is a
sequence of idempotent intents, not a transaction over the whole action list.
All action syntax is checked before dispatch; semantic errors can follow earlier
completed intents. Reuse the same action identities to resolve that uncertainty.
An UNKNOWN result stops dependent actions; processedActions/remainingActions make
partial progress explicit. Restart with the same specification after lease expiry
resolves the original native identity before proceeding to refunds.

```sh
python tools/evidence_cli.py replay fixtures/evidence-v2/rpc-demo.json --html artifacts/rpc.html
python tools/evidence_cli.py replay fixtures/evidence-v2/cctp-demo.json
python tools/evidence_cli.py record artifacts/observations.sqlite sample fixtures/evidence-v2/rpc-demo.json --create
python tools/evidence_cli.py read artifacts/observations.sqlite sample
python tools/evidence_cli.py migrate-v1 demo/trace.json artifacts/wrapped.json
python tools/evidence_cli.py replay artifacts/wrapped.json
```

Existing HTML/output paths are refused. JSON CLI and HTML contain identical runner
results; raw content is escaped, with no scripts/external resources. Exit0 means
the observation was interpreted, including unknown/failure states. Exit2 means
invalid/unsupported input or a budget conflict/HOLD (structured status retained);
exit5 is storage/file/process I/O UNKNOWN. No exit code authorizes payment/resend.

## Native observation envelope

Each observation has `id`, `endpoint` label, `startedAt`, `observedAt` in UTC Z,
the exact JSON request, `httpStatus` (or null), `transport` and `rawBody`. rawBody
is base64 of exact response bytes, including truncated/non-JSON responses. The
envelope does not authenticate the endpoint. Unknown native fields survive;
unexpected envelope fields, duplicate JSON keys and unknown contract versions
are rejected. IDs conflict when any canonical content differs; exact duplicates
are counted once. Time order is per endpoint, not simultaneous across endpoints.
The canonical digest is SHA256 of ASCII-escaped, key-sorted compact JSON with
array order preserved. It is content identity, not signature verification.

Limits:1MiB input,64 observations,20 JSON nesting levels,196608 response bytes,
128 recorder identities/16MiB payload. Recorder version1 uses SQLite DELETE/FULL,
BEGIN IMMEDIATE, immutable rows and app/user-version guards. Same identity replay
returns the same digest; different payload conflicts; locking is UNKNOWN. Readers
verify stored digest. Recorder replay uses the frozen evaluationAt; it does not
claim a previously current observation is current now. Unknown DB versions are
refused without migration writes. No distributed or power-loss guarantee.

## CMP01: Ethereum mainnet JSON-RPC

Profile `ethereum-mainnet-jsonrpc-observation-v1` version1.0: network
`ethereum-mainnet/1`, sdk `python-stdlib-jsonrpc/1`. No third-party SDK is implied.
Allowed methods are eth_chainId and eth_getBlockByNumber(latest/safe/finalized,
false). Matching JSONRPC2 id is required. A matching, preceding chainId1 response
within policy age must bind each block observation. Quantities are canonical hex,
hashes bytes32. The exact request tag becomes `providerReported:latest/safe/finalized`;
this is a provider assertion, not consensus verification.

`policy` bounds observation age, block timestamp age, comparison time skew and
height lag. Evaluation clock must not precede observations; future block times
are unknown. `expiry=expiredObservation` is a local observation policy, not an
Ethereum transaction expiry. Ethereum transactions have no invented TTL here.
Stale block and expired observation remain separate results. Null, missing,
malformed,429,JSONRPCerror,timeout and disconnected are explicit unknown causes;
none means balance0 or a never-mined transaction.

Endpoint comparison includes signed left-minus-right height and absolute
observation-time skew plus evidence IDs. Equal-height hash conflict, height lag
and time skew are distinct. Sequential captures are never called simultaneous.
Per-endpoint hash changes at equal height, regressions and parent mismatch expose
reorg/conflict evidence; they do not prove a canonical fork or finality violation.

Optional capture uses exactly4 reads per named endpoint, at most2 endpoints,
5s/request, no retry: publicnode and cloudflare HTTPS gateways. No key, transaction,
wallet or account. Run the bounded `capture_public_rpc.py` worker for the8-read
experiment. Capture is optional; offline conformance never depends on availability.

## CMP03: independent CCTP V2 observation profile

Profile `circle-iris-cctp-v2-observation-v1` version1.0. This offline adapter binds
Iris GET `/v2/messages/0`, source tx bytes32, selected eventNonce, CCTP API version2,
source domain0/destination domain6, and explicit requiredFinality. Domain IDs are
CCTP identifiers, not interchangeable EVM chain IDs. Other domain pairs rejected;
no multi-network deploy/SDK/contract-address compatibility claim is implied.

Trust authority is exactly `circle-iris-report`. Native status pending/complete
is interpreted; future enums remain unknown. Source tx match and exactly one
matching eventNonce are required. On complete, nonempty hex attestation and message
are required. Decode the documented big-endian148-byte header and228-byte burn
body, both wire version1, matching domains and consistent min/executed thresholds.
Output burns/fee in source burn-token atomic integer strings (full uint256), raw
token/recipient bytes32, message SHA and expirationBlock. No LAB conversion.

`send=providerMessageObserved` names only the API report. Attestation availability
does not perform signature verification. `verify=notPerformed`, `execute=unknown`
and `receive=unknown` remain even if forwarding fields say success. Threshold is
reported, not independently verified. Destination height is absent, so expiry
remains `destinationHeightNotObserved`; expirationBlock is retained, not guessed.
No automatic attestation refresh/receiveMessage/resend is implemented.

The separate first conformance profile is original LI.FI APIv1/status, synthetic
observation contract1.0. The wrapper keeps all native payloads and existing49-case
oracle. It separates source tx report, route, delivery, execution unknown and
service declaration. LI.FI route success does not prove a destination action or
service success; timeout is only an observation deadline.

## CMP02 integration and compatibility

`fixtures/evidence-v2/lab-session.json` is an explicit synthetic task, separate
from token traces. Its canonical task digest binds every accepted LAB intent and
service declaration. Failed service can coexist with COMMITTED charge; an eligible
refund is an explicit intent. The example reserve125/commit125/reject126/refund125
ends with net0 and exactly2 native effects. `lab` command takes an already created
book from tools/lab_budget_cli.py (cap1000); it never silently initializes one.
Original receipts/quotaAtDecision remain immutable and can differ from current
quota. Service is a synthetic declaration; outputDigest binding proves no quality.

Legacy trace1.0 -> API2.0 migration wraps the original without changing its bytes
as JSON content. Existing budget DB schema/user_version1 and LAB1.0 contract remain
unchanged; new runner uses them directly. Unknown versions fail closed. No silent
rescale, identity reset, native journal rebuild or backfill is performed.

See `fixtures/evidence-v2/cases.json` for43 independently specified positive and
negative native expected cases; original LI.FI49 cases and accepted LAB wire vectors
are separate. Schemas describe envelopes; the runtime additionally enforces
canonical numeric encoding, timestamp/order, native binary/domain and conflict rules.

## State boundaries

```mermaid
flowchart LR
  N[Native bytes + observation time] --> R[Read-only replay]
  R --> T[Transfer / receipt / service axes]
  S[Synthetic LAB task] --> B[Accepted budget1.0]
  B --> P[Durable pending plan]
  P --> J[Native journal effect]
  J --> C[Confirmed policy receipt]
  P --> U[UNKNOWN: preserve capacity]
  U --> J
  T --> V[Viewer with evidence]
  C --> V
```

No global transaction over the two LAB SQLite stores is claimed. Native internal
precommit, distributed/power loss, actual signature verification and consumer
adoption remain outside demonstrated scope. Scenario tests are offline synthetic,
not live protocol conformance certification.
