# Paper configuration custody: exact implementation API v3

CACHE-ONLY, UNADOPTED, NO SOURCE/TEST EDITS OR RUNS. This combines the preserved v2 proposal, root's subsequent compatibility/lookup/historical-effect dispositions, domain/memory draft c6cf4d79 and actual-native test strategy. It is not a claim, complete effective RiskConfiguration/P18 source, FeeSource, authenticated human/store history or ENTRY permission. Implementation begins only after maintenance evidence/publication and an exact claim commit/SYNC/root adoption.

## Exact finite path set and ownership

The named set is FIVE source paths: two new plus three existing. A sixth source must be explicitly named before expanding this claim; earlier arithmetic saying two new plus four existing did not name that fourth existing file.

* NEW `src/trader_domain/paper_config.py`: neutral records, enums, strict off-lock metadata/scalar copiers; sync_fix_audit candidate.
* NEW `src/trader/risk/paper_config.py`: owner/private registration and root-state records, heavy off-lock copies/preparation/final install/close; sync_fix_audit candidate (root integrates).
* EXISTING `src/trader/risk/memory_store.py`: fixed owner registry/lookup; root candidate.
* EXISTING `src/trader/risk/virtual_account.py`: required config child on `_OwnedVirtual`, explicit unregistered unavailable at genesis; root candidate.
* EXISTING `src/trader/admin/ctl/virtual_account.py`: actual native load/terminal/selected origins and factory integration; publication_review candidate.

Test scope is THREE paths: NEW `tests/unit/risk/test_paper_config_source.py`, NEW `tests/unit/ctl/test_paper_config_wiring.py`, and EXISTING `tests/unit/ctl/test_virtual_account_wiring.py` for only the minimal constructor-observation AND initialize-trigger instrumentation conversion to actual-call profiling, preserving all old assertions. This fixture change is explicitly claimed; do not weaken source guards. No platform stubs or invented case counts.

Preserve `_Root` seven fields, `_Book` five, `_PendingVirtual`, `VirtualGenesis`, `VirtualGenesisReceipt`, old structural Clock/ManualClock genesis semantics, existing full financial `_prepare`/CAS bytes and the accepted parser/economic/clock/market modules. risk imports only trader_domain within the project; native config/admin/adapters checks cannot move into trader.risk. No clock_service.py or existing domain virtual-account edit is required by this API.

## Canonical domain names and fields

All records frozen, slots, keyword-only, required fields. Tiny final records have NO `__post_init__`. Public validity never creates native producer association. Complete field/native-storage checks happen in explicit off-lock copiers before reconstruction.

Enums:

* `PaperConfigAvailability`: UNAVAILABLE, ACTIVE, CLOSED.
* `PaperConfigUnavailableReason`: NOT_BOUND, NOT_ACTIVATED, UNSUPPORTED_CLOCK, ATTEMPT_FAILED.
* `PaperConfigCloseReason`: SOURCE_CHANGED, SOURCE_LOST, RETIRED.
* `PaperConfigReloadStatus`: UNSUPPORTED only.

`PaperConfigRowOrigin`: key:str; key_class:Literal['H']; type_name:Literal['decimal']; value_json:str; version:int; ts_utc_ns:int; actor_kind:Literal['HUMAN','SYSTEM']; actor_role:None; actor_episode_id:None; rationale:str|None; evidence_refs:tuple[str,...]. Preserve original text/exponents/order; no historical JSON parse. Version>=1/time>=0 are existing row constraints. These actor labels are original metadata, not authenticated authorization.

`PaperConfigKeyOrigin`: key:Literal['paper.fee.maker_rate','paper.fee.taker_rate']; key_class:'H'; type_name:'decimal'; default_kind:'VALUE'; default_value:Decimal; registry_source:str; selected_version:int; source:Literal['REGISTRY_DEFAULT','CONFIG_ROW']; history:tuple[PaperConfigRowOrigin,...]; selected_history_index:int|None. History keeps original input order for this key. Default means version0/history()/indexNone. Selected row means versions1..n without gaps/duplicates and indexed row.version==selected_version==n. Preserve native finite [0,1] Decimals without quantization. Descriptors cannot authenticate Key.annotation/callbacks or a loader call; actual Key identities stay native-private.

`PaperFeeSelection`: book:RiskBook(PAPER/SIMULATION only); source_kind:Literal['PAPER_CONFIGURED_MODEL']; maker_rate:Decimal; taker_rate:Decimal; maker_origin:PaperConfigKeyOrigin; taker_origin:PaperConfigKeyOrigin. Distinct exact maker/taker keys. Missing one supplied row is LEGAL: actual registry default supplies that key. Both selected origins/values are required in the resulting record; missing a resulting counterpart is malformed.

`PaperConfigCoordinate`: book:RiskBook; revision:int; audit_head:str. Nonnegative native revision and existing lowercase SHA256 shape. It is a financial coordinate, not a source epoch.

`PaperConfigActivationPayload` fields, in order:

1. selection:PaperFeeSelection
2. genesis:VirtualGenesis
3. seed_origin:VirtualSeedOrigin
4. genesis_before:PaperConfigCoordinate
5. genesis_after:PaperConfigCoordinate
6. before:PaperConfigCoordinate
7. after:PaperConfigCoordinate
8. clock_source:VenueId
9. clock_snapshot:ClockOffsetSnapshot
10. preparation_read:ClockBracketRead
11. selected_sample_index:int
12. selected_offset_ns:int
13. reference_state:ClockOffsetState
14. reference_reasons:tuple[OffsetReason,...]
15. source_kind:Literal['PAPER_CONFIGURED_MODEL']
16. activation_time_basis:Literal['LOCAL_CONFIG_EFFECT']
17. exchange_rate_observed_at_utc_ns:None

The complete payload is built and detached TWO times off-lock, once private and once public. `before`/`after` may be equal because config publication does not change financial revision/head.

`PaperConfigFinalTime`: monotonic_before_ns:int; host_utc_ns:int; monotonic_after_ns:int; activation_utc_ns:int; uncertainty_before_ns:int; uncertainty_after_ns:int; corrected_ms:int; upper_uncertainty_ms:int; usable_membership_stable:bool. All are actual final native/scalar readings. Small generated constructor only, NO deep validator/copier or callback.

`PaperConfigActivation(payload:PaperConfigActivationPayload, final_time:PaperConfigFinalTime)` is a two-reference tiny shell, no deep constructor hook. Separate private/public final leaves and activation shells are created after final U from their predetached payloads. No mutable placeholder, re-stamped schedule, post-publication corrective copy or traverse of histories after U.

`PaperConfigClosure(book:RiskBook, reason:PaperConfigCloseReason, coordinate:PaperConfigCoordinate)` has NO invented time; closure does not read a clock.

`PaperConfigView`: book:RiskBook; availability:PaperConfigAvailability; activation:PaperConfigActivation|None; unavailable_reason:PaperConfigUnavailableReason|None; closure:PaperConfigClosure|None; current_coordinate:PaperConfigCoordinate. ACTIVE requires historical activation only; UNAVAILABLE requires explicit reason and no activation/closure; CLOSED requires closure and may retain a historical activation. The current coordinate is from the SAME captured root, not the old activation.

Pure L0 copier signatures:

```
copy_paper_config_row(original: PaperConfigRowOrigin) -> PaperConfigRowOrigin
copy_paper_config_key_origin(original: PaperConfigKeyOrigin) -> PaperConfigKeyOrigin
copy_paper_fee_selection(original: PaperFeeSelection) -> PaperFeeSelection
copy_paper_config_coordinate(original: PaperConfigCoordinate) -> PaperConfigCoordinate
copy_paper_config_final_time(original: PaperConfigFinalTime) -> PaperConfigFinalTime
```

Heavy `_copy_activation_payload`, `_copy_activation`, `_copy_view` are in NEW risk.paper_config and reuse existing strict clock-source copier plus L0 virtual genesis/config copiers. They never import native admin/config or add a duplicate clock-copy framework. All traversal/validation is OFFLOCK.

## Private application state and public operations

Private `_ConfigState` union:

* `_ConfigUnavailable(reason, registration)`: registration None only before actual native registration; no active rates/activation.
* `_ConfigActive(registration, activation, prepared_association)`: exact original immutable private references.
* `_ConfigClosed(registration, previous_active, closure)`: sticky; first closure and old activation retained forever in this world.

Extend `_OwnedVirtual(receipt, config)` with REQUIRED explicit config. The only existing constructor at risk/virtual_account.py247 supplies `_ConfigUnavailable(NOT_BOUND, None)`. Do not change `_PendingVirtual` or `_pristine` lineage. Financial prepare already carries book.virtual; all clock/market roots carry books. Do not rewrite those unrelated bodies.

Repository precreates one fixed `PaperConfigurationOwner` for each configured PAPER/SIMULATION pending book before publishing `_paper_configurations`. Constructor/reinit/second-bind rejection occurs before callbacks or mutation. `paper_configuration(book:RiskBook) -> PaperConfigurationOwner|None` captures root and returns its fixed owner only if actual `_OwnedVirtual` AND root-carried real native loader registration exist. Generic callerDTO pending/genesis, BACKTEST/LIVE and pre-genesis lookup return None. There is NO supported pre-genesis close: no positive/registered config source exists then.

Owner API:

```
capture() -> PaperConfigView
close(reason: PaperConfigCloseReason) -> PaperConfigView
reload(*args: object, **kwargs: object) -> PaperConfigReloadStatus
_activate_initial_native() -> PaperConfigInitialResult
```

reload always returns UNSUPPORTED before inspecting objects or running collaborators. No reactivation, repair, refresh or partial Settings application. close uses latest root, retains actual latest financial/clock/market children, never stale-drops. Returning a copied view happens after closure; failure of that copy cannot reopen it.

NEW application result types:

* `PaperConfigInitialStatus`: INSTALLED, ORIGINAL_DUPLICATE, STALE, UNAVAILABLE, CLOSED.
* `PaperConfigInitialResult(status, activation:PaperConfigActivation|None, current_coordinate:PaperConfigCoordinate, unavailable_reason:PaperConfigUnavailableReason|None)`; required fields, small constructor. ORIGINAL_DUPLICATE is historical recovery ONLY and carries no active-availability claim.
* `PaperConfigurationUnavailable(RiskStoreError)` for native exact-SystemClock configuration failure. Error diagnostics name stage/status, never config text/values/secrets.

Internal source/preparation names:

* `_NativePaperConfigLoad`: risk-private binding record carrying opaque actual producer/invocation/terminal/loader-return identities, owner-detached selection, and a held native `validate()` operation. It is not public source authorization. Only fixed actual native factory registration constructs/passes it. Native validation callbacks run OFFLOCK, never after final U.
* `_register_native(load)` is owner-private. It checks actual source/terminal/genesis lineage off-lock, stages UNAVAILABLE with root-carried registration, and uses whole predecessor CAS. Owner lookup cannot rely on a mutable registration bool alone. Binding is one-shot; failed/stale binding is retired and cannot mint public source authority.
* `_prepare_config_activation(owner:PaperConfigurationOwner) -> _PreparedConfigActivation` captures its base INSIDE this helper. Tests can wrap this non-authority preparation boundary after genuine genesis/registration, or copies after capture, to publish real competing roots. It is not a source/value/clock provider callback.

The exact private bridge shape is:

```python
@dataclass(frozen=True, slots=True, kw_only=True)
class _NativePaperConfigLoad:
    composition: _NativeCompositionSeal
    producer: object
    invocation: object
    terminal: object
    loader_result: object
    genesis: object  # actual private _OwnedVirtual.receipt pointer
    selection: PaperFeeSelection
    clock: Clock
    validate: Callable[[], None]  # OFFLOCK only
    identity_links: tuple[_NativeIdentityLink, ...]
    identity_storages: tuple[_NativeStorage, ...]
```

There are no public success getters or donated completion records. These private bridge records are constructed only by the fixed native factory after its actual private producer invocation completed; they are not a public API authorizing arbitrary DTOs. Native private invocation membership and held original functions establish the source association during `validate()`.

Retain exact source/terminal/function identities once. After ALL validation, graph/return copies and candidate allocations, invoke actual native validation and compare held identities immediately before lock. Ended/substituted/consumed/new value-equal terminal cannot activate. Failure/stale/cancel consumes/retires the initial attempt; no implicit retry/rebase/recollection. Installed original recovery is resolved before novel terminal/function/clock checks, including after later close.

## One exact immutable native composition

There is no mutable global registry, global statement or bare import-time registration call. Risk supplies a frozen, slots, keyword-only _NativeCompositionSeal record containing the original producer_type, validate FunctionType and builtin dictionary descriptor. A stateless _make_native_composition function checks the canonical loaded admin module namespace/class/function-globals association and returns only this immutable metadata. The actual native module assigns its sole _NATIVE_COMPOSITION constant after the producer class definition and before local identity tables. The assignment creates immutable composition metadata and does not mutate another module. No risk-to-admin import is introduced.

_NativePaperConfigLoad has required composition: _NativeCompositionSeal. The actual producer internally supplies the original canonical constant, and its held original validator requires that exact identity. A value-equal replacement seal cannot donate authority. Risk validates the exact native seal class, original canonical module constant identity and exact producer/held MethodType association OFFLOCK; it invokes only the seal's held original function (producer, load). The actual producer must retain the exact _binding record it internally created after its actual owned load/bundle/probe/genesis. The risk final cutset uses retained builtin storage and identity tables only, with the producer original dictionary _binding entry IS this load. The original native module constant is held in those links so a later substitution is rejected before final observation. Canonical module lookup, heavy checks and original native validator callbacks remain OFFLOCK. Pin the immutable record's class/constructor/slot identities along with existing tiny owned classes.

No reset/rebind API or alternate producer exists. Shape-valid loads, generic classes/lambdas, copied seals/terminals, donated Settings and dataclasses.replace clones cannot authorize publication. Arbitrary hierarchy/metaclass/process-memory rewriting remains outside this finite trusted-composition model.

A private frozen _NativeBinding is captured OFFLOCK from the checked original load BEFORE any subsequent collaborator/copy. It independently retains every required load field by identity, the original composition producer/function/builtin descriptor, and detached native tuples of every original link/storage row and its field references. The owner and _PreparedAssociation retain that SAME binding. Native validation invokes only its held original function. Final _binding_current compares the current load/composition/row fields to those originals, then checks only the independently held original native descriptor/storage/link tuples; it never trusts a replaced or shortened load table. The final actual clock primitive receives binding.clock. Pin this private snapshot class/constructors/slots/helper bindings before callbacks. The private binding is not lent through the public activation/result. Explicit native negative controls cover cloned composition and module constant, replaced/shortened cutset tables plus a class descriptor substitution. Arbitrary rewriting of private guard storage/process memory remains outside this finite model.

## Actual native factory order and compatibility

`build_virtual_account_runtime` keeps its original parameter signature and original strict copy/build_settings/seed/bundle/probe/genesis order. It creates `_NativePaperConfiguration(bootstrap, rows, book)` BEFORE original copies/load. That original constructor itself calls retained original strict bootstrap/row copier functions and retained original build_settings exactly once, stores the genuine result/rows/selection, and accepts NO Settings or completion DTO. The same invocation owns `_build_bundle(transport, clock, budgets)`: it selects seed capital from the SAME actual loader result, constructs and retains its own bundle, and accepts NO external bundle. Its original materialization operation probes and initializes only that held bundle, records its actual private owned genesis receipt internally, then mints its one-shot completed terminal. No donated bundle/genesis/receipt or merely private marker can substitute for that operation. Exact native Producer/Graph constructors reject reinitialization before copies/load/graph callbacks; only the original concrete private classes are accepted. Historical row metadata is checked by the real loader for all supplied rows; only selected latest JSON is parsed. Invalid unrelated supplied rows still abort whole-loader validation. No HUMAN label authentication is inferred.

After genuine probe and owned genesis, native factory binds that exact actual producer/load terminal to the actual repository/owned genesis identity and registers one config owner. No config authority or public lookup exists before this point. The fixed native `_validate` checks the original loader/copy/selection functions, completed invocation membership, exact retained Settings/rows/selected values/origins and actual bundle/provider chain below. No ConfigRow/Settings/activation DTO can donate a success terminal.

Keep the original three required `VirtualAccountRuntime` fields and constructor behavior. Add only properties:

```
@property
def configuration(self) -> PaperConfigurationOwner | None: ...
@property
def configuration_view(self) -> PaperConfigView | None: ...
```

`configuration` resolves `clock_bundle.repository.paper_configuration(genesis.book)`. `configuration_view` returns that owner.capture(), or None if no native registered owner exists. A caller-created old three-field Runtime never creates source authority. The actual native factory must ensure registration before returning.

Existing normal structural Clock/ManualClock genesis remains successful; native registration returns a genuine owner whose config view is UNAVAILABLE/UNSUPPORTED_CLOCK, activation None. This source compatibility does not turn that structural clock into positive config authority.

For exact original concrete SystemClock, `_activate_initial_native` must return INSTALLED or exact ORIGINAL_DUPLICATE. Otherwise the factory raises PaperConfigurationUnavailable and never returns a falsely ready config runtime. Genuine preceding clock/genesis effects and borrowed transport/clock/budget ownership are NOT fictitiously rolled back. Unexpected registration failure is explicit; it is not a positive default or returned ready source. Native invocation terminal is ended in finally; historical installed recovery does not need that terminal to remain active forever.

## Required exact native clock/provider identity table

These are finite existing graph/function associations captured before actual probe, checked after it/genesis, at registration and after all activation preparation callbacks. They are native-source checks in admin only; risk receives opaque retained references and fixed scalar clock operands. A matching SystemClock type/VenueId/snapshot alone is insufficient.

* Exact original BinanceClockBundle type/ready object; its `_repository`, `_clock`, `_service`, `_reader`, `_metered`, `_market`, `_raw_client`, `_cell`, `_handler`, `_settings`, `_transport`, `_budgets` are the original objects.
* Repository's one exact OwnedClockController is bundle repository.clock_source(); controller `_repository` is that repository; `_clock` is SAME original clock; `_source` BINANCE; `_time_source` is service `_provider`; `_prober` is original exact ClockOffsetEstimator with original same clock/policy. Current root's actual `_OwnedClock`/snapshot are captured privately for the attempt.
* Exact `_BinanceClockService`: `_owner` same controller; `_provider` same provider; `_reader` same bundle reader; `_settings`/`_transport`/`_client`/`_clock_refused` same native objects. Retain original bound `refresh_once`, owner `probe_once`, estimator `probe_once_async`, and native provider `server_time_ms/begin/activate/end` function objects; class AND instance replacement is refused.
* Exact `_Provider`: `_owner` same controller; `_sync` original exact RestTimeSource; its `_rest` is bundle's original MeteredRest. MeteredRest `_inner` original market; `_clock` same clock; `_window` original bundle RTT window. Retain original RestTimeSource.server_time_ms, MeteredRest.fetch_server_time, BinanceMarketClient.fetch_server_time/_get and ReadClient.get functions plus actual held objects.
* Exact `_OwnedExchangeTime`: `_owner` same controller and `_clock` same clock. Exact invalidation cell `_owner` same controller; bundle `_handler` is its actual original bound invalidate function. Original unsigned ReadClient has original settings/transport/budgets/handler, no signer; use original require_clock_binding OFFLOCK if needed, never as replacement for the provider checks. The actual budget objects remain identical; no new meter/read is added.
* Native SystemClock branch: SAME original exact SystemClock instance held by bundle/controller/prober/metered/reader; original SystemClock.read_bracket function is retained and directly invoked. Reject class/instance substitution; no structural fallback. Existing three-scalar ClockBracketRead hook is the fixed native bounded implementation, not a new deep DTO validator. Hold/recheck relevant original primitive/checker/class constructors before final lock, rather than dispatching request-controlled objects there.

### Fixed final identity cutset

OFFLOCK native validation alone is insufficient because a callback/copy could replace an instance dictionary or class function afterward. Native side therefore prepares a literal finite cutset using risk-private records:

```python
_NativeIdentityLink(storage: dict[str, object] | MappingProxyType[str, object],
                    name: str, expected: object)
_NativeStorage(owner: object, kind: type, descriptor: object,
               storage: dict[str, object])
```

For each held dictionary-backed instance, native retains its original actual type, the original built-in `__dict__` getsetdescriptor, and the original storage dict. Under the lock, risk checks `type(owner) is kind` and calls only the retained built-in descriptor `__get__(owner, kind)` to require that the storage is still that original dictionary. It does not evaluate `owner.__dict__` or invoke a dynamic user descriptor. Each fixed field/method link is then a native dictionary/mappingproxy lookup requiring identity with the held expected object. Native class `__dict__` mappingproxies and original module-global dictionaries supply function/global links. A private risk sentinel represents required ABSENT instance method shadows; dictionary absence is checked with that same held sentinel. Risk validates exact row/table/storage/native-string types and the finite expected shape OFFLOCK. No arbitrary iterable, callback, model validator or user equality is invoked in the final cutset check.

The literal table additionally pins every retained instance field class mappingproxy entry to original absence/descriptor, preventing an injected data descriptor from shadowing unchanged raw storage. Pin original native __getattribute__/__getattr__/__setattr__/__delattr__/__new__ dispatch. For maker/taker Key objects, retain actual original name/class/annotation/type/default/source/check/flag field identities plus DefaultSpec kind/value identities at module import, then recheck before load and after callbacks. Do not stringify annotations as authority. Key/DefaultSpec and ClockBracketRead constructors and slot descriptors are original identities. Arbitrary __bases__, metaclass and hierarchy rewriting is explicitly OUTSIDE this finite model.

The literal table binds the whole graph listed above, including all original bound method `__self__`/`__func__` associations, native class implementations and absence of instance method shadows. It also binds the original SystemClock class/read_bracket function, its original module globals `time` and `ClockBracketRead`, native `time.time_ns` and `time.monotonic_ns`, and original bounded ClockBracketRead constructor/init/post_init. Existing clock-plan checker and its operative helper/global identities are held as well; the final checker is the original function, not dynamically dispatched. Perform this bounded check after all OFFLOCK validation/copies and again under the publication lock immediately before the final primitive. Only a fixed table of native storages is traversed there. No actual provider method, loader, projector or observer is called under lock.

All provider checks inspect/call only fixed native validation OFFLOCK and perform no new HTTP/clock measurement. This is finite trusted in-process lineage, not arbitrary process-reflection defense or cryptographic exchange proof. Current post-install callbacks are not required forever: historical activation remains historical.

## Preparation, signing guard and final tiny-shell install

Off-lock helper captures actual root/book/owned virtual/genesis/registration/clock snapshot. Strictly detach snapshot; take one actual preparation M0/U/M1 through held native SystemClock primitive; call snapshot.project_bracket and require actual selected index, stable full reason branch, both reference before/after usable_for_signing. Compile existing clock plan with `ClockDependency.SELECTED_BRANCH`, because this consumer uses selected correction/health, not membership count. Keep membership result as evidence only. Compile/match alone can accept a stable non-signing component.

Off-lock build two full payloads, selection/history/model copies, bounded slot references, status metadata and held native associations. Final native validator runs AFTER these copies/allocations. No unbounded work remains after final observation.

The owner reserves exactly one private initial-attempt token under the same publication lock. Installed-original recovery is resolved first even after CLOSED, then CLOSED wins. An active token causes another call to return UNAVAILABLE/NOT_ACTIVATED with zero source/function/clock reads and without retiring the winner. `_attempted` is one-shot; the winning token alone performs OFFLOCK preparation. The final CAS requires the same active token in addition to all root/source identities. Finally retires only its own matching token. Failed/stale/cancelled novel attempts do not retry or rebase. Their retirement may publish a control-only ATTEMPT_FAILED child against the latest root if the same registration is still UNAVAILABLE; it preserves latest financial/clock/market siblings and never overwrites ACTIVE or CLOSED. Capture reason always comes solely from the captured root, never from a mutable flag. Native factory finally ends only its own exact invocation.

Under SAME `_publication`: exact installed duplicate first; CLOSED wins without reopening; actual whole-root/book/owned genesis/registration/source snapshot identities next. Changed root is STALE; never merge/rebase a positive old candidate. Directly call held original SystemClock.read_bracket and held original `check_clock_plan`. No estimator/projector/model/provider/codec/copy callback under lock.

Actual ClockMatch tuple is `(T, uncertaintyM0_ns, uncertaintyM1_ns, floorT_ms, ceilUpper_ms, membership_stable)`. Independently require the prebound original source/slot/health association and signing truth. Compare EXACT `match[2] < actual_policy.max_uncertainty_ms * NS_PER_MS`. Equality rejects; cap-1ns remains usable even if ceilUpper_ms equals cap_ms. NEVER substitute a rounded-ms comparison. T is final actual U plus the exact selected offset. Stable signing-usable NO_TRADE is custody-only, not entry/signing-current permission.

The owner captures original tiny constructor/helper bindings before supplied callbacks. Pin exact __init__/__new__/__post_init__ identity or absence, field slot descriptors and dispatch for Root/Book/OwnedVirtual, private state/result shells and final domain records; also pin actual CompiledClockPlan/operand/sample-scalar class slots used by the original checker. Recheck after all copies/native validation and under lock before U. Holding a class object alone does not pin a replaced constructor or descriptor. `_prepare_config_activation(owner)` captures base INSIDE the helper after token reservation; only its actual privately retained frame can publish, never a donated equivalent.

After U only two tiny final-time leaves, two two-reference activation shells, tiny result, `_ConfigActive`, `_OwnedVirtual` retaining original genesis receipt, `_Book` retaining its four financial references, a native map shell of at most FOUR RiskBook slots and `_Root` retaining all six unrelated fields may be formed. They have no deep __post_init__, model validation, source callback or history/candidate-map traversal. No mutable placeholder or after-swap deep return copy. Any pre-swap exception publishes no activation; a lost response after the one swap leaves original activation recoverable.

## Historical post-install state and closure

Activation clock/source/health references prove a PAST LOCAL_CONFIG_EFFECT. ACTIVE persists across later genuine clock probe/invalidation, market and financial root publications retaining config child. Do not require that selected slot to stay current forever or close an initial-only model on routine clock refresh. Capture uses current root financial coordinates and the unchanged old activation, with zero time/loader/network reads. This makes no current corrected-clock, fee-tier, freshness or ENTRY claim.

Only actual registered owner close transitions config to CLOSED; latest-root shells preserve all other current children. Before initial activation (but AFTER genesis+registration) close retains no activation and permanently prevents it. After activation close retains old historical activation. Exact installed duplicate after close returns ORIGINAL_DUPLICATE plus the old receipt ONLY, never an ACTIVE view or root write. Capture remains CLOSED; every reload remains UNSUPPORTED.

Executable FeeSource bridge stays CLOSED throughout: no FeeRates construction/as_of reinterpretation, fee age threshold, timestamp renewal, None-unlimited policy or kernel change. Config custody is not one of the missing18P/current whole RiskConfiguration producers merely because real build_settings ran. Full quality UTC, effective limits/method/guard/lifecycle/prelude/compiler/mandatory ENTRY/recheck/durability remain unfinished.

## Minimal actual validation contract

Use pinned peer test strategy with these exact corrections: mixed default/row input is valid; generic pending/genesis lookupNone; only actual registered native structural owner is UNAVAILABLE; exact SystemClock failure raises. Native test transport records requests and returns serverTime from actual SystemClock, never calls ManualClock.advance or patches a positive clock. Preparation seam wraps the genuine owner without donating completion. Test real source/function substitutions after transport/copies, genuine competing clock/financial/config roots, sticky close, no-read duplicate/capture/reload and ACTIVE persistence after later clock loss. Exact positive ABA requires a real supported value reversal; record debt instead of fabricating Root/sample authority.

Independent signing-negative after healthy actual genesis is EXPLICIT INTEGRATION COVERAGE DEBT for this finite slice. ReadClient supports one event loop; second-loop/thread reprobe is unsupported, and no production no-op async wrapper is added solely to test this. Reuse existing compiler controls, independently review before/after usable_for_signing and exact final nanosecond cap, and retain honest weaker initial bad-probe native control. Later real async collection/integration must prove same-loop high-uncertainty ClockMatch plus independent signing rejection. Factory and post-install refresh controls use ONE asyncio.run scenario. A separate actual signing-usable offset-alarm case proves custody-only NO_TRADE. Source12+new finite dependencies remain pinned. Tests/gates run only on claimed/frozen actual implementation; no runtime counts or acceptance are predicted by this API.

V5 repair evidence (V4 immutable composition plus independently retained original binding cutset): actual architecture first RED preserved in paper-config-hygiene-first-result.json and raw stdout/XML. V3 API/adoption and all source preimages remain historical. V4 changes only immutable composition/provenance metadata within the same claimed5source/3test paths; no product limit, ledger or assertion relaxation. Actual finite runtime results remain pending.
