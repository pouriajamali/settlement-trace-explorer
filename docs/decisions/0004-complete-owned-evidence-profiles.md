# Owned evidence profiles, 2026-11-30

Keep the accepted CMP02 profile and frozen consumer manifest unchanged. Complete
the controllable product with a Python standard-library API/CLI alongside the
existing C# v1 replay API. No new accounting engine or token/LAB conversion.

Selected CMP01: Ethereum mainnet JSON-RPC2 over HTTPS, stdlib transport version1,
chainId and getBlockByNumber(latest/safe/finalized). Observation expiry (policy
age) is distinct from block timestamp lag, commitment tags and chain finality.
Sequential endpoint comparison reports actual time skew and height difference.
Hash changes at equal height are provider reorg/conflict evidence, not consensus
verification. Raw response bytes, request and observation times survive replay.

CMP03: preserve LI.FI status-observation-v1 and add an independently specified
Circle Iris CCTP V2 message-observation profile. Decode big-endian message header
and burn body, preserve original API payload, and bind tx/domain/eventNonce.
An available attestation is neither signature verification nor destination mint.
No sending, signing, resending, receipt fabrication or provider polling loop.

Expected cases BEFORE implementation: RPC current/old observation/old block,
safe/finalized tags, null/HTTP429/RPCerror/truncated/mismatched ID, wrong chain,
future time, height/hash changes, compare skew and missing endpoint; CCTP complete
attestation/short payload/pending/unknown enum/wrong version/domain/tx/duplicate
nonce, uint256 maximum, threshold below requested, expiry reported without
destination height; LI.FI original49 cases unchanged. LAB reserve125, charge125,
overrefund126 denied, refund125 => used0 and two native journal effects.

Integration trace is a v2 wrapper with separate sections and full original/native
evidence. A LAB service binding names one canonical synthetic task and never
turns a token trace into accounting. Unified viewer contains exactly the same JSON
as runner output, escapes native text, and has no external resources or actions.

Persistence: append-only bounded SQLite evidence recorder with immutable identity
and duplicate/conflict detection. Commit/restart tests use owned subprocesses and
raw SQL oracle. Existing budget race/crash evidence is retained, not recounted as
new tests. Version migration is a read-only v1 wrapper; unknown versions rejected.

P4 fixed model experiment: existing SmolLM2-135M Q4_K_M, Apache2, official CPU
llama.cpp b12777 MIT; copy verified bytes into G2 before execution. Fixed held-out
facts and answers, one inference/case,2 threads/context1024/max12 tokens, temp0,
seed0. Compare incident label + evidence citation against deterministic template;
include latency/false alarms/misses/invalid outputs and scenario novelty. No model
gets a payment, reservation, validity or resend capability. Preserve negative result.

All execution in existing2CPU/2GiB/32process/180s Windows Job caps. No CI.
Independent external adoption and actual demand remain external evidence gates;
do not synthesize them to label P6 passed. Public source only after remote Actions
is verifiably disabled and own content reviewed, otherwise ready local artifact.
