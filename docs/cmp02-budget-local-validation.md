# CMP-02 bounded reservation/refund/recovery delivery

Date2026-11-30. `lab-budget-recovery-v1` contract1.0 is locally implemented in G2. This is a policy/adapter over real SQLite and the unchanged pinned native LAB journal; it does not replace `lab-service-credit-journal-v1`, introduce a general ledger, or alter LI.FI/chain/token/u256 meanings. See [decision0003](decisions/0003-durable-lab-budget.md) and [consumer contract](../contracts/cmp02-v1/README.md).

## Local evidence

233 protocol/storage assertions passed under the existing owned Windows Job limit:2 logical CPUs,2GiB job memory,32 simultaneous processes,180-second whole-worker deadline. Worker exited0 and kernel active-process count returned0; observed peak job memory161,001,472 bytes. Tests used CPython3.13/SQLite3.45.3 and existing .NET10 SDK10.0.303; the native journal remains the existing self-contained11.0.0 release, source commit36cfa2f042a50b2bffa9680dca09dd1d311fa430. No baseline source/SDK pin/guard/helper changed.

| Check | Predeclared expectation | Actual |
|---|---|---|
|8 processes reserve600 under cap1000|1 admitted,7 durable denials|Matched; raw control DB used600 before subsequent400/release/commit cases |
|4 duplicate commit workers|one native effect; completed receipts identical|Matched; other in-progress responses remained UNKNOWN |
|release versus commit race|one state transition wins|Matched; no release of commit-pending funds |
|4 refunds250 against charge400|one allocation; pending counts against remaining eligibility|Matched; refund151 after finalized250 denied; total finalized refunds400 |
|timeout/missing/wrong-binding response after real native effect|UNKNOWN; hold capacity until same-ID recovery|Matched; no second native effect |
|shape/hash-consistent receipt without native row|UNKNOWN; no accounting credit|Matched; actual row observation required |
|uncertain refund|pending refund holds eligibility and does not free cap|Matched; recovery credited once |
|stale fence and delayed old native dispatch|old finalize refused; native duplicate resolves one identity|Matched; one native effect |
|14 owned process kills|reserve/commit/refund before/after control commit and across native/finalize boundaries recover to exact effects|Matched; handshake bound phase/PID/nonce, held process handle killed, reopen/replay verified |
|real SQLite write contention|UNKNOWN; retry same request after release|Matched |
|unplanned native effect|HOLD; no new allocation|Matched |

Native journal rows/splits and control state were inspected through an independent raw sqlite3 oracle. Full scenario details, actual totals and child PIDs are in the dated local budget-result.json; no mock storage stands in for admission/effects. Fault response wrappers deliberately drop/alter the response **after** the real native effect for those specific tests. Lease-expiry tests explicitly inject logical time and persist real fencing generations. Native internal pre-commit crash hooks were not modified/exposed; actual kills cover coordinator transaction/protocol boundaries, not a newly certified native power-loss model.

Regression: original49-case trace corpus and428 .NET checks,10 published-CLI checks, and54 native journal-wrapper checks passed again. The original corpus SHA256 remains15e882e3aae498a45c8c9f0db3e0d60971d75bd17df8457e9de6b4d90c404a02. New consumer checks:28 Python wire/CLI checks with15 fixed negative vectors, plus43 C# checks of canonical request, exact receipt and native receipt digests/units/scope. These total796 final local assertions across the named suites; exploratory earlier runs are not added to that total.

## Reproduction (local only)

Use the already verified `.local/dependencies/ledger-prepared` artifact and the pinned SDK. Direct all configurable CLI home/NuGet/TEMP/TMP outputs to the local D project as in previous local validation. No SDK/dependency acquisition or new hosted job is needed.

```powershell
dotnet publish src/TraceCli -c Release --no-self-contained -p:UseAppHost=false -o artifacts/package
python tools/run_budget_checks_windows.py budget-20261130-final
Copy-Item artifacts/budget-20261130-final/consumer/positive-negative-transcript.json contracts/cmp02-v1/examples/positive-negative-transcript.json
python tools/check_budget_contract.py budget-20261130-final
dotnet run --project tests/BudgetConsumerChecks -c Release -- contracts/cmp02-v1/examples/positive-negative-transcript.json
dotnet run --project tests/TraceChecks -c Release -- fixtures/cases.json artifacts
python tools/check_cli.py
python -c "from tools.run_lab_checks_windows import main; main('check_lab_adapter.py','lab-regression-20261130')"
python tools/package_budget_contract.py
```

Choose a fresh dated run suffix for reruns and use it consistently; previous books/proofs are preserved. Reinitializing a test store changes random store/book identities, so regenerated consumer example hashes need a new manifest. Frozen committed example hashes refer to the actual recorded run, not every future initialization. `package_budget_contract.py` creates a local text/source manifest, not a release or an upload.

## Practical limits and remaining gates

Control SQLite and native journal are separate files. The protocol conservatively holds uncertain capacity and reconciles deterministic native IDs; it does **not** provide cross-file atomicity, distributed leases, host/power-loss, hostile-file tamper proof, backup/restore or production security certification. Missing/foreign/conflicting native evidence fails closed with UNKNOWN/HOLD. Policy-DB loss is not fixed by creating a fresh budget over an old journal. The fixed capacities/native archive version and SQLite/filesystem assumptions are part of this profile.

This delivers local CMP-02 contract and behavior for synthetic LAB/scale2 only. G2-local Python/C# consumption is checked; G3/G6 adoption is not verified and their code/fixtures are untouched. CMP-01/03, AI, provider networks, live funds, chain finality and unrelated second profiles are not advanced by this delivery. All work stays local, active workflow source remains archived, and no CI/push/PR/merge/release is performed.
