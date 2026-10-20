# Effective paper configuration and fee custody — proposal v1

Status: CACHE-ONLY DESIGN PROPOSAL. Root has not adopted this API, time convention, ownership claim or implementation scope. No product source/test change, product call, functional run or ENTRY acceptance is part of this proposal. Existing accepted source remains frozen.

## Exact finite scope

Own the two actual values selected by the existing native `build_settings` call: `paper.fee.maker_rate` and `paper.fee.taker_rate`, for the already configured PAPER or SIMULATION book. Bind them to the actual existing flat virtual genesis and SAME repository root. Preserve the complete original selected row/default provenance. Do not claim a complete effective RiskConfiguration: risk limits/method/gate-policy, working limits, ceilings/steps/canary, operating authorization and guard/lifecycle sources are separate missing families.

This finite source produces a configured PAPER cost model. It neither observes an exchange's live account tier nor grants a LIVE FeeSource. Existing `synthetic_paper_table` remains the only selected Phase4 synthetic bracket mechanism, labelled SYNTHETIC_PAPER with `as_of_utc_ns=None`; it is not restamped or turned into a fetched table.

## Source facts that constrain the design

* `admin/ctl/virtual_account.py:202-205` already copies native bootstrap/rows and calls the real loader. `_seed_config:143-179` preserves only initial capital plus row/default origin. This is not a fee snapshot.
* `config/settings.py:224-259` validates the entire supplied configuration. Per-key rows must have versions 1..n, without duplicates/gaps; invalid supplied rows never fall back to defaults. Actor/class/consistency checks remain the loader's rules. Optional-unset and None cannot become favorable values.
* `risk_inputs.py:835-843` documents PAPER configuration as a FeeRates source, but requires a nonoptional `as_of_utc_ns`. Evaluator858-861 and independent verifier304-305 both require fee freshness. `GatePolicy:229-237` explicitly defines `fee_max_age_ns=None` as unknown/closed. Current registry does not provide an adopted fee-age key or a PAPER exception to that check.
* Existing `VirtualAccount._prepare` reads the injected clock off-lock. That is accepted genesis evidence; it is not the adopted v4 trusted final publication protocol. Do not silently rename its time as a new exact config-activation observation.
* v4 source contract7c00b436/df0bd9f0 requires SAME root/lock, detached values, owner-held originals, actual predecessor/ABA checks, and no expensive callbacks under the lock. Its root adoption explicitly says implementation_accepted=false.

## Proposed exact records

Names below are proposed, not existing APIs.

`PaperFeeSelection` is a frozen detached value record with required fields:

* `book: RiskBook`, exactly PAPER or SIMULATION;
* `source_kind: PAPER_CONFIGURED_MODEL`, one literal native enum value;
* `maker_rate: Decimal`, `taker_rate: Decimal`, exactly the finite native Decimal values returned by the actual loader, with its existing inclusive [0,1] constraints;
* `maker_origin: SelectedConfigOrigin` and `taker_origin: SelectedConfigOrigin`;
* no symbol, exchange-read timestamp, live-tier status or availability default.

Each `SelectedConfigOrigin` has the exact literal key, native selected version, source REGISTRY_DEFAULT or CONFIG_ROW, the exact value/type/class descriptor and complete selected row evidence when present. Preserve all original supplied versions for those two keys privately, with the selected row association. A default has version0 and no row timestamp/actor; its code-registry descriptor supplies provenance. A selected row retains its original key/class/type/value_json/version/ts_utc_ns/actor/rationale/evidence_refs. Preserve historical row timestamps literally, including future-looking values the existing loader legally accepts; they are historical metadata, not an availability clock. Do not add a new row-time validity rule in this slice.

An actual load privately retains the exact loader result identity, its detached two-key projection and original copied row association. Public construction of PaperFeeSelection/Settings/ConfigRow, a matching hash, or a reconstructed version tuple does not establish that invocation. Actual native tests must use the real factory and real loader, not donate a DTO as a positive producer.

`PaperConfigActivation` has required fields:

* detached `selection: PaperFeeSelection`;
* actual book/genesis association and before/after repository coordinates;
* actual owned selected clock snapshot/source/slot, raw M0/U/M1 and scalar match results;
* `activation_time_basis: LOCAL_CONFIG_EFFECT`, and corrected `activation_utc_ns=T`;
* `exchange_rate_observed_at_utc_ns=None`, explicitly unavailable;
* a private invocation/predecessor association kept by the owner, never accepted from this public receipt.

The receipt says that this local model became effective in this memory world. It does not say that the rate was first authored, first published by an exchange, checked against a live tier, or simultaneously observed with its original config-row timestamp.

## Proposed APIs and storage

The repository constructs one fixed `PaperConfigurationOwner` per actual native virtual book. No supported standalone owner constructor or public `publish(selection)`/`set_fee_rates` exists. Native composition supplies the SAME real loader invocation and genesis owner. Generic memory repositories without native configuration remain explicitly unavailable, preserving existing standalone behavior without gaining source authority.

Proposed operations:

* `capture() -> PaperConfigView`: historical detached active selection/activation and explicit availability/closure. Capture one root pointer under `_publication`; copy outside; read no clock, loader, file, network, estimator or fresh MarketView fallback.
* initial native `activate_loaded_configuration()` is internal, takes no caller DTO/reading/offset/generation argument, and uses the already retained actual load. Its result is INSTALLED, STALE, UNAVAILABLE or an original DUPLICATE result, with no implicit retry.
* native `reload_from_original_rows(bootstrap, rows)` is a distinct explicit configuration operation using the same strict copies and real loader, not a FeeSource refresh. Initial implementation may reject reload as UNSUPPORTED; that must be an explicit closed limitation, not a silent reload success.
* `close(reason)` is an owner control operation for a real known invalidation/source loss/retirement. It closes against the LATEST root before any fallible outward mirror work. It never stale-drops, clears unrelated closures, alters genesis capital or releases cash/H1.

Store the new configuration state with the existing private virtual-book child on the SAME `_Root`, explicitly unavailable when absent. Do not create a second root/lock or initialize a dummy all-risk frame. Every existing financial/clock/market/root constructor must retain that child. The exact additive private representation is a root implementation choice; preserve the existing public genesis receipt and economic model bytes.

## Actual activation bracket and atomicity

The truthful recommended convention is a new actual local configuration activation. It cannot be inferred retroactively for an existing selection.

Off-lock: capture the actual predecessor once; validate/copy the complete selection and origin graphs; verify the actual owned genesis association; capture the owned clock snapshot; make an explicit real preparation bracket to compile `CompiledClockPlan` using the existing fixed `compile_clock_plan`. Build all large maps/outward payloads before lock acquisition. No extra HTTP/time-server probe, estimator refresh, registry fallback, signature request or small-RTT meter is added.

Under SAME `_publication`: resolve an exact already-active invocation duplicate first, returning its ORIGINAL receipt without a new clock read; compare actual root/book/genesis/source predecessor identities; invoke the pinned concrete clock-module `SystemClock.read_bracket` implementation to obtain actual M0/U/M1; invoke the pinned fixed scalar `check_clock_plan`; require its selected source/signing usability and whole-bracket mapping conditions. This is a configuration clock association, not entry-clock permission: a mathematically stable NO_TRADE branch must never acquire ENTRY authority. No structural arbitrary Clock fallback, projector, estimator, loader, codec, model validator or user callback runs under the lock.

Compute T from actual U plus the exact selected original offset, never anchorUTC+elapsedMono. Only small immutable activation/evidence and root/result shells may be formed after the read. Bind them and install one root pointer before unlocking. M0/U/M1 remain three ordered original observations, not simultaneous ones. All public pointer captures and governing writers wait on the same lock, so a successful config effect can linearize at middle U. Any changed predecessor, mismatch, reversed/native-invalid read or pre-swap exception publishes no positive candidate. Allocation failure leaves old/closed state intact. A lost response after swap is recovered from the original owned receipt without renewal.

ManualClock/injected test doubles are useful outside this final native positive path but cannot gain trusted clock authority through duck typing. An exact test strategy for the fixed clock primitive must be adopted with this API rather than falling back to the genesis callback path.

## Failure, closure and reload behavior

Initial load/activation failure returns no fully ready native runtime. Actual preceding clock probes/genesis publications are not fictitiously rolled back; borrowed resource ownership and retained failure evidence stay explicit.

For a proposed in-memory config edit, the old config remains the effective value until an atomic successful install; validation failure has no effect. This is valid only when this owner is the SOLE effective-config writer. If an external authoritative source has ALREADY changed or becomes unreadable, the native adapter must first call `close` on the latest root, then attempt load. Retaining an old open selection after such known change is forbidden. These two events must be distinct APIs/invocation kinds, not an inferred boolean supplied by a request.

A same-selection reload is determined by complete selected values AND original origins/history, not numerical equality alone. Exact unchanged source is a no-op returning the old activation; it reads no final clock, does not renew fees and does not clear a known closure. A legitimate fresh repair after closure must identify an actual original source-read invocation; it may reopen availability via a new governing publication while retaining the old fee-selection/first-activation history. It does not pretend those old fee values became newly exchange-observed. Same values with a new legitimate row/version are a new local config selection and governing event, not proof of a new exchange fee tier. A->B->A still yields distinct predecessors and invalidates prior preparation.

For supported reload, reject attempts to mutate starting capital, bootstrap resource bindings, book, registry constants or unrelated effective-config families through this narrow two-key API. Do not silently apply a subset of a full changed Settings result. Either all nonfee effective dependencies are exactly the pinned originals or the operation is UNSUPPORTED and remains closed if an actual source change was announced. Current code has no full reload coordinator or persistence transaction; neither is fabricated here.

## Honest FeeSource limitation

This slice can make an actual configured-model selection and local activation inspectable. It cannot silently set `FeeRates.as_of_utc_ns=activation_utc_ns` and call the rate exchange-observed. Nor may capture/reload stamp now, change old kernel semantics, choose a fee-age budget, disable the freshness check, or use None as an unlimited age.

Before exposing an executable fee_rates bridge, root must separately adopt what `FeeRates.as_of_utc_ns` means for a configured non-LIVE model and the actual source of its finite freshness policy. If the accepted meaning is original local model activation, label that basis in the owner-held association and preserve its first original timestamp; existing evaluator/verifier freshness remains unchanged. Without that real policy/bridge, the fee port remains unavailable for admission and full ENTRY stays closed. Paper configuration remains useful original evidence. LIVE requires its actual later venue-account fee producer and can never use this source.

## Acceptance obligations, not executed checks

1. Actual native loader/default and legal multi-version row controls preserve exact Decimal/type/origin/history; actor/type/gap/duplicate/invalid supplied rows fail without fallback. Both fee keys are required.
2. Public DTO/Settings donation, unknown field/private graph, class substitution and deep alias mutation cannot mint a native load or mutate retained config.
3. Source/current-genesis/financial/market/clock changes during validation, copy or candidate allocation yield STALE with the genuine winner intact. Same-value ABA is stale.
4. Trusted final clock ordering, allowed wall step, whole-bracket interior competitor, exact signed edges, stable NO_TRADE, exception/allocation failures and post-U pause have direct controls. No provider/projector/copy callback runs under lock.
5. Capture and exact no-op/duplicate perform zero clock/loader/network reads and retain original activation. Real reload and external-known-change paths prove the distinct closure behavior; no older source or stale repair reopens a newer closure.
6. Test delayed capture and repeated same source against the unchanged fee freshness kernels: no renewal or invented policy. Explicit LIVE/BACKTEST/third-book unsupported behavior remains honest.
7. Initial capital/AccountState/PaperAccount/economic math, original H1 cash retention, full accepted risk-filter custody and original public v1/v2 records remain unchanged except explicitly reviewed additive representation work.

Traceability: `.cache/p4-design/PLAN.md:1119,1121-1131,1333-1334,1774-1776`; `source-read-contract` v4; actual FeeRates/GatePolicy/evaluator/verifier locations above; M§10/25/38 and M§55/73. No chosen threshold, economic formula, LIVE authorization, source time remap, complete compiler, guard transition, recheck, lifecycle or durability acceptance is added.
