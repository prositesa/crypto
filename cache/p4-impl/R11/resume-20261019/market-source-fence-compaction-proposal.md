# Private market fence compaction proposal

Use an immutable fixed per-family index: broad_closed, explicit_closed keys, and exact repaired exceptions while broad_closed. If diagnostics consume cause kinds, retain latest current cause per unresolved scope. Replay pending nodes oldest-to-newest off-lock.

A broad TRUE clears repaired exceptions but preserves explicit closed rows. Broad FALSE clears only broad closure and its exceptions, never explicit row closures. Exact TRUE adds its closed row/removes repaired exception. Exact FALSE clears its own explicit closure and adds an exception only while broad is closed. Thus broad repair cannot launder a distinct row, while a later genuine row repair can override its own older broad closure.

On ordinary already-indexed unblocked ticks reuse the same lineage; add no resolution node or index rebuild. Genuine matching repair updates only that family off-lock and uses unchanged invocationRoot wholeCAS. Successful quality rounds compact rather than accumulating2nodes per pass. Mandatory latest known close stays bounded append/shell underLock, never a700-row rebuild. Identical consecutive family/key/kind closedTRUE heads can coalesce, but each actual control still changes Root/governing identity and cannot remove other scopes.

No claim of constant worst-case time/memory under indefinitely failing, interleaved controls. Pending backlog and truly unresolved key cardinality are separate; do not discard unknown/old keys by TTL. A hard universal bound would need separately adopted concrete persistent-index/representation publication rules. Do not put fallible bulk compaction before mandatory closure or rebase positive work during representation cleanup.

Cache-only proposal and source-read examples; no source/test/product/runtime execution by reviewer. Root owns implementation/proofs. PublicFrame remains historical inspection, private Root/fences govern actual association, and no ENTRY/fullR11 acceptance follows.
