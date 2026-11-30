# Local LAB adapter investigation — 2026-11-23

Result: the limited `lab-service-credit-journal-v1` adapter ran against unchanged public Ledger `v0.1.0-preview.3`. The LI.FI profile/fixtures and chain/service axes are unchanged. **Full G2 P3 and CMP-02 reservation/refund-eligibility gates remain open; G3/G6 compatibility is not verified.**

## Pinned artifact

Source commit `36cfa2f042a50b2bffa9680dca09dd1d311fa430`; Windows archive SHA256 `91e7bcf8f6b2e3c2480179123623b544837dc356f5719e67677870a2367b668a`. Exact checksum bytes passed SSH file-namespace signature verification against publisher fingerprint `SHA256:AgU5bZlJSjUu0KsWMmVEEr+BfXpcMVNroTA33bHcQdU` pinned from committed provenance. This is publisher-key integrity, not independently authenticated identity, OS signing, vendor OS support or runtime-safety certification. All225 ZIP members were checked;224 manifest files matched size/digest and source commit/tree. Original licenses/notices remain in the extracted dependency. No upstream source, SDK pin, helper, workflow or repository was changed; SDK11 was not installed/rebuilt.

The wrapper pins the build-manifest hash and rechecks all declared dependency files before invocation. No hostile-filesystem replacement-race guarantee is made.

## Actual execution and oracle

Local Windows11 build26100; G2 uses installed SDK10.0.303, the separate Ledger executable its released self-contained runtime11. An owned Windows Job held the worker suspended until assignment and checked membership before resume; limits were two logical CPUs by affinity,2GiB job commit memory,32 concurrent processes, kill-on-close and a180-second whole-worker deadline. Worker exit0 and kernel terminal active-process count0 were observed; peak job memory35,848,192 bytes. This is local execution, not hosted CI or a performance result. API layouts follow Microsoft's [extended job limits](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-jobobject_extended_limit_information), [CreateProcessW](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-createprocessw) and [job accounting](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-jobobject_basic_accounting_information).

54/54 checks passed: actual new book/writes; exact receipt replay after fresh wrapper processes; changed amount/operation conflicts; reverse declaration; refused unit/precision/bounds/unsupported fields; receipt/request hashes; lost-response recovery. Independent Python sqlite3 read-only inspection observed4 journal entries,8 splits, sequences1..4 and debit-minus-credit balances cash110/clearing-110. Native reconciliation passed without changing quiescent database bytes. Actual SQLite lock contention returned unknown; explicit same-ID replay after lock release worked. Unsupported storage remained unknown.

Response was deliberately discarded **after the native child committed and exited**. This is persisted-effect recovery across processes, not a pre-commit crash, power-loss, stale-worker or concurrent-reservation test. Refund is an unchecked reverse declaration; no reserve/consume/release, available balance, aggregate budget or refund eligibility invariant was added.

## One bounded fallback audit

Inspected existing Trading Execution Lab `ExecutionLab.Persistence.DurableGate` at commit `cae308b752bd1434849c07b64b7f28f747b2e646`, MIT. `Apply(string key, GateEvent input)` commits state/receipt/audit outbox in one immediate SQLite transaction and conflicts on changed event fingerprints. `OrderGate.ReservedExposure` is checked Position+Pending with Reserve/Fill/Cancel order events and signed-long quantities. These are order/exposure semantics, not LAB credit reservation or eligible refunds. Rejected as a drop-in alternative on semantics before executing another product. No parallel ledger or open-ended adapter search started.

## Reproduce locally

Acquire the exact Windows ZIP, SHA256SUMS.txt, its signature and public key from the same [pinned release](https://github.com/pouriajamali/financial-reconciliation-ledger/releases/tag/v0.1.0-preview.3), preserving exact bytes. Save the ZIP as ledger-win-x64.zip in the downloads directory. Establish key trust for your context. Preparation downloads/installs nothing and refuses an existing destination; its output must remain within this project.

```sh
python tools/prepare_lab_dependency.py .local/dependencies/ledger-v0.1.0-preview.3 .local/dependencies/ledger-prepared
dotnet publish src/TraceCli -c Release --no-self-contained -p:UseAppHost=false -o artifacts/package
python tools/run_lab_checks_windows.py
```

Use a fresh investigation directory; prior proof/books are preserved. The launcher is G2-owned orchestration, not an edited baseline helper. It refuses non-Windows and never falls back to unbounded native execution. Optional CLI: `lab-init <prepared-root> <new-book>`; `lab-post <prepared-root> <book> <intent.json> <scratch-directory>`. Use permitted local project paths and read [the contract](lab-service-credit-v1.md).

## Publication policy

Direct owner instruction forbids all new CI, including indirect push/PR/merge/schedule/release triggers. Historical CI stays historical. Local active workflow was removed; exact former source remains in `.github/workflow-history/verify.yml.disabled`. No new CI or remote publication accompanies this investigation. Remote disable was not verifiable through the available connector/browser session, so this work stays local until preventing automatic triggers is assured.
