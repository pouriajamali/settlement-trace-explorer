# Settlement Trace Explorer

[Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)

**A completed route is only one part of the story.** Replay transfer observations,
reported asset delivery and request-bound service evidence as separate claims,
with the original payloads and evidence IDs still visible.

Author / Maintainer: **[Pouria Jamali](https://github.com/pouriajamali)**.

[**Quickstart**](docs/quickstart.md) · [**Clickable timeline demo**](demo/timeline/index.html) · [**v0.3.0-preview.1 source and SHA256**](https://github.com/pouriajamali/settlement-trace-explorer/releases/tag/v0.3.0-preview.1)

![A synthetic observation timeline: route completed at 10:00:00, service reportedFailed at 10:00:01, and a receipt timeout at 10:00:02. Asset receipt remains unknown and resend is notAuthorized. Each decision links to its evidence or an explicit gap.](docs/images/timeline.svg)

*Diagram of the [timeline result](demo/timeline/result.json), not a live transfer.
Original project illustration by Pouria Jamali, MIT.*

## Compare the claims on one timeline

Open [demo/timeline/index.html](demo/timeline/index.html) locally from the source
ZIP. Click a decision's `event-N` link to inspect the original event, observation
time and JSON pointer. A `gap-…` link explains evidence that was never established.
The [JSON result](demo/timeline/result.json) and [synthetic input](demo/timeline/trace.json)
contain the same timeline without requiring a browser.

| Observation time (UTC) | New observation | Separate conclusion |
|---|---|---|
| 10:00:00 | Provider says the route completed | `route=completed`; receiving report missing |
| 10:00:01 | Bound synthetic service declaration says failed | `service=reportedFailed`; route stays completed |
| 10:00:02 | Receipt observation times out | `delivery=unknown`; independent receipt `notVerified` |

Every decision links to its own evidence or an explicit missing-evidence/policy
entry. Conflicting reports remain visible with `knowledge=conflicting` and
`value=unknown`; later reports do not silently resolve them. Incomplete reports,
timeouts and failures always retain `resend=notAuthorized`, with zero financial
effects. See the [timeline contract and upgrade guide](docs/timeline.md).

## Why use it?

An integration can report success while asset receipt is unverified or the
service has failed. A single success flag hides that distinction. This project
makes each claim, its evidence and its trust boundary inspectable:

- **Diagnose ambiguity:** keep unknown, partial, refunded and timed-out observations visible.
- **Replay the evidence:** CLI and offline viewer expose the same result and native input.
- **Check boundaries:** compare RPC observations, inspect signed-output binding, or exercise the separate synthetic LAB recovery profile.

Start with the no-install example below; use the linked Quickstart when you want
to rebuild it. No wallet or live transfer is needed.

## Original comparison example — no installation

[**Open/download the HTML example**](demo/index.html) · [Readable result](demo/result.json) · [Original synthetic input](demo/trace.json)

Download the repository ZIP, extract it, and open `demo/index.html` in your browser.
On GitHub the HTML link shows source: use **Download raw file**, save as
`index.html`, then open it locally. The single file needs no server, SDK, Python,
Node, account or network connection. There are no payment controls.

| Field in this example | Expected value | What it establishes |
|---|---|---|
| Route (provider) | `completed` | Provider reports the route completed |
| Delivery (provider) | `reportedAtLeastMinimum` | Provider reports the matching asset/chain/amount; receipt is not independently confirmed |
| On-chain truth | `notVerified` | G2 has not verified asset receipt or chain finality |
| Service (declaration) | `reportedFailed` | Service failure is visible separately from the completed route |

Both route and delivery cite `provider-0`; neither is a chain receipt verifier.
`resend=notAuthorized` and `ledger=notIntegrated` in this observation example.
These labels describe this fixture, not the separate LAB or signed-receipt profiles.

[**Reproduce this output with the CLI, or try CMP06**](docs/quickstart.md)
explains the different prerequisites and expected outputs. The prebuilt HTML can
be read first without installing any of them.

[CMP06 signed-receipt consumer](docs/cmp06-consumer.md) adds an
explicit API2 envelope which actually invokes the pinned G6 Ed25519 verifier.
Signature/context/output binding remain separate from execution, quality,
spending authorization and settlement. Existing synthetic profiles are preserved.

Replay native observations with separately bound service evidence and synthetic
LAB accounting. Route success, asset receipt, attestation availability, service
outcome and a journal effect remain separate claims. No wallet or sender.

The source preview, version **0.3.0-preview.1**, adds Timeline1.0 while preserving the existing C#/.NET10 trace1.0 API and Python2.0
runner/CLI, a shared-result offline viewer and durable evidence recorder.
The signed release includes the current product source and SHA256 checksums;
it is a source preview, not a self-contained runtime download. Pinned optional dependencies and
their versions are documented in the Quickstart.

| Profile | Tested scope |
|---|---|
| LI.FI APIv1/status | Original synthetic route/delivery/refund/partial/timeout/unknown oracle; token/chain/uint256 retained |
| Ethereum mainnet JSONRPC2 | Native recorder/replay, observation expiry, block age, latest/safe/finalized tags, endpoint skew/height/conflict evidence |
| Circle Iris CCTP V2 | Independent synthetic API/native binary conformance for domain0->6; attestation report, execution/asset receipt unknown |
| LAB budget/recovery1.0 | Actual synthetic LAB/scale2 reserve/release/commit/eligible refund, races and two-store recovery over the pinned native journal |

These are bounded observation/synthetic profiles, not live transfer or deployed
protocol certification. A provider report is not independently verified chain
truth. Original journal-only LAB profile keeps its older, narrower semantics.

## Run locally

Windows x64 validation: exact .NET SDK10.0.303 and CPython3.13. No pip packages or
external NuGet feeds. Keep builds/temp/local data in the project on D. Start with
the network-free observation demo:

```sh
dotnet publish src/TraceCli -c Release --no-self-contained -p:UseAppHost=false -o artifacts/package
python tools/evidence_cli.py replay fixtures/evidence-v2/rpc-demo.json --html artifacts/rpc.html
python tools/evidence_cli.py replay fixtures/evidence-v2/cctp-demo.json
python tools/evidence_cli.py migrate-v1 demo/trace.json artifacts/wrapped.json
python tools/evidence_cli.py replay artifacts/wrapped.json
```

Open the new HTML file locally. Viewer JSON equals CLI JSON and retains original
evidence. It has no scripts, remote resources, payment or resend controls. Existing
output files are refused. The original [offline demo](demo/index.html) also remains.

Python API: `adapters.runner.replay(trace, cliPath)`; native replay is pure, while
legacy replay invokes the original C# authority. C# API remains
`SettlementTrace.Replay.Run(byte[])` and `Replay.ToJson(result)`.

[Contract and executable examples](contracts/evidence-v2/README.md) cover raw
bytes/time, native states, errors, schema, identity, recorder, migration and LAB
task flow. [Accepted CMP02 contract](contracts/cmp02-v1/README.md) remains a separate
frozen package. Its actual native dependency is optional for pure observation
replay; see [clean reproduction](docs/reproduce.md) for pinned acquisition/builds.

## Evidence and limits

Independent literal corpora cover43 new native cases and49 original LI.FI cases;
real SQLite/native tests cover bounded LAB effects and recovery. Owned process
interruption evidence includes the accepted14 LAB crash cases plus two recorder
commit cuts. The recorder is versioned, append-only and resource bounded. No
distributed transaction, power-loss guarantee or native internal precommit proof.

The fixed [local-model evaluation](docs/evaluation.md) found no advantage over the
deterministic template. Neither model output nor provider status can authorize
accounting validity, payment, credit or resend. [Primary specifications and reuse](docs/profile-sources.md)
identify native meanings and dependency/license pins.

Source/build/contract checks are local under an explicit ban on CI. Historical CI
records concern older source only. Active workflow source is absent. Public
publication is conditional on verified prevention of every CI trigger; no CI run
is required to use the offline package.

Consumer packages are prepared for G4, G3 and G6. Producer tests do not establish
their owner-side adoption or independent external usage. No customer demand,
commercial readiness, AI benefit or production security is inferred. P6 external
use/diagnosis-time and consumer acceptance remain explicit external gates.

## Feedback and contributions

Use [GitHub Issues](https://github.com/pouriajamali/settlement-trace-explorer/issues)
for non-sensitive questions and reproducible bugs. Include the profile/version,
command, expected versus actual result and a **minimal synthetic** input.
Small documentation fixes and scoped changes can be proposed through
[pull requests](https://github.com/pouriajamali/settlement-trace-explorer/pulls).
Explain the change, run the relevant checks locally, preserve attribution and
profile boundaries, and do not trigger GitHub Actions. No response-time or
maintenance-service commitment is advertised.

## Security and support boundary

This is an offline source preview, not a production settlement or accounting
service. The validated environment and dependency pins are in the
[Quickstart](docs/quickstart.md); broader platform/security support is not claimed.
Use the [private reporting instructions](SECURITY.md) for security issues.

MIT licensed. Original synthetic data; developed with AI assistance as independent
public portfolio work. Model/runtime/native binaries are separate pinned public
dependencies and are not included in the source package.
