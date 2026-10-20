# Paper configuration custody: exact domain and memory proposal

Status: CACHE ONLY, unadopted, no product imports/edits/tests. Refines proposal v2; the root must independently adopt and claim before implementation. This is initial custody only: executable FeeSource stays unavailable, reload/reopen unsupported, and no ENTRY acceptance follows.

## Actual construction cut set and root decision

Keep `_Root(head, books, receipts, contexts, records, clock, market)` at seven fields and `_Book(revision, states, ledger, cash_holds, virtual)` at five. Existing `_Book`, `_Root` and `_OwnedVirtual` are frozen slot dataclasses with no `__post_init__`; their small direct construction is the pattern to reuse.

The ONLY existing `_OwnedVirtual` constructor is virtual_account.py:247. Add a REQUIRED `config: _ConfigState` field there and explicitly supply unregistered UNAVAILABLE. Do not add a default that silently supplies missing state. Do not change `_PendingVirtual`, VirtualGenesis, VirtualGenesisReceipt or old genesis economics.

Existing preservation sites require source review, not behavioral rewrites:

* memory_store.py:1125 financial `_candidate` already forwards `book.virtual` unchanged. Preserve its source bytes and final financial CAS block.
* memory_store.py:1188/1213 clock probe/invalidation forward the original/latest `.books` reference.
* market_source.py:329/415/476 bind/close/publish forward original/latest `.books` reference.
* virtual_account.py:248/251 genesis constructs its one book/root with the new explicit unavailable child.

Repository constructor precreates exactly one private owner for each configured PAPER/SIMULATION virtual book, before publishing its fixed registry. Its public `paper_configuration(book)` captures one root under the existing lock and returns the owner ONLY when the book has its actual `_OwnedVirtual` AND a genuine native loader registration carried by that root child. Pending/genesis-only/generic caller construction returns None. BACKTEST/LIVE have no native config authority here. No public operation can register caller DTOs.

Root disposition: supported close starts AFTER actual genesis and native loader registration, including the interval before initial config activation. No pre-genesis config authority exists to close. Structural/ManualClock native factory success preserves its old genesis and returns explicit unsupported-clock configuration unavailability. An exact-SystemClock activation failure raises PaperConfigurationUnavailable after preserving actual previous probe/genesis effects and borrowed resource ownership.

## Proposed detached L0 values

Use NEW trader_domain.paper_config only; it must not import trader.config, trader.risk or an I/O provider. All fields below are required. New frozen slot records have exact native field types; no string/enum, bool/int, tuple/list or Decimal/float coercion. Existing native configuration enums are converted to neutral literals only AFTER exact producer-side type/storage checks.

`PaperConfigRowOrigin`: `key: str`, `key_class: Literal['H']`, `type_name: Literal['decimal']`, `value_json: str`, `version: int`, `ts_utc_ns: int`, `actor_kind: Literal['HUMAN','SYSTEM']`, `actor_role: None`, `actor_episode_id: None`, `rationale: str | None`, `evidence_refs: tuple[str,...]`. Require exact key of the enclosing origin; version >=1; timestamp >=0; exact nonempty evidence-reference strings. Preserve rationale and value_json literally, including whitespace and future-looking timestamps accepted by the real loader. Never parse historical value_json in this layer.

`PaperConfigKeyOrigin`: `key: Literal['paper.fee.maker_rate','paper.fee.taker_rate']`, `key_class: Literal['H']`, `type_name: Literal['decimal']`, `default_kind: Literal['VALUE']`, `default_value: Decimal`, `registry_source: str`, `selected_version: int`, `source: Literal['REGISTRY_DEFAULT','CONFIG_ROW']`, `history: tuple[PaperConfigRowOrigin,...]`, `selected_history_index: int | None`. History retains original supplied order for this key. Default requires version0/history()/indexNone. Row origin requires versions exactly1..n when sorted, no duplicates/gaps, selected_version=n and the indexed original row's matching version. Rates/default values are exact finite native Decimal in [0,1]. Preserve Decimal tuple/exponent; do not quantize. Public source strings/type descriptors are inspection metadata, not authentication of Key.annotation or a loader call. Actual Key/annotation/loader-return identities remain private.

`PaperFeeSelection`: `book: RiskBook`, `source_kind: Literal['PAPER_CONFIGURED_MODEL']`, `maker_rate: Decimal`, `taker_rate: Decimal`, `maker_origin: PaperConfigKeyOrigin`, `taker_origin: PaperConfigKeyOrigin`. Book is exact PAPER/SIMULATION. Maker/taker origins must use their distinct literal keys; values are exactly the actual loader-selected native Decimals, not inferred from each other. Neutral schema validity never establishes actual loader association.

`PaperConfigCoordinate`: `book: RiskBook`, `revision: int`, `audit_head: str`. Require exact book, native nonnegative revision and existing exact lowercase SHA256 shape. It is an inspection projection of actual AdmissionStamp, not a source epoch. Source-only before/after coordinates may be equal.

`PaperConfigActivationPayload` is heavyweight, prepared entirely off-lock: detached selection; detached original VirtualGenesis and VirtualSeedOrigin; original genesis creation coordinates; activation before/after financial coordinates (equal for this source-only publication); actual VenueId clock source; detached ClockOffsetSnapshot; actual preparation ClockBracketRead; original selected index/offset; reference ClockOffsetState and exact ordered OffsetReason tuple; explicit source/time basis literals and exchange_rate_observed_at_utc_ns=None. Also retain the actual compiled plan privately, not as donated public authority. No public payload claims exchange fees or ready RiskConfiguration.

`PaperConfigFinalTime` is a TINY pinned pure-data record: `monotonic_before_ns: int`, `host_utc_ns: int`, `monotonic_after_ns: int`, `activation_utc_ns: int`, `uncertainty_before_ns: int`, `uncertainty_after_ns: int`, `corrected_ms: int`, `upper_uncertainty_ms: int`, `usable_membership_stable: bool`. These are actual final observations/scalar results, not prefilled placeholders. Its constructor has NO traversal, model validation, copying, callback, projection or I/O. Fixed scalar checks may be made by the pinned publication function before construction; the off-lock strict copier checks complete relations against owned originals.

`PaperConfigActivation(payload: PaperConfigActivationPayload, final_time: PaperConfigFinalTime)` is another pinned tiny record with NO deep `__post_init__`. Both references must already belong to the owner-built candidate. A public constructor cannot mint lineage. Deep validation and detached reconstruction of an outward supplied activation happen only in pure explicit copier calls OFF-LOCK.

`PaperConfigView` has five fields: book; exact availability UNAVAILABLE/ACTIVE/CLOSED; activation or None (selection is inside its payload); unavailable_reason or None; closure or None. ACTIVE requires the retained activation and neither unavailable reason nor closure; CLOSED may retain the activation as history and requires closure; UNAVAILABLE has neither activation nor closure and requires an explicit reason. A `PaperConfigClosure` contains book, fixed reason enum SOURCE_CHANGED/SOURCE_LOST/RETIRED, and the actual predecessor financial coordinate. It has NO invented UTC timestamp: close does not read a clock. The private closure node/root association supplies identity. View copies cannot clear or reopen it.

Provide explicit pure copiers for row/origin/selection/payload/activation/view. Before constructing replacements, require exact record class, every required original field, native scalar/container/enum types and complete allowed storage. Reject missing/extra fields, subclasses and mutated graphs; never repair erased fields with defaults. Pydantic originals use existing exact storage checks in the native adapter; L0 does not receive those config objects. All history/container/model graph traversal occurs off-lock. Public and private payload graphs and final leaves must be distinct to resist outward alias mutation.

## Private root state and owner operations

`_ConfigUnavailable(reason, registration)` has explicit reason NOT_BOUND/NOT_ACTIVATED/UNSUPPORTED_CLOCK/ATTEMPT_FAILED and registration None ONLY before genuine native registration. `_ConfigActive(registration, activation, prepared_association)` and `_ConfigClosed(registration, previous_active, closure)` retain exact original identities. Required registration and private predecessor references cannot be manufactured by a public view/hash/coordinate. Closed never transitions to active/unavailable. Retaining the exact previous activation also preserves original timestamp on historical duplicate.

`PaperConfigurationOwner(repository, book)` is repository-construction-only; reject standalone/reinitialization/different registry owner before callbacks. It has:

* `capture() -> PaperConfigView`: capture root pointer under same lock, detach historical state outside, no clock/loader/file/registry/network work.
* private native registration after actual loader+genesis: one real held invocation/terminal, exact completed Settings identity and copied input association, bound to exact actual `_OwnedVirtual`/receipt/book and one genuine whole-root predecessor. New UNAVAILABLE registration is a source-only root publication; no second root/lock or financial revision change. Public lookup depends on root-carried registration, not a mutable owner flag alone.
* private `_activate_initial_native()`: no caller DTO/time/generation/callback argument. One actual terminal/attempt. INSTALLED, ORIGINAL_DUPLICATE, CLOSED, STALE or UNAVAILABLE. Failed/stale/cancelled attempts retire their terminal, with no recollection/rebase/retry/new activation.
* `close(reason) -> PaperConfigView`: validate fixed native enum before lock; replace config on LATEST real registered/owned book under lock, preserving all other latest children. First closure retains any activation and never stale-drops. Repeated close stays closed; original activation and first closure reason are not rewritten. Return copies happen after publication; a fallible return copy cannot reopen the source.
* `reload(...) -> UNSUPPORTED`: return before inspecting supplied objects or invoking any collaborator. No reopen/new terminal/partial Settings application.

An exact installed invocation retry is resolved before novel source/root/time validation and returns only its historical original receipt. If currently CLOSED it must not return a currently-active view or install anything. A fresh capture still reports CLOSED. A new load invocation/value-equal projection is a prohibited second activation.

## No-callback publication and bounded shells

Off-lock capture the exact base `_Root`, `_Book`, `_OwnedVirtual`, original genesis receipt and `_OwnedClock`/snapshot. Retain original identities privately, not only copies. Compile from a strict snapshot copy and a real preparation bracket. Make two independent full payload copies, all origin/history maps, fixed book-slot references and positive/stale result metadata before the lock. Recheck actual load/terminal/function/class identities after every copy/allocation before lock acquisition. No positive state is published here.

Under same `_publication`, resolve original duplicate/closure first; compare whole root identity, book/virtual/registration and held load/terminal/source/snapshot/primitive identities. An intervening genuine publication, including same-value ABA, is stale. Never rebase a positive prepared graph onto a newer root.

Call the pinned SystemClock.read_bracket implementation directly on the exact SAME actual owned SystemClock instance; never dispatch a structural clock or substitute instance/class method. Retain/check original relevant primitive identities and fail substitution. Exact SystemClock supplies actual native M0/U/M1; no fabricated reading or clock-provider callback is an acceptable native positive. Existing negative instrumentation may only force failure.

Reference before/after signing usability must be checked independently off-lock. compile_clock_plan/check_clock_plan can match a non-signing component. At final match require final upper uncertainty STRICTLY LESS than selected actual policy max_uncertainty_ms*NS_PER_MS; equality rejects under the existing signing rule. Require the same bound source/slot/health component. A signing-usable stable NO_TRADE alarm remains custody-only. Use ClockDependency.SELECTED_BRANCH: this consumer uses selected correction/health, not the set-count; retain membership result as evidence, never imply unconsumed membership stability.

T is exactly final U+original selected offset. Store the actual corrected/scalar results, including unchanged raw observations. No anchored elapsed-time substitution, fee observation timestamp or fee-age threshold is added.

After final U, allocate ONLY separate tiny owner/public final scalar leaves and activation/result shells, one `_ConfigActive`, one `_OwnedVirtual` preserving the original receipt, one `_Book` preserving its four financial references, one native bounded book-map shell and one `_Root` preserving the six unchanged root fields. RiskBook has FOUR members, not three: BACKTEST/SIMULATION/PAPER/LIVE. Build at most four known slots from validated native enum keys; no user Mapping traversal/dict subclass/provider or unbounded ledger/record/history copy occurs underlock. Never prebuild a mutable placeholder and fill it later. Direct pinned dataclass constructors with no __post_init__ mirror the existing root shell pattern. Any pre-swap exception leaves the old state; after one pointer swap a lost response still leaves the original activation recoverable.

Close uses the analogous latest-root direct shells and the at-most-four-entry native map. No clock, timestamp, full copier or codec runs there. If allocation fails it cannot falsely report a successful closure; retaining old state is explicit failure, not stale-dropping success. A returned copy/mirror failure after successful swap keeps closure effective.

## Limits and unresolved implementation obligations

This is trusted in-process native composition, not arbitrary malicious-process-memory defense or exchange/database author authentication. The public ConfigRow inputs are legitimate supplied loader inputs, but HUMAN/SYSTEM actor labels remain preserved metadata, not authenticated author/store history. The actual invocation establishes LOCAL CONFIGURED MODEL CUSTODY only; it does not establish P18, complete effective RiskConfiguration, current ENTRY authority or an authenticated human source. Do not claim the SystemClock instance alone authenticates the original offset producer or that raw readings are simultaneous. Current source/probe binding and actual native invocation are separately required.

The exact native registration/load terminal implementation is the companion application proposal's responsibility; a generic private object() or a registration bool alone cannot replace actual completed loader lineage. Public root/financial hashes are not sufficient. No config source is port-visible until real registration and owned genesis are both root-bound.

FeeRates/FeeSource bridge remains CLOSED, with no as_of reinterpretation, refreshed timestamp, missing-age bypass, kernel change or fee policy. Complete limits/method/guard/lifecycle/compiler/recheck/ENTRY/durable integration remain unfinished. No claim, source edit, test run or gate acceptance is made by this cache proposal.
