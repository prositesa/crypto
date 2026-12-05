# E15 actual keyless Paper producer

This scope implements the existing VenueReads/Writes/Events ports over the shared
pure VenueCore. PaperRepository uses the original WriterThread, paper schema2,
FULL transaction, per-file audit and outbox. Every committed batch binds the
complete native matching state, remaining liquidity, funding IDs/history,
monotonic-independent market watermarks, original provenance, serial and deterministic
wire counter. It is audited as an exact flat delta against the previous revision or as
a complete checkpoint (genesis, and whenever the deltas since the last one reach its
size); both carry the SHA-256 of the complete transition and of its base, re-derived by
every reader and proven by the writer before it writes the row (a delta that would not
re-derive it is written as a checkpoint; a checkpoint that would not is refused). Older
complete-transition rows stay readable as checkpoints. A repository
verifies only rows appended after its verified replay while the writer connection proves
that only its own commits and acknowledgements wrote since; any other write returns to
full verification (test_delta_storage.py counts that work). A refresh that moves only
the observation instant, with no financial owner bound, commits nothing and consumes no
wire counter. Native ORDER/ALGO snapshots remain separate in that journal; a triggered
conditional and its linked child share the schema's single ALGO mirror row. Unrelated
client/native identity changes are refused. Queries/restoration never repeat a write.

Synthetic tests use explicit public prices/profile/capital and a test market port,
original native offset estimator and actual per-host RestRttWindow. SQL rollback and
close/reopen use real Linux Store/SQLite handles. This is component evidence, not a
live feed capture, ready/approval proof or PAPER financial Risk RESTORED root.

Required followups remain: actual contract-print supplier and composition, closed
minute/mark-kline full-gap replay supplier, PAPER financial/virtual-cash/Guard/S9
restoration, trade lifecycle consumer/materialization, and full FM/phase acceptance.
No LIVE file, key, exchange write, current source timing or old E10 gate is replayed.
