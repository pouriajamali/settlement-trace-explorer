# Decision 0003 — bounded LAB budget/recovery policy

Date2026-11-30; owner G2/CMP-02. Implement `lab-budget-recovery-v1`, contract1.0, alongside unchanged `lab-service-credit-journal-v1` and LI.FI observation profiles. The new owner-authorized policy belongs to G2; it is not a shared baseline edit or a new general ledger. SQLite transactions provide budget admission; the existing pinned C# LAB adapter and unchanged native ledger provide journal effects and saved receipts.

## Units, identity and consumer scope

One owned local store, one fresh native LAB/scale2 book, one immutable cap1..10^12 minor units. All amounts are integer atomic LAB units. No token/chain/u256 conversion. Intent fields are exactly profile/version/storeId/requestId/operation/reservationId/amountMinor/unit/scale/bindingDigest. IDs are bounded ASCII; bindingDigest is an external request content fingerprint, not service execution/quality/proof. Canonical UTF-8 JSON sorts ASCII keys, has no spaces/newline and uses integer tokens. Same store/requestId with changed canonical content conflicts before mutation; same content returns the exact saved receipt, including its historical quota snapshot. Rejected decisions are saved too. Live quota is a separate status query.

reserve: positive amount and new reservationId; release/commit: amount0, existing reservation/binding; refund: positive amount linked to a committed reservation and the same binding. Reserve/release are local policy transitions. Commit/refund each plan exactly one deterministic native journal request ID before invoking the existing adapter. Consumers get versioned receipts and positive/negative vectors; actual G3/G6 adoption remains unverified and no consumer code is changed.

## Atomic budget/refund invariants

Under one `BEGIN IMMEDIATE` control-DB transaction, enforce `active reservations + commit-pending + committed charges - finalized refunds <= cap`. Pending commit keeps its reservation charged against cap. Pending refund never frees cap. Refund admission checks `finalized + pending refunds <= committed charge`; release cannot cancel a commit-pending reservation. A refund is tied to its eligible charge, not an arbitrary reverse declaration. Per-store limits bound requests/reservations/native effects; SQLite busy/I/O/timeout is UNKNOWN, never zero effect. FULL synchronous + DELETE journal and normal SQLite recovery are used on the owned policy database.

## Two-store recovery and fencing

Policy DB and native journal are separate transactions; **no cross-DB atomicity** is claimed. The control transaction persists immutable intent + journal plan and conservative capacity allocation, then commits. A claimed worker carries a monotonically increasing per-effect fence and expiry. Dispatch uses the persisted plan and deterministic native ID; finalization requires the still-current unexpired fence. A stale worker cannot release/credit quota or finalize. A delayed old native call can only replay the same native request; the unchanged ledger resolves that identity. Verified receipt and policy accounting update commit together in the control DB. A crash before that commit leaves the effect pending and quota held; replay reobtains the native receipt and finalizes once.

States: RESERVED -> RELEASED, or RESERVED -> COMMIT_PENDING -> COMMITTED. Separate refund effects PENDING -> DONE accumulate against a committed reservation. Lost/malformed/timeout response leaves UNKNOWN/PENDING, with its exact request and plan recoverable. Recovery never creates a fresh identity. Reconciliation compares native stored canonical posts/receipts with persisted plans and completed-effect references. Unknown/foreign/conflicting native effects or missing confirmed effects cause HOLD. Backups, hostile replacement, policy-DB loss, distributed hosts and power-loss durability are outside the demonstrated claim; never initialize a new policy store over an old journal.

## Predeclared acceptance cases

1. Cap1000; simultaneous8 workers reserving600: exactly1 acceptance,7 saved denials, exposure600. A subsequent400 reaches1000; another1 is denied. Release600 and commit400 keep arithmetic consistent.
2. Charge400; competing refunds250: exactly1 admission; finalized+pending remains250; another151 denied; valid remaining150 accepted. No cumulative refund above400, even across restart/duplicates.
3. Same request reordered replays exact receipt/digest; changed amount/binding/operation conflicts. Wrong store/units/precision/input shape rejected.
4. Actual owned process interruption before/after policy admission commit, after native commit before finalization, and before/after finalization commit; independent raw SQLite oracle verifies predeclared row/effect totals. Native transaction itself is unchanged and its internal pre-commit kill hook is not fabricated.
5. Restart, repeated recovery and stale-fence delivery leave one native effect and one final receipt. Real storage contention and missing/timeout/malformed journal response remain UNKNOWN with held capacity.
6. Reconcile a planned uncertain native post and detect a foreign or mismatched native effect without changing financial totals. Preserve original49-case trace corpus and428+10 checks; rerun original54 LAB adapter checks into fresh evidence paths.

References: SQLite [transaction semantics](https://www.sqlite.org/lang_transaction.html) and [atomic-commit boundaries](https://www.sqlite.org/atomiccommit.html). Only per-file transactions are relied on; our two files are not an attached-database atomic transaction. Tests and artifacts stay local on D; CI and all publication are forbidden this turn.
