# Fixed local triage and scenario-selection experiment

Protocol, prompt, grammars,20 held-out facts/answer key and8 scenario contexts are
in evaluation/. Hashes were frozen before inference, not tuned on results. No
labels or rule outputs appear in the model prompt. Both methods receive the same
prepared facts and one proposal per case. Scenario outputs select one of8 fixed
codes subject to supported/covered sets; this is constrained selection, not free
scenario generation. It establishes neither open-ended novelty nor production value.

Model: SmolLM2-135M-Instruct Q4_K_M/llama.cpp b12777 CPU,2threads/context1024,
seed0/temp0/max12 tokens/case,28 requests,116 generated tokens total. Executed in
2CPU/2GiB/32process/180s Windows Job. Local loopback only. No model storage,
payment, validity, accounting or resend capability.

| Metric | Deterministic template | Small local model |
|---|---:|---:|
| Correct incident label /20 |20|7|
| Correct evidence citation /20 |20|17|
| False alarm /4 no-issue cases |0|4|
| Missed issue /16 issue cases |0|0|
| Wrong explanation label /20 |0|13|
| Unparseable |0|0|
| Sum measured triage milliseconds |0.2857|18584.461|
| Valid scenario /8 |8|2|
| Valid and uncovered scenario /8 |8|0|

Total model experiment including startup/scenario requests:21674.9ms; server
stopped; external inference requests/fee0. Electricity cost not measured. Rule
timing excludes parsing, as does the model comparison on prepared facts; model
latency includes local request/generation. No hardware-independent speed claim.
The model did not improve this bounded task; keep the deterministic template.

Two sandboxed startup attempts generated no predictions because localhost was
unreachable from the client; owned server processes were stopped. The successful
run used authorized localhost access with the same kernel caps and unchanged
protocol/model. The negative result is preserved, not replaced by an unmeasured
larger model or an external API result.

Reproduction is optional: prepare the pinned local model/official CPU archive
with tools/prepare_triage.py, then use the bounded launcher with
evaluate_triage.py and a fresh output name. No weights are bundled. Offline core
reproduction needs no model or network. G2/CMP01/02 triage and CMP03 scenario
selection are advisory evaluations; deterministic reference remains authoritative.
