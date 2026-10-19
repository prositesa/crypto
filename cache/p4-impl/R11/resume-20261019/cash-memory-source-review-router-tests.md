# Independent source review — captured cash memory candidate

Read review closes with **no concrete source blocker** for frozen `memory_store.py` SHA `500414a2f40db6256345f3eaa67d3ca25550ad6f662160496f576de85c3fc103`. This is source-only clearance of the adopted bounded API; runtime/tests remain pending. No product function, test, Git/sync/router command or tracked edit was performed.

Compared the whole source against preserved baseline `cash-memory-history/memory-store-b477a586-before.py` (`b477a586…`). All29 unchanged original top-level definitions were AST-compared. Only BookSnapshot, DecisionReceipt, privateBook, receipt-copy and MemoryRiskRepository change; within the repository only constructor/read/commit/prepare change. Existing strict model/Fraction/H1, audit/state/spec and full-context binding helpers remain unchanged.

The new positive-prior proof at lines730–770 binds the actual private receipt and context index, final record hash/bytes and record membership, original committed after-stamp, then public producer replay and full original spec/requirement equality. A caller summary/hash or constructor-injected ledger cannot supply that association.

`_cash_for` validates every positive base item and its exact full financial epoch before producing a successful result. Paying-pool filtering affects only the sum; a foreign-pool positive item is still validated. The charge is full originalH once per positive item, added to newH with exact Fractions against the original pool's raw native available balance. No initial-margin double debit, balance overlay or proportional release appears; equality passes.

Success and prepared refusal both pass the same final duplicate/root/book/head CAS. A concurrent original commitment is recovered before returning refusal. Refusal has no executable payload and no root/audit/state/H1/context/receipt/ID mutation. All producer replay, copy, graph validation and serialization are outside the publication lock; its body has only owned pointer/index/scalar checks and the optional one root assignment.

Non-entry prepare preserves existing private hold history. Snapshot captures one book/ledger and constructs detached summary/pool wrappers. Receipt cash copy reconstructs a fresh public requirement and fresh native Fractions/pool wrappers before publication. No new caller requirement/flag or alternate commit bypass is added.

The machine-readable review pins source, baseline, dependencies,16 individual checks and exact source ranges. The previous pending-contract review is preserved under `cash-memory-source-review-history/`. Root-reported source statics were not rerun by this reviewer. Test-author fixture correctness and actual execution still require their separate evidence. Captured cash facts provide no current/final source freshness, governing clock/producer authority, lifecycle/recheck/dispatch or durability claim.
