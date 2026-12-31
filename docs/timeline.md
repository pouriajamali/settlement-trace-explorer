# Timeline1.0 — source preview 0.3.0-preview.1

Author / Maintainer: [Pouria Jamali](https://github.com/pouriajamali). MIT.

## Run the offline example

Use the exact .NET SDK10.0.303 and CPython3.13 from the
[Quickstart](quickstart.md), with build/temp/cache paths inside the project.
No pip or external NuGet packages, wallet, verifier dependency or network is
required for the timeline. Build first, then from the repository root:

```powershell
dotnet publish src/TraceCli -c Release --no-self-contained -p:UseAppHost=false -o artifacts/package
python tools/evidence_cli.py timeline demo/timeline/trace.json --html artifacts/timeline.html > artifacts/timeline.json
```

Open the HTML locally. GitHub displays HTML source rather than executing it.
Expected final values: route `completed`, delivery `unknown`, service
`reportedFailed`, onChainTruth `notVerified`, resend `notAuthorized`,
financialEffects `0`. Delivery cites event-0 and gap-delivery; service cites
event-1. The timeout at event-2 does not prove failure or non-receipt.

C# API: `Timeline.Run(byte[])`. JSON-only native CLI:
`dotnet artifacts/package/TraceCli.dll timeline demo/timeline/trace.json`.
Python API: `adapters.runner.timeline(trace, cliPath)`; render that same result
with `adapters.evidence_profiles.to_html(result)`. The Python CLI prints JSON
and writes a new HTML file only when requested. It refuses existing HTML paths.
Exit0 reports valid input, including failed or unknown outcomes; exit2 rejects
input and exit5 conservatively reports execution/I/O uncertainty. Native CLI
uses its existing file-I/O exit3. No result authorizes any financial action.

## Machine contract and evidence links

Input remains strict trace1.0, profile `lifi-status-observation-v1`, validated
by the existing C# authority before projection. The
[output schema](../contracts/timeline-v1/schema.json) describes Timeline1.0.
Original native payloads, unknown enums, identities, atomic amount strings,
asset/chain/decimals and observation times are retained in `originalTrace`.
`legacyResult` is exactly the existing replay result, including its last-report
semantics. `intentDigest` uses its existing canonical identity; `traceDigest`
uses the same canonical SHA256 function over the whole original trace.

`points` records every input occurrence in observation order. Each point and
`final` have six separate decisions: route, delivery, service, freshness,
onChainTruth and resend. A decision has `value`, `knowledge`, `evidenceRefs`,
`gapRefs` and a reason. Every decision has at least one evidence or gap/policy
reference. `event-N` is the first input index of that event ID; it resolves to
`evidence[].sourcePointer` (a JSON pointer such as `/events/0`) in `originalTrace`.
The HTML links scroll directly to the original event and highlight it. Gaps and
the no-resend policy have their own anchors. The embedded `runner-result` is
the exact CLI JSON data, without a script or external resource.

Observation time is not mining, chain inclusion, execution or financial
finality time. Equal times retain input order; backward unique timestamps
reject the trace. Exact duplicates retain each occurrence and point to the
first event; differing payloads under one event ID reject the entire trace.

## Missing and conflicting evidence

Missing receiving fields produce delivery `unknown` and gap-delivery. Even a
matching provider receiving report remains a report, not independent receipt.
The profile never verifies a chain receipt: onChainTruth stays `notVerified`
and links gap-chain. A freshness declaration can suppress a reported delivery;
that decision cites both the provider and freshness events. Unsupported or
unbound service claims remain visible through the existing v1 states and gaps.

For different event IDs, disagreement between terminal route values
(`completed`, `failed`, `refunded`), delivery bands/identity outcomes
(`reportedAtLeastMinimum`, `reportedBelowMinimum`, `reportedAssetMismatch`), or
bound service outcomes (`reportedSucceeded`, `reportedFailed`) is retained as
`value=unknown`, `knowledge=conflicting`, citing all those reports. This is a
conservative discrepancy rule, not proof a provider lied. Partial/pending to
completed is normal route progress. Delivery bands or service outcomes can
also change legitimately; the timeline deliberately requires review rather
than inventing correction/finality semantics. Conflicts persist through later
reports; there is no conflict-resolution authority in this version.

## Upgrade and compatibility

Upgrade the source/build to 0.3.0-preview.1. Timeline1.0 is additive: `replay`,
trace1.0, Python API2, frozen CMP02/evidence-v2 contracts and CMP06 operator trust
are unchanged. Original demos remain at `demo/index.html` and `demo/result.json`.
No DB migration is needed; the timeline neither creates nor opens a ledger.
It does not run CMP06 verification, convert a provider report to a signed
receipt, or turn a signed output into service execution or asset delivery.
The separate [CMP06 guide](cmp06-consumer.md) remains the verification path.

Limits: 1MiB input, depth16 and 256 event occurrences from trace1.0. Projection
replays each prefix in memory; work is quadratic in event count within that cap.
The Python bridge has a 30-second timeout and 16MiB result limit. Existing
Windows Job limits bound local verification to two logical CPUs, 2GiB, 32
concurrent processes and 180 seconds. No broader throughput claim is made.

## Reproduce local checks

After building, run the timeline suite using a fresh output suffix:

```powershell
python -c "from tools.run_lab_checks_windows import main; main('check_timeline.py','timeline-fresh01')"
dotnet run --project tests/TraceChecks -c Release -- fixtures/cases.json artifacts
python tools/check_cli.py
```

The [literal oracle](../fixtures/timeline/cases.json) defines twelve independent
expected scenarios. Checks cover actual entry points, every evidence link,
missing/conflicting outcomes, timeouts, duplicates, invalid input, equal times,
HTML escaping, restart determinism, overwrite refusal and the 256-event bound.
Optional native LAB/CMP06 regressions need their pinned dependencies from the
Quickstart. `tools/clean_reproduction.py` includes the timeline suite in its
fresh-source build; see [reproduction](reproduce.md). No CI is required or run.
