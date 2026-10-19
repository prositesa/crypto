# Legacy quality publication: finite first slice

This proposed slice is ready for root/peer adoption under claim4ac102e6. It changes only NEW `src/trader_domain/quality_publication.py`, `publisher.py` and `state.py`; the test author owns only NEW `test_quality_publication.py`. No implementation is authorized by this cache artifact. There is no new clock path, frozen-facts evaluator, hysteresis transaction, source owner or ENTRY permission.

## Exact data and entry points

All new data classes are frozen, slots, keyword-only, with required fields.

- `LegacyQualityTime(evaluation_mono_ns:int, later_host_utc_ns:int, estimate:OffsetEstimate|None, exchange_now_ms:int|None, present_ms:int)`. Its read-only `judgment_utc_ns` property always returns None; it is not an overrideable constructor field.
- `QualityPassRow(snapshot:SymbolSnapshot, admission:Admission, requirements:SymbolRequirements, inputs:tuple[InputVerdict,...], provisional:SymbolVerdict, final:SymbolVerdict)`. Inputs are the actual **shown** _Work inputs. The snapshot includes the complete original ContractRecord and nullable source receipt times.
- `QualityPassPublication(time:LegacyQualityTime, rows:tuple[QualityPassRow,...], global_verdict:GlobalVerdict)`. Rows are the entire producing universe in original order, including EXCLUDED and LISTING_UNKNOWN rows. The global calculation consumed all provisional rows; the final legacy map stores only nonexcluded final rows.
- `QualityPublicationStatus` has exactly ASSOCIATED and INVALIDATED_DURING_PASS. It describes the private writer outcome, not source authenticity or permission.

`MarketStateStore._begin_quality_pass()` creates an internal _QualityPassWriter retaining the actual private publication control predecessor. `writer.publish(publication)` returns that status. This helper is captured before the existing M0 read; it accepts no caller sequence, public token or PASS flag. It provides reentrancy detection only, not producer authentication.

`MarketStateStore.capture_quality_pass()->QualityPassPublication|None` captures one pointer and returns a fresh detached batch. The concrete `MarketViewImpl` adds the same method delegating to the store; the MarketView protocol and session.py are unchanged. This read performs no clock calls, freshness renewal, UNKNOWN fallback or latest-listing backfill.

Existing `publish_verdicts(verdicts, global_verdict)->None` keeps its signature and legal direct/partial/unknown-symbol use. Its new complete-provenance slot is **always None**, even if those keys happen to match all current symbols. Its original own-symbol-key validation remains.

## Original observations; exact legacy behavior

Only SymbolVerdict/GlobalVerdict.as_of_mono_ns equal the pass M0. InputVerdict.since_mono_ns is the original condition/hysteresis start and can be older or None; snapshot receipt times remain unchanged.

Keep the existing call sequence/count: run_pass reads M0 once, _context calls estimate, then reads host UTC once. Retain that raw existing host reading before the current floor. Do not add read_bracket, another time observation or another provider callback. Keep the exact legacy split floors: host_ms plus offset_ns//MS when signing usability allows it, else host_ms. No state/signing-to-ENTRY inference is added.

M0 and the later host observation are distinct originals. Neither the later U, U+offset, current clock state nor an anchored mapping proves the exchange-corrected UTC of the earlier judgment M0. The new judgment UTC therefore remains None. RiskInputs timestamps require exchange-corrected UTC; raw host U must never fill SymbolQuality.as_of_utc_ns. Preserve the raw original OffsetEstimate, but do not invent a selected sample/snapshot or actual Listing fetched/source-age evidence that the current pass never retained.

Record each actual _Work row, actual provisional value and actual final value without changing their evaluation order. Empty/unavailable fields and all source times remain unchanged. Admission.EXCLUDED need not have provisional=True. LISTING_UNKNOWN may inject unknown/empty inputs and clear book_judged despite the requirements. Validate by calling the actual existing aggregate_symbol twice over the captured operands, not by invented field equalities. Require global_verdict.clock_state to equal the retained time.estimate.state (or None); rebuild aggregate_global from its actual shown inputs/connections/clock_state for full output comparison; do not rerun hysteresis or claim to recompute raw breadth from raw sources.

## Strict copy boundary

Validate exact original classes, complete fields and native enums/bools/ints/tuples before copying. Missing original fields must fail rather than acquire a constructor default: this includes ContractRecord's optional defaults and SymbolVerdict.book_judged. Preserve the declared ContractRecord values and Decimal encodings through public reconstruction; nonauthoritative framework caches must not become source fields. Do not use generic deepcopy/pickle or regard frozen outer objects as enough.

Build a private detached publication and a separate legacy read graph before publication. New outward captures are fresh detached graphs as well. Reflective mutation of source values, old legacy outputs or one returned capture must not change the private provenance or another result. The copied verdicts prove structural association only; directly constructed valid DTOs still do not prove who judged them.

## One pointer and exact reentrant failure rule

One private _PublishedQuality pointer carries the legacy map, optional global, optional private publication, and a private control identity leaf. Build all maps, copies and both possible result shells before installation. After every fallible or potentially reentrant copy/validation step, compare the writer's actual predecessor leaf with the current leaf, then choose and install one already-built shell.

With the same predecessor, install the associated batch. If a synchronous estimate/books/proof/resume/other callback reentered a governing store action, preserve the old successful run_pass legacy outputs but install complete provenance=None and return INVALIDATED_DURING_PASS. No complete old batch may be resurrected. A nested successful pass or direct legacy replacement changes the control too. A-to-B-to-A cannot restore its identity. There is no caller-provided revision authority.

Every valid disconnect changes the control and clears provenance, including affected==() or a currently unrelated link. Keep the existing legacy affected-row removal/global behavior. invalidate_all clears the batch and its existing legacy outputs/counters/epoch as before. Any actual listing add/remove/changed ContractRecord clears complete provenance, even where old legacy verdict behavior keeps the row. An equal-record listing refresh does not renew or change the original batch time. Normal top/mark ticks do not clear a captured quality pass.

All private legacy row removal paths, including _forget and _drop_from, must use copy-on-write shells and clear the complete provenance. Never splice an old surviving subset into a complete batch. This remains the existing synchronous single-owner store contract, not cross-thread safety or the future same-repository publication lock.

## What failure does and does not roll back

A new DTO validation/copy/construction failure before the pointer swap leaves the current published pointer unchanged. It does **not** undo the existing publisher's seen/hysteresis, request queue, window-pruning or collaborator effects already consumed in that failed legacy pass. They remain legacy side effects; no pure prepare/rejected-install retry claim is made.

Preserve existing _passes/_shown/_last_global and ask_proof placement/evaluation semantics. If a later legacy result/memo operation raises after store publication, the complete structural batch was published; do not label it unpublished or manufacture a repeat pass. The first slice promises one successful batch publication, not an atomic transaction of all publisher history and external request state.

The prospective frozen-input/native-bracket evaluator is deliberately deferred: time-dependent window pruning, activity decay, resync/listing ages, resume repair, mutable hysteresis and early-proof requests need a separate complete transaction contract. This first slice does not smuggle that work into a timestamp field.

## Bounded proof plan

The JSON specifies thirteen focused controls: genuine complete pass including excluded/listing-unknown rows; exact old clock calls/split floors; delayed host observation with UTC still None; direct legacy incomplete batch; equal/changed/add/remove listings; disconnect including empty affected; invalidate_all; detached aliases; malformed original graphs fail before swap; before/after-store failure distinction; no-clock stale capture versus ordinary UNKNOWN fallback; reentrant invalidation/direct or nested publication including A–B–A. Old tests stay unchanged and only selected existing publisher/state regressions are needed if root authorizes them.

Actual source ownership, complete raw fact capture, original corrected judgment UTC, full69/prelude compilation, the current-time collector/engine and durable/ENTRY acceptance remain unimplemented.
