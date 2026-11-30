# LAB service-credit journal profile 1.0

Decision: introduce a **separate, wholly synthetic service-credit journal adapter**, using the existing ledger's native LAB/scale2 contract unchanged. It does not replace `lifi-status-observation-v1`, convert a token amount, establish chain settlement, or supply a service verifier. Its status is a candidate until the pinned executable and storage checks run.

Local investigation status: the pinned executable/storage route passed54 checks in a bounded Windows Job. See [the local evidence and remaining gates](lab-local-validation.md). This verifies only the journal wrapper; the full CMP-02 gate and G3/G6 compatibility remain open.

## Authority, units and bounds

Profile ID: `lab-service-credit-journal-v1`; version `1.0`; accounting scope: `synthetic-journal-event-only`. Unit is exactly `LAB` and scale exactly `2`. `amountMinor` is a JSON integer in `1..1_000_000_000_000`, with no fraction, exponent, sign or string coercion. The baseline allows at most 1000 posts, 3000 splits, 16 MiB main database, 32 MiB known sidecars, 1 MiB/depth8 input. These are admission/resource bounds, **not an aggregate service-credit budget or a proof of available balance**. The adapter has no exchange rate and does not accept chain, token, asset address, model, task, input/output digest, budget or reservation fields.

Native accounts remain `cash`, `clearing`, `fees`; the adapter uses two splits only. `charge` records a declared synthetic service-credit debit (`cash` debit / `clearing` credit). `refund` records the reverse declaration (`clearing` debit / `cash` credit). Neither is a network payment, actual service execution or bank balance.

## Intent and identity

An intent has exactly `profile`, `version`, `bookId`, `effectId`, `operation`, `unit`, `scale`, `amountMinor`. `bookId` is the ledger's actual 32-lowercase-hex identity; `effectId` follows its native requestId pattern, case-sensitive, 1..64 ASCII characters. The adapter passes this exact effectId as native requestId. It deterministically maps charge/refund to the native account-sorted balanced splits. No field whose semantics would disappear at the baseline boundary is accepted.

Canonical intent digest is SHA256 over a documented compact, ordinal-key-sorted JSON representation with integer amounts, fixed profile/version/unit/scale and no newline. Native saved receipt also contains the baseline's canonical request digest. Same book/effectId/content must resolve the same native receipt bytes and hash. Same book/effectId with changed amount or operation must conflict, never create another post. Book identity is part of scope; an effectId in a different book is not globally the same effect. A digest binds content, not authentication or rights.

## Reservation, cap and refund limits

`reservation=unsupported`, `aggregateBudget=notEnforced`, `balanceEligibility=notChecked`. There is no reserve/consume/release API or hidden sidecar ledger. The storage capacity and amount bounds above cannot be advertised as G3's spent-plus-outstanding invariant.

Refund is a separately identified, explicitly requested synthetic journal event. This profile does **not** authenticate its relationship to an earlier charge, check original-charge existence, prevent total refund exceeding a charge, or infer completed asset return. The adapter refuses `refundOf`/partial-refund/budget fields because the native contract cannot bind/enforce them. Consumer requirements for such invariants keep the full CMP-02 refund/reservation gate open. Calling a reverse post `refunded` without that limitation would be incorrect.

## Receipt and unknown/recovery

The output envelope carries the candidate profile/version, intent digest, native disposition (`posted`/`replayed`), exact receipt string, SHA256 of its UTF-8 bytes, native request digest and sequence. It must check schema/profile/bookId/requestId/unit/scale/totalDebitMinor against the supplied intent, then bind the native request digest to the exact deterministic mapped request. The receipt is evidence of a synthetic journal effect only. Chain observation and service-delivery axes are unchanged and cannot be upgraded from this receipt.

An I/O failure, timeout, absent/malformed output, unsupported build, hash/identity mismatch or baseline exit1 is `unknown`/incomplete, not a proven rejection or zero effect. A known baseline exit2 is surfaced as rejection/conflict with no invented success. Recovery requires the caller to submit the **same saved intent and effectId** to the same pinned baseline/book. It is an explicit local journal replay, not a financial/network resend or a newly generated identity. No automatic retry with a new ID is exposed.

## Implementation boundary and gate

Only the public, hash-pinned baseline CLI is eligible; no changes to its source, SDK pin, helper or shared repository. A G2 wrapper may validate/map intent and check returned evidence; it must not implement storage, transaction locking, reservation or a replacement journal. Owned test books and downloaded artifacts stay under G2's D workspace. The baseline is a separate optional executable dependency; LI.FI trace demo stays dependency-free.

Required bounded tests: actual new book and journal writes, same-ID exact receipt replay after reopening, changed amount/operation conflict, reverse declaration, invalid units/bounds/unknown fields refused, native receipt/hash agreement, independent stored-post count and balance observation, and explicit lost-response recovery. Simulating response loss after the child committed is not a pre-commit crash, power-loss or distributed race test. Do not expose fault hooks absent from the public CLI or rebuild upstream with modified source.

Even if these limited tests pass, reservation/storage concurrency, eligibility-bound refund, commit-boundary crash recovery and G3/G6 negotiated-consumer contract gates remain **unverified**. No consumer fixtures change automatically. Full CMP-02 and G2 P3 cannot be declared passed solely from this adapter.
