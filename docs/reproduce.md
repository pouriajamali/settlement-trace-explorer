# Clean local reproduction and delivery

Supported validation host: Windows x64, exact .NET SDK10.0.303 (global.json),
CPython3.13/SQLite3.45.3. No external NuGet feeds/packages. No Linux/native runtime
claim for the LAB path. Pure replay source is portable but not certified on every OS.
All commands are local, with no CI. Native release is self-contained and requires
no SDK11 installation or upstream rebuild. Do not change frozen dependency guards.

Set DOTNET_CLI_HOME, NUGET_PACKAGES, TEMP and TMP to fresh project-owned directories
on your D drive. Source extraction, build output, books, logs and evidence must
remain there. Standard-library code needs no pip installation.

1. Extract the public source ZIP to a fresh directory, including hidden source
   files. Verify source-manifest.json hashes before running. Never extract over
   an existing worktree. No .git database or credentials are in the source package.
2. `dotnet publish src/TraceCli -c Release --no-self-contained -p:UseAppHost=false -o artifacts/package`.
3. Acquire the unchanged public
   [Ledger v0.1.0-preview.3 release](https://github.com/pouriajamali/financial-reconciliation-ledger/releases/tag/v0.1.0-preview.3),
   its signed SHA256SUMS and signing public key, then verify using
   tools/prepare_lab_dependency.py. The exact names, hashes and publisher fingerprint
   are in profiles/lab-dependency.lock.json. Dependency acquisition is separate from
   running a clean offline reproduction. Never substitute a token ledger or rescale.
4. Place the verified native extraction at .local/dependencies/ledger-prepared.
   `python -c "from tools.run_lab_checks_windows import main; main('check_evidence_profiles.py','evidence-fresh01')"`.
5. Original regression: `dotnet run --project tests/TraceChecks -c Release -- fixtures/cases.json artifacts`
   followed by `python tools/check_cli.py`. Current LAB54 and budget232 suites use
   the same bounded launcher with check_lab_adapter.py/check_budget_recovery.py and
   fresh output names. Old wire28/CSharp43 checks need the matching accepted store
   transcript; do not claim a newly initialized store matches an old random store ID.
6. Consumer examples: contracts/evidence-v2/README.md and the independent frozen
   contracts/cmp02-v1 package. Only exact profile versions are accepted. A second
   profile/domain/SDK is not automatically supported by successful JSON parsing.

`tools/clean_reproduction.py` packages the allowlisted tracked/source files,
verifies every extraction hash and runs a clean build, old regression and new
evidence suite in a fresh owned snapshot, using a byte-verified copy of the
already verified native dependency. This proves source/build/adapter behavior
from a fresh project directory, not clean OS installation or third-party usage.
Output suffixes must be fresh; preserve failed attempts and evidence.
Use a short suffix such as `r1` on Windows when the checkout itself has a long
path, so native dependency license filenames remain below the host path limit.
Version0.3.0-preview.1 runs build, timeline and related regression components in
seven sequential owned Jobs. Each retains the same two-CPU/2GiB/32-process/
180-second limits; the entire pipeline is not a single 180-second operation.

Optional model instructions and measured limits are in docs/evaluation.md.
Optional RPC capture uses eight free read calls; it is not required by offline
tests. Network/endpoint failure is recorded UNKNOWN. No live protocol send or
receive transaction is part of reproduction.

Public source ZIP excludes .local, artifacts, Git history, active workflow YAML,
model/native binaries, SQLite databases, captured live responses, coordination
records, private handoff packets and user/employer content. Native and model
dependencies remain separately pinned public distributions. Local evidence can
be reviewed separately without being pushed as repository content.
