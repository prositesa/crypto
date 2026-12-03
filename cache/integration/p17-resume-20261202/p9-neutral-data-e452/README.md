# P9 neutral timing DATA closure proposal

This read-only comparison uses actual P9 `e4523cc0c66ee119f52968f8fb073c2ae2b6ac2a`,
P7 `9ea45edcbdaf3385ccaf8f9fca8a32fe8ea2bef2` and Root
`94d11986e160d80205e8debfd334b650ace461bb`. No tracked/canonical source,
Git state, runtime or existing sealed packet is changed.

`neutral-data.patch` is the bounded two-path DATA proposal:

- `brain_records.py`: exact original ClockSampleV1, ClockEstimateV1,
  ExchangeObservationV1, ExchangeTimingV1, OriginalDeadlineV1 and
  FinalDecisionOrigin; their one required TimingUnavailableReason alias and
  clock/owner/RiskBook/Venue imports.
- `clock_service.py`: exact original frozen/slots OwnedExchangeObservation
  plus OffsetObservation/OffsetSample imports. Existing _copy_estimate and
  clock ports already match P7/P9 and are preserved.

All six classes are AST-identical in P7/P9. OffsetSampleSnapshotV1 and
OffsetEstimateSnapshotV1 do not exist at either supplied pin; their release
description is a naming mismatch. Preserve actual original ClockSampleV1 and
ClockEstimateV1 names rather than creating aliases or rewriting nested DTOs.
The original clock.py arithmetic source is already byte-identical across all
three heads. Root's existing UtcNs alias in brain_wire has the same strict
bounded expression that P9 moved/reexported from brain_ids; no relocation is
needed. Existing ExchMs, RecordModel, GENESIS_HASH, Sha256Hex, MAX_INT64,
RiskBook and VenueId supply the remaining dependencies.

`p7-timed-dto.patch` is a separate, unapplied one-path future proposal for
brain_portal_view.py: three neutral imports, the private revision constant,
original PortalDiscussionOpening, and original timed Decision/Row DTOs. All
other DTO class/function ASTs remain unchanged. In particular it does not
copy unrelated AiBook action APIs. Existing brain_adminwire DiscussionReadV2/
StateV2 types already carry this DTO and need zero source changes; unrelated
AdminStateV2 storage/settings revision3 widening is excluded.

TimingVersion1/3, _native_timing_version and BeforeValidator are not required
by these classes or timed DTOs. No record family, kind, version/map/reader
revision, horizon, clock source/provider/producer or native authority is added.
The original262144-byte native cap and private page bounds remain in force.
Models can decode supplied P7 timed DATA; this does not make the root journal
reader accept or produce P9 version3 records, provide missing deadlines, or
grant PAPER/HUMAN/recovery authority.

The exact original constructors, dependencies and nullable/required fields
are recorded in reconciliation.json. OriginalDeadline accepts a supplied
UTC/exchange pair and requires a known origin; it does not reconstruct a
missing pair. Timed DTO v3 requires a final-call reference when a final outcome
exists; preserve that original one-way condition without inventing a stronger
constraint. Original tuple/reason/null ordering and canonical output semantics
are retained.

Proposed modules compile in memory only, with no application imports. Existing
classes/functions and all record maps/version constants retain their ASTs.
No behavior tests or qualification ran. Root must claim paths before any
tracked source work; real direct codec/negative/frame controls and producer
integration remain separate work.
