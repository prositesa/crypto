# Paper fee configuration custody — proposal v2

Status: CACHE-ONLY, UNADOPTED DESIGN. This preserves proposal v1 and its pins. Root may claim an implementation only after the current sync/gate work and its verification debt are recorded. No source/test edit, product call, test run, fee-age policy, executable FeeSource, complete RiskConfiguration or ENTRY acceptance is authorized by this document.

## Closed finite scope

One initial native activation, historical capture and irreversible sticky close for the two actual configured model values `paper.fee.maker_rate` and `paper.fee.taker_rate`, for an existing native PAPER or SIMULATION genesis on the SAME Root7. `reload` is explicitly UNSUPPORTED. There is no repair/reopen, second activation, refresh, subset Settings application or new bootstrap/resource binding in this slice.

Both rates remain PAPER_CONFIGURED_MODEL values. Their exchange observation time stays unavailable. Existing capital, AccountState/PaperAccount economics, SYNTHETIC_PAPER bracket semantics, risk-limit/method/guard policy, port signatures and public v1/v2 decision bytes remain unchanged. This useful custody slice does not waive any missing ENTRY dependency.

## Exact proposed source and test paths

Five source files, two new:

1. NEW `src/trader_domain/paper_config.py`: detached exact typed selection/origin/activation/view records and pure strict copiers. L0 imports no configuration, application, clock reader or I/O provider.
2. NEW `src/trader/risk/paper_config.py`: private unavailable/active/closed state, fixed owner, private native-load/activation bookkeeping, off-lock preparation and bounded SAME-lock final install/close.
3. EXISTING `src/trader/risk/virtual_account.py`: explicitly carry configuration state in `_OwnedVirtual` without changing `VirtualGenesis` or `VirtualGenesisReceipt`; initial genesis sets it explicitly unavailable. Historical account/genesis capture ignores that additive private child and keeps old results unchanged.
4. EXISTING `src/trader/risk/memory_store.py`: construct one fixed configuration owner per existing configured virtual book, expose historical owner lookup, retain virtual/config children in every existing book install. `_Root` stays its exact seven fields. No second lock/root or alternate financial commit.
5. EXISTING `src/trader/admin/ctl/virtual_account.py`: retain one genuine original `build_settings` invocation and the complete originals needed for its two-key projection, bind its fixed private producer/terminal to the newly constructed SAME repository/book/genesis, and invoke initial config activation after existing genesis succeeds. Extend the returned native runtime with its explicit config owner/view/status. Existing structural-Clock genesis success remains success even when the new config source is unavailable.

Two proposed new focused test modules:

* `tests/unit/risk/test_paper_config_source.py`: pure graph/copy, generic owner unavailability, historical capture, sticky close and no-reopen controls, safe on Windows and Linux.
* `tests/unit/ctl/test_paper_config_wiring.py`: actual native factory/loader/genesis/SystemClock path and real configured transport fixtures. The existing native factory transitively imports Linux `fcntl`; this module is Linux-only in the explicit focused runner, following existing virtual-account wiring evidence. Do not fabricate Windows native positive coverage or add an unexplained skip. Common tests still run on both OS; the authoritative Linux gate runs the real native module.

`config/settings.py`, `config/rows.py`, `config/keys.py`, clock/clock_plan, financial kernels, current market/risk filters and accepted old tests are reuse-only frozen inputs. A new finding requiring their change expands scope and needs a fresh explicit claim before edits.

## Original selection and permitted historical rows

The actual native producer uses the existing strict bootstrap/row copies, then the captured original `build_settings` function once. It validates the entire supplied configuration, not only two convenient rows. A separate caller Settings/fee DTO/selector/hash is never positive source authority.

`PaperFeeSelection` has required fields: exact PAPER/SIMULATION book; literal PAPER_CONFIGURED_MODEL source kind; native finite Decimal maker/taker rates within the existing inclusive [0,1] registry constraints; exact two selected origins. Neither field is optional or defaulted. Keep names distinct; do not infer one rate from the other.

Each `SelectedConfigOrigin` retains the exact key, registry class/type/default descriptor, selected version, source REGISTRY_DEFAULT or CONFIG_ROW, and complete original supplied row history for that key. Original rows retain every key/class/type/value_json/version/ts_utc_ns/actor/rationale/evidence_refs field. Actor includes its actual kind/role/episode fields. L0 uses explicit neutral native records/enums; conversion from actual configuration enums/models happens in the producer only after native type/storage checks. All outward rows/tuples are detached.

Important loader semantics: ALL historical rows have their metadata/class/type/actor policy checked, but only the latest selected `value_json` is parsed as that key's effective value. Preserve legally accepted older value_json bytes even if they would not parse as a current value. Do not reparse old values or impose a new historical-value rule. The two effective rates must equal the genuine loader's selected parsed Decimal values and versions. Versions run 1..n without gaps/duplicates under existing loader rules. Invalid supplied rows never fall back to a default. A default has version0, no row timestamp/actor and no hidden supplied rows for that key. Timestamp metadata is preserved literally; it is neither activation time nor a freshness proof.

Only the required two-key projection is exposed. Retain the actual complete copied input tuple and genuine loader return privately while the one invocation is active; do not publish the whole Settings/bootstrap object or unrelated values. Whole-loader validation remains required. This does not implement, select or apply other effective RiskConfiguration families.

## Private constructor, invocation and terminal constraints

The repository constructs the fixed owner before publishing its owner registry. Standalone construction, reinitialization after installation of the registry, a different repository/book, and a second native producer bind fail before collaborator/clock/row callbacks or state mutation. Generic repository construction/pending capital DTOs create no native configuration lineage; their configuration port remains UNAVAILABLE.

Native composition retains exact producer/function identities, its original copied bootstrap/rows, genuine returned Settings identity and exact selected projection. One private actual-load invocation creates one terminal only after genuine loader success. There is no public successful-terminal constructor, `publish(selection)`, completion bool, caller generation or SetFeeRates API. A schema-valid public selection cannot donate that terminal. Constructor permission, a hash or equality alone is insufficient: the fixed owner must retain the actual original invocation and its complete value association.

Capture source operations/functions once; verify the actual held invocation/terminal/source identities after ALL off-lock graph copies, public return copies and candidate allocations, immediately before the final existing-lock section. Class/instance method substitutions during those callbacks cannot donate completion. An ended/substituted/consumed terminal cannot bind a new activation. Failed/stale/cancelled initial attempts never acquire a second terminal or implicitly recollect/rebase/retry. This is trusted in-process native ownership, not protection against arbitrary malicious process memory mutation or authenticated database author authority.

An exact already-installed activation invocation can recover its original receipt before any new source/time read. Once closed, that historical duplicate remains CLOSED and never reopens. A new loader invocation or value-equal terminal is a second activation and is UNSUPPORTED.

## Storage and API

Keep `_Root(head, books, receipts, contexts, records, clock, market)` unchanged. Extend only the existing `_OwnedVirtual` private child with a required explicit configuration state. Existing genesis construction supplies an explicit `_ConfigUnavailable`; it does not infer active fees from registry defaults. Every old install carries the current private virtual/config child.

Private states:

* `_ConfigUnavailable`: no positive native config activation; explicit reason such as NOT_BOUND or UNSUPPORTED_CLOCK; no favorable rates/empty frame.
* `_ConfigActive`: owned exact selection plus its immutable actual activation and private lineage.
* `_ConfigClosed`: sticky governing closure; retains any prior activation as historical evidence plus the actual closure reason/association. It can never transition to active/unavailable in this repository world.

Proposed public `PaperConfigurationOwner` operations:

* `capture() -> PaperConfigView`: one SAME-lock root capture, detached copy outside; view contains explicit availability, historical selection/activation or None, and closure metadata or None. No clock/loader/network/registry/file read or implicit unknown/default renewal.
* internal `_activate_initial_native()` only, with no DTO/reading/offset/generation/source callback arguments: INSTALLED, ORIGINAL_DUPLICATE, STALE, UNAVAILABLE or CLOSED. Public DTOs/results have inspection semantics only. One initial attempt; no automatic retry.
* `close(reason) -> PaperConfigView`: fixed enum reason from the actual native control, latest-root sticky closure before fallible mirror/copy; no source read, financial revision/head/audit/H1/cash/receipt rewrite. A closure before initial activation also prevents activation.
* `reload(...) -> UNSUPPORTED`: before inspecting values, invoking loader/clock/callbacks or changing bootstrap, capital or any Settings subset. It cannot reopen or refresh a source. An already-known authoritative change must first use close; unsupported reload does not erase that closure. Future source/reload recovery needs a new explicit implementation contract.

Book financial revision/head may remain unchanged for source-only publications, matching existing clock/market publication; actual whole-root predecessor identity supplies invalidation. Public financial stamps alone do not establish source generation. No new audit kind, codec, mutable evidence placeholder or arbitrary child replacement setter is added.

Positive candidate maps/copies are built off-lock. After the final observation only constant-size evidence/book/root/result shells and a fixed native book-map replacement over the existing finite RiskBook domain are permitted. No unbounded ledger/record/source traversal or provider mapping callback runs under the lock. Close similarly replaces the latest book/root without stale-dropping or overwriting newer financial/clock/market children. Review all affected root/book construction sites explicitly.

## Clock compatibility and actual initial activation

Preserve existing structural Clock/ManualClock genesis behavior exactly. Such a world may return its old valid genesis/runtime with configuration view UNAVAILABLE; it gains no new positive source/fee authority. The config port is positive only if its original clock is the exact SAME owned concrete SystemClock instance and the original fixed clock-module primitive/function identities remain intact. No duck-typed read_bracket, subclass, instance/class replacement or fallback to monotonic_ns/now_utc_ns can satisfy that new native path. This compatibility limit is explicit, not an existing-genesis regression.

Off-lock: capture actual base root/book/genesis/owned clock once, validate and detach actual config originals, verify fixed actual load/terminal, copy the owned clock snapshot, take one explicit preparation M0/U/M1 through the fixed native primitive, project and compile the existing selected-branch clock plan. All preparation clock reads are real and separately retained; none is represented as the eventual activation read. No HTTP, time-server refresh, second meter, account/signed fee read or hidden retry is added.

Independently bind the actual clock source, private snapshot identity, selected original slot, full ordered reasons and signing usability from those genuine originals. In the existing clock code signing usability requires non-None selected offset/uncertainty and absence of UNCERTAINTY_TOO_LARGE. Reference before/after signing checks must pass. `compile_clock_plan` can compile a stable non-signing component, so successful compilation or a scalar match ALONE is not acceptance.

Under the SAME publication lock:

1. Resolve the exact original installed invocation first; return its original activation without reading time. CLOSED remains closed.
2. Compare actual base/root, book/genesis, source/snapshot and held native producer/terminal/function associations. Any intervening genuine root, including same-value ABA, returns STALE without installing/rebasing. A closure wins and never reopens.
3. Invoke the pinned original concrete SystemClock primitive directly to read real M0/U/M1. Reject wrong native values/reversed order.
4. Run only the fixed `check_clock_plan` against the actual bound compiled scalar operands. Independently require the exact prebound clock source/slot/health association AND the existing signing condition at the final bracket: selected offset/uncertainty are present and final upper uncertainty is strictly below the actual policy's existing max_uncertainty_ns cap. Preserve equality rejection. Do not call estimate/project/project_bracket or treat `ClockMatch` as source/signing authority.
5. Form small immutable actual activation/evidence/result shells, bind them into the same root and swap once. T is actual U plus the exact selected original offset. Never use anchored elapsed time or retimestamp the original schedule.

A stable signing-usable NO_TRADE alarm may supply configuration clock custody only; it never grants entry clock health or approval. The cap comparison is the existing clock signing rule, not a new threshold or fee-age policy. All heavy codecs/models/copies/compile/evaluation stay outside the lock. Any exception before swap publishes no positive candidate; lost response after swap recovers the original historical activation.

Activation may linearize at middle U because all governed root captures/writers share the same lock until checks/evidence/swap finish. Raw M0/U/M1 remain three ordered actual observations. A long pause can make the response late; no currentness or dispatch guarantee follows.

## Receipt meaning and closed FeeSource bridge

`PaperConfigActivation` requires: detached selection, exact book/genesis association and financial before/after coordinates; owned clock source/snapshot/selected slot; actual preparation association plus FINAL raw M0/U/M1/scalar result; corrected local activation T; `activation_time_basis=LOCAL_CONFIG_EFFECT`; `exchange_rate_observed_at_utc_ns=None`.

T dates the local model's activation in this memory world. Row authorship timestamps remain separate originals. This is neither an exchange fee observation nor a statement that the configured rates recently matched a live tier. Captures, duplicates and unsupported reload never change T or rate history.

The executable FeeSource bridge is CLOSED throughout this slice. Do not construct FeeRates from T, choose a fee-age duration, reinterpret `as_of_utc_ns`, set fee_max_age_ns=None as unlimited, refresh timestamps or modify either kernel. `GatePolicy` still defines the missing fee-age policy as unknown/closed. A future explicit contract must supply both the PAPER FeeRates time semantics and the actual freshness policy. LIVE always requires its distinct actual venue-account producer. Risk limits/method/ceilings/guard/quality UTC/full69+18P/preludes/mandatory ENTRY/recheck/lifecycle/durability remain unfinished.

## Failure and minimal meaningful native tests

Initial loader failure retains its genuine exception/first evidence and returns no new config activation. Prior real clock probe/genesis effects are not fictitiously rolled back. If the old native factory has already produced a valid genesis, unsupported clock/config unavailability must be explicit in the extended runtime, not relabel old genesis as failed or silently fabricate positive config. Resource ownership stays with the caller as before.

Minimum later checks, not run by this design work:

* Real native factory and actual build_settings with a genuine SystemClock plus existing captured clock transport fixture produce both exact default rates and legal selected multi-version rows. Assert full origin bytes, original row/default distinctions and actual clock association; no live fee HTTP occurs.
* Legal malformed older value_json with valid metadata plus valid selected latest value succeeds and remains byte-exact; malformed selected JSON, actor/class/type violations, duplicate/gap/missing counterpart and illegal Decimal/types fail without fallback. No parser is added for historical JSON.
* Existing structural Clock/ManualClock native genesis remains byte/behavior compatible; its new config view is UNAVAILABLE. Subclass/substituted SystemClock or donated public graph cannot become native positive authority.
* Real financial/clock/market publications during off-lock copies/allocations, a genuine close and A->B->A produce STALE/CLOSED and retain the winner. No synthetic fabricated Root or successful terminal is the positive authority.
* Independent signing-negative control: a selected stable non-signing health component must fail even when the clock compiler/checker can match. A signing-usable NO_TRADE case stays custody-only. Reuse unchanged pure clock edge evidence; add only new integration controls justified by this source.
* Actual final-read instrumentation proves duplicate-first/no time read, callbacks/copies outside lock and one installed root with actual readings; pre-swap exceptions publish no activation. Use real SystemClock for native positive tests. Targeted negative instrumentation may force failure but must not turn an arbitrary provider into a positive native clock.
* Closed capture retains old activation/time and never loads or reads clock. Every reload is UNSUPPORTED without callbacks, state change or reopening. Repeated initial calls recover only the actual original installed invocation; failures consume/retire their terminal.
* Existing root/book/head/H1/cash/market/clock/genesis behavior stays intact. Source/test statics, finite meaningful Windows-common/Linux-native checks and the required gate run only after an actual claim/freeze. No current case counts, latency guarantee or fullR11 GREEN is predicted.

Traceability: adopted source-owner v4; PLAN1119/1121-1131/1333-1334/1774-1776; loader/settings/rows semantics; FeeRates835-843, GatePolicy229-237, evaluator858-861/verifier304-305; clock399-405/700-735 and actual clock_plan174-255/289-327; M§10/25/38/55/73. This proposed exact initial scope resolves no fee-age ambiguity and adds no money rule or user decision.
