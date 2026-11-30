# Primary specifications and reuse provenance

Reviewed2026-11-30. These links specify native semantics; original synthetic cases
are authored in this repository rather than copied transactions or documentation
examples. No external claims are inferred from missing evidence.

* Ethereum [JSON-RPC](https://ethereum.org/developers/docs/apis/json-rpc/): QUANTITY,
  block fields and latest/safe/finalized parameters. The recorder reads a subset.
* [PublicNode Ethereum gateway](https://ethereum.publicnode.com/) identifies the
  free ethereum-rpc.publicnode.com endpoint. [Cloudflare supported methods](https://developers.cloudflare.com/web3/ethereum-gateway/reference/supported-api-methods/)
  lists the selected read methods. Availability is measured, not promised.
* Circle [technical guide](https://developers.circle.com/cctp/references/technical-guide)
  describes emit/attest/receive, V2 header and burn body offsets. [Iris messages API](https://developers.circle.com/api-reference/cctp/all/get-messages-v2)
  defines the query and native response. HTTP reports do not verify signatures.
* LI.FI [status API](https://docs.li.fi/api-reference/check-the-status-of-a-cross-chain-transfer)
  is the first existing profile. Original status meanings are unchanged.

Python adapter and fixtures are new MIT code. Python standard-library JSON/SQLite
and the existing G2 .NET API are reused without third-party packages. The native
Ledger release pin, license and verified publisher/archive remain in
profiles/lab-dependency.lock.json and prior LAB docs; no source/guard modification.

Optional local experiment: [SmolLM2-135M-Instruct](https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct),
Apache2; [bartowski GGUF](https://huggingface.co/bartowski/SmolLM2-135M-Instruct-GGUF)
revision09816acd5d99df7be770d85ea30822623dab342c, Q4_K_M SHA256
2e8040ceae7815abe0dcb3540b9995eaa1fa0d2ca9e797d0a635ae4433c68c2d.
[Official llama.cpp b12777](https://github.com/ggml-org/llama.cpp/releases/tag/b12777),
MIT CPU archive SHA256 e00a9d36b67edec629ed2649e6cf34f3ebcc46aeafc65377e2b85ddb60a8e75d.
Existing verified model/runtime bytes were copied read-only into this project's
ignored .local directory and checked before every experiment. Model/engine are
not redistributed in the public source package. Actual engine reports build12777,
commitcaea914e9. No new downloads, external inference or inference fee.
