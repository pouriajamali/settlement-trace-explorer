# Read the example, then reproduce it

Author / Maintainer: **[Pouria Jamali](https://github.com/pouriajamali)**. MIT;
existing copyright, notices and profile contracts apply unchanged.

## Read without installing anything

For the clickable comparison, open [demo/timeline/index.html](../demo/timeline/index.html)
locally. Route completion at 10:00:00, service failure at 10:00:01 and a receipt
timeout at 10:00:02 are separate observations. The final delivery is `unknown`,
independent chain receipt is `notVerified`, and resend is `notAuthorized`.
Each decision links to its original event or an explicit evidence gap. The
[JSON result](../demo/timeline/result.json) and [contract/upgrade guide](timeline.md)
are available offline too. No installation or server is needed for the HTML.

Open [demo/index.html](../demo/index.html) from an extracted repository ZIP in a
browser. If viewing GitHub, **Download raw file** first and save the `.html`
extension; the GitHub source view does not execute HTML. This self-contained
synthetic file works offline, without a server or any SDK. Or read the
[result JSON](../demo/result.json) beside its [input](../demo/trace.json).

Expected: `route=completed`, `delivery=reportedAtLeastMinimum`,
`onChainTruth=notVerified`, `service=reportedFailed`, `ledger=notIntegrated`,
`resend=notAuthorized`. Route and delivery both cite `provider-0`, whose native
payload reports matching amount/asset/chain. That report is not independent
confirmation of asset receipt. A completed route also does not establish that
the service succeeded. Expand **Runner result and original evidence** to read
the exact input and the same result as the CLI.

## Which prerequisites do I need?

| Activity | Prerequisites |
|---|---|
| Read the checked-in HTML/JSON | Browser or text reader only |
| Rebuild and replay this LI.FI-shaped synthetic example | Exact .NET SDK **10.0.303** selected by global.json; no external NuGet packages |
| Python API2 runner, RPC/CCTP offline fixtures | CPython **3.13** standard library; .NET build also needed for the legacy LI.FI wrapper |
| CMP06 signed-output replay | Above build + Python + Node **22.14.0** or later + pinned G6 package and jose **6.2.18** below |
| Full CMP06/local LAB test suite | Windows x64, above tools, pinned native LAB Ledger prepared separately as in [reproduction](reproduce.md); two logical CPUs available and the existing 2-GiB/180-second Job limits |

These are the validated Windows x64 prerequisites; this guide does not certify
other hosts. No wallet, key for a real issuer, paid provider, model, live RPC or
transaction is needed. Dependency acquisition is separate from offline execution.
Reading the HTML does not run CMP06. Its `notVerified` label remains unchanged
even when the separate signed-output profile is installed.

## Reproduce the checked-in example

Use a fresh checkout/extracted source under your own project directory on D.
From the repository root, run this PowerShell block. Keep the new output paths
fresh: the CLI refuses to overwrite existing HTML.

```powershell
New-Item -ItemType Directory -Force .local/dotnet,.local/nuget,.local/tmp,artifacts | Out-Null
$env:DOTNET_CLI_HOME = Join-Path $PWD '.local/dotnet'
$env:NUGET_PACKAGES = Join-Path $PWD '.local/nuget'
$env:TEMP = Join-Path $PWD '.local/tmp'
$env:TMP = $env:TEMP
$env:DOTNET_CLI_TELEMETRY_OPTOUT = '1'
$env:DOTNET_GENERATE_ASPNET_CERTIFICATE = 'false'
$env:DOTNET_ADD_GLOBAL_TOOLS_TO_PATH = 'false'
dotnet publish src/TraceCli -c Release --no-self-contained -p:UseAppHost=false -o artifacts/package
dotnet artifacts/package/TraceCli.dll replay demo/trace.json --html artifacts/replayed.html
```

Open `artifacts/replayed.html`. The command prints JSON with the six expected
values above. Its result and original input match `demo/result.json` as JSON
data; formatting and line endings may differ. Exit0 means valid input was
interpreted, including a reported service failure, not financial success.

Optional API2 wrapper (after installing Python):

```powershell
python tools/evidence_cli.py timeline demo/timeline/trace.json --html artifacts/timeline.html > artifacts/timeline.json
python tools/evidence_cli.py migrate-v1 demo/trace.json artifacts/wrapped.json
python tools/evidence_cli.py replay artifacts/wrapped.json --html artifacts/wrapped.html
```

Open `artifacts/timeline.html` and follow the evidence links. The timeline JSON
matches `demo/timeline/result.json` as data. Timeline input is the original
trace1.0 object, not an API2 envelope; existing `replay` semantics stay unchanged.
Exit0 means a valid report, including unknown/conflicting/failed outcomes. Exit2
rejects invalid input; exit5 reports I/O or execution uncertainty and grants no
authority. A pre-existing HTML file is refused, so use fresh output paths.

The same six values are under `result`; the wrapper retains trace1.0 and its
profile. See [contract1.0](contract-v1.md) and [API2/profile contracts](../contracts/evidence-v2/README.md).

## Optional CMP06: prepare the verifier first

This verifies a signed **supplied output** under explicit operator trust. It does
not verify asset receipt, authorize spending, prove execution or certify quality.
The separate [CMP06 consumer contract](cmp06-consumer.md) defines those boundaries.

For a fresh installation, download these fixed public G6 files into the current
project, not into another project's installation. The commands use `curl.exe`
only to acquire public artifacts, and verify their bytes before extraction.

```powershell
New-Item -ItemType Directory -Force .local/cmp06-downloads | Out-Null
$g6 = 'https://raw.githubusercontent.com/pouriajamali/proof-scope-gallery/940b8cd636def3bf93aa12375dfdacf469ef76df'
curl.exe -fL "$g6/releases/1.0.0/proof-scope-gallery-cmp06-0.1.0.zip" -o .local/cmp06-downloads/contract.zip
curl.exe -fL "$g6/releases/1.0.0/proof-scope-gallery-1.0.0-windows-x64-runtime.zip" -o .local/cmp06-downloads/runtime.zip
curl.exe -fL "$g6/vendor/jose-lock.json" -o .local/cmp06-downloads/jose-lock.json
if ((Get-FileHash .local/cmp06-downloads/contract.zip -Algorithm SHA256).Hash.ToLower() -ne '8f438d87f973211fbed93bff86773e8dedbd8e1007baab8707bad56f299f655d') { throw 'Contract hash mismatch' }
if ((Get-FileHash .local/cmp06-downloads/runtime.zip -Algorithm SHA256).Hash.ToLower() -ne '73522989d043378118062390e2d64d27a42178191ed554832a228f531de81983') { throw 'Runtime hash mismatch' }
if ((Get-FileHash .local/cmp06-downloads/jose-lock.json -Algorithm SHA256).Hash.ToLower() -ne '241229181b485b983ae9da1b97938a687a4744bb18f13f43874abc882f630d94') { throw 'jose lock hash mismatch' }
python -c "from zipfile import ZipFile; z=ZipFile('.local/cmp06-downloads/runtime.zip'); [z.extract(n,'.local/cmp06-downloads/runtime') for n in z.namelist() if n.startswith('node_modules/jose/')]"
python tools/prepare_cmp06.py .local/cmp06-downloads/contract.zip .local/cmp06-downloads/runtime/node_modules/jose .local/cmp06-downloads/jose-lock.json
```

The runtime overlay contains other optional components; only its jose directory
is extracted here. Setup checks every jose file against the accepted lock and all
G6 package members against their manifest. A prepared `.local/dependencies/cmp06`
must not already exist. No npm install or script is run. This setup alone does
not prepare the LAB native dependency for the full test suite.

After the build and verifier setup, run the small signed-output example:

```powershell
node tools/make_cmp06_fixture.mjs artifacts/synthetic-proof.json
python -c "import json; from pathlib import Path; d=json.loads(Path('artifacts/synthetic-proof.json').read_bytes()); Path('artifacts/trace.json').write_text(json.dumps(d['envelope'])); Path('artifacts/operator.json').write_text(json.dumps(d['policy']))"
python tools/evidence_cli.py --cmp06-policy artifacts/operator.json replay artifacts/trace.json --html artifacts/signed.html
```

Expected `signedService`: `accepted=true`, `signature=PASS`, `binding=PASS`,
`traceBinding=PASS`, `service=boundSignedOutput`; still
`spendingAuthorization=notGranted`, `financialEffects=0`, `settlement=notVerified`.
The original trace's route, delivery and service declaration remain separate.
The fixture creates an ephemeral synthetic signer; it writes no private key.
Its operator-controlled evaluation time is **2026-12-04T12:00:00.000Z**, not today's
clock. This is a reproducible historical synthetic example, not a live issuer.
Use independently obtained/pinned policy and keys for a real operator; do not
derive trust from an untrusted receipt. `--cmp06-policy` goes before `replay`.

Relevant local checks after all their prerequisites are prepared:

```powershell
dotnet run --project tests/TraceChecks -c Release -- fixtures/cases.json artifacts
python tools/check_cli.py
python -c "from tools.run_lab_checks_windows import main; main('check_cmp06.py','cmp06-fresh01')"
```

Use a fresh test suffix. The last command needs the optional LAB native runtime
because it also checks unchanged financial storage and LAB regressions. These
are local checks, not CI. Profile/schema versions, existing contract manifests,
synthetic-declaration meanings and author/license notices remain unchanged.
