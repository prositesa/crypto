"""Write preparatory evidence from file bytes only; no product imports or calls."""
from pathlib import Path
from datetime import UTC, datetime
import hashlib
import json

ROOT = Path.cwd()
HERE = ROOT / ".cache/p4-impl/R11/resume-20261019"


def pin(name):
    path = ROOT / name
    assert path.is_file() and not path.is_symlink() and not path.is_junction(), name
    raw = path.read_bytes()
    return {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}


sources = [
    "src/trader/risk/memory_store.py",
    "src/trader/risk/clock_source.py",
    "src/trader/admin/ctl/clock_service.py",
    "src/trader/admin/ctl/real_wiring.py",
    "src/trader/admin/ctl/market_real_wiring.py",
    "src/trader/config/settings.py",
    "src/trader/config/rows.py",
    "src/trader/config/keys.py",
    "src/trader/config/registry.py",
    "src/trader/config/bootstrap.py",
    "src/trader_domain/risk_inputs.py",
    "src/trader_domain/risk_ceilings.py",
    "src/trader_domain/risk_state.py",
    "src/trader_domain/risk_book.py",
    "src/trader_domain/risk_money.py",
    "src/trader_domain/risk_reservations.py",
    "src/trader_domain/risk_ports.py",
    "src/trader_domain/risk_records.py",
    "src/trader_domain/clock.py",
    "src/trader_domain/clock_plan.py",
    "src/trader/adapters/paper/__init__.py",
    "docs/spec/readme-answers.md",
    "tests/architecture/rules/contracts.py",
]
evidence = [
    ".cache/p4-design/PLAN.md",
    ".cache/p4-impl/R11/resume-20261019/virtual-account-seed-owner-review.json",
    ".cache/p4-impl/R11/resume-20261019/post-market-next-component-audit.json",
    ".cache/p4-impl/R11/resume-20261019/post-market-next-component-independent-review.json",
    ".cache/p4-impl/R11/resume-20261019/source-read-contract.json",
    ".cache/p4-impl/R11/resume-20261019/virtual-account-genesis-test-seams.json",
]
report = {
    "status": "FINITE_PROPOSAL_NOT_ADOPTED_NO_IMPLEMENTATION_AUTHORITY",
    "utc": datetime.now(UTC).isoformat(),
    "product_edits": 0, "product_imports": 0, "product_calls_or_tests": 0,
    "source_pins": {name: pin(name) for name in sources},
    "prior_evidence_pins": {name: pin(name) for name in evidence},
    "markdown": pin(".cache/p4-impl/R11/resume-20261019/virtual-account-genesis-api.md"),
    "component": "One actual configuration-created flat ephemeral Binance USD-M USDT genesis, both projections and matching R8 scopes, on the SAME private financial book/root.",
    "current_not_proposed_facts": [
        {"fact": "Current constructor rejects an explicit ledger without scope state; allowing a declared pending genesis is NEW narrow behavior, not an existing capability.", "refs": ["src/trader/risk/memory_store.py:900", "src/trader/risk/memory_store.py:921"]},
        {"fact": "Current repeated __init__ can replace _root before the later existing-controller guard raises; add an existing-_root refusal before ANY constructor work to enforce no reset.", "refs": ["src/trader/risk/memory_store.py:900", "src/trader/risk/memory_store.py:925", "src/trader/risk/memory_store.py:1121"]},
        {"fact": "_Book has four fields and only constructor/financial replacements; _Root has seven fields. Put virtual child on _Book and preserve existing Root arity.", "refs": ["src/trader/risk/memory_store.py:232", "src/trader/risk/memory_store.py:246", "src/trader/risk/memory_store.py:922", "src/trader/risk/memory_store.py:1091"]},
        {"fact": "Settings.get casts and version_of defaults; public Settings class alone is not validated config-origin authority. build_settings validates actual selected rows/defaults and returns original selected value/version.", "refs": ["src/trader/config/settings.py:43", "src/trader/config/settings.py:50", "src/trader/config/settings.py:80", "src/trader/config/settings.py:224"]},
        {"fact": "Registered starting_equity default is10000, classH/AI NEVER; native SYSTEM/HUMAN rows can be legal. No amount is duplicated across pools; USDC/coin remain unfunded.", "refs": ["src/trader/config/keys.py:2003", "src/trader/config/settings.py:86", "docs/spec/readme-answers.md:133"]},
        {"fact": "Current native market/read bundle is a diagnostic empty-financial repository, not a capital-key consumer or existing virtual-account startup path.", "refs": ["src/trader/admin/ctl/clock_service.py:389", "src/trader/admin/ctl/market_real_wiring.py:313", ".cache/p4-design/PLAN.md:1141", ".cache/p4-design/PLAN.md:1163"]},
        {"fact": "AccountState/PoolBalance have available_balance/native segment identity; PaperAccount does not. Projections must come from one common original, not reverse-map paired public DTOs.", "refs": ["src/trader_domain/risk_inputs.py:856", "src/trader_domain/risk_inputs.py:1002", "src/trader_domain/risk_ceilings.py:536", "src/trader_domain/risk_ceilings.py:702"]},
        {"fact": "E_size/E_v uses min(wallet,margin); E_mark uses margin. R8 NAV and GR1 E_v history are independent even when flat genesis values coincide.", "refs": ["src/trader_domain/risk_book.py:442", "src/trader_domain/risk_book.py:466", "src/trader_domain/risk_ceilings.py:643", "src/trader_domain/risk_state.py:154"]},
        {"fact": "paper_guard_snapshot is pure and does not persist rest/HWM/latches in PaperVenueAccount. Actual control producers are absent; no guard facts/origin should be minted by this genesis owner.", "refs": ["src/trader_domain/risk_ceilings.py:922", "src/trader_domain/risk_ceilings.py:1010", "src/trader_domain/risk_ports.py:110"]},
    ],
    "proposed_source_ownership": [
        {"path": "src/trader_domain/virtual_account.py", "new": True, "role": "Pure flat builder/inspection records, no config/Clock/I/O/source authority."},
        {"path": "src/trader/risk/virtual_account.py", "new": True, "role": "Actual fixed pending genesis owner, immutable copies and sameRoot publication preparation."},
        {"path": "src/trader/risk/memory_store.py", "new": False, "role": "Failfast existing-_root constructor guard BEFORE any work; pending declaration, _Book.virtual, precreated owner/admission, pending-increase refusal, oneCAS and financial carry."},
        {"path": "src/trader/admin/ctl/clock_service.py", "new": False, "role": "Forward explicit pending declaration into its ONE existing native repository."},
        {"path": "src/trader/admin/ctl/virtual_account.py", "new": True, "role": "Own actual build_settings/selection, one native bundle, ONE real refresh and ready barrier."},
    ],
    "api": {
        "VirtualGenesis": {
            "fields": {"book": "RiskBook", "starting_equity_usd": "Decimal", "as_of_utc_ns": "int", "account": "AccountState", "paper_account": "PaperAccount", "states": "tuple[RiskState, ...]"},
            "signature": "build_flat_virtual_genesis(*, book: RiskBook, starting_equity_usd: Decimal, as_of_utc_ns: int) -> VirtualGenesis",
            "semantics": "All non-live arithmetic may be supported; native first factory PAPER/SIMULATION only; actual RiskState.start on aggregate and BINANCE venue. Direct DTO untrusted.",
        },
        "VirtualSeedOrigin": {"key": "str", "version": "int", "source": "REGISTRY_DEFAULT|CONFIG_ROW", "row_timestamp_utc_ns": "int|None", "actor_kind": "str|None"},
        "VirtualAccount": {
            "methods": ["initialize() -> VirtualGenesisCommitted | VirtualGenesisStale", "capture() -> VirtualGenesisReceipt | None", "account(book: RiskBook, venue: VenueId) -> AccountState | None"],
            "construction": "Only actual repository constructs/fixes its one owner per declared book from private captured native config; no initialize data arguments or donor AccountState/PaperAccount/guard/clock/sample/plan.",
        },
        "VirtualAccountConfig": {"book": "RiskBook", "starting_equity_usd": "Decimal", "origin": "VirtualSeedOrigin"},
        "MemoryRiskRepository": {"accessor": "virtual_account(book: RiskBook) -> VirtualAccount | None", "pending_parameter": "pending_virtual: tuple[VirtualAccountConfig, ...] = (); only explicitly declared non-live book may have zero states plus exact revision0 empty H1 and no holds.", "pending_increase_check": "SAME commit after exact duplicate-first and before candidate preparation; no alternate commit/initialized flag", "no_dynamic_admission_registry": True, "root_arity": 7},
        "VirtualGenesisReceipt": {"book": "RiskBook", "seed_origin": "VirtualSeedOrigin", "before": "AdmissionStamp", "after": "AdmissionStamp", "genesis": "VirtualGenesis", "clock_snapshot": "ClockOffsetSnapshot", "clock_read": "ClockBracketRead", "clock_projection": "OffsetBracketObservation"},
        "VirtualGenesisCommitted": {"receipt": "VirtualGenesisReceipt", "duplicate": "bool"},
        "VirtualGenesisStale": {"current": "AdmissionStamp"},
        "errors": {"VirtualGenesisConflict": "RiskStoreError subclass for conflicting/reseed config", "VirtualGenesisUnavailable": "RiskStoreError subclass; native factory stale/unavailable creation without retry", "malformed_originals": "existing TypeError/ValueError/store validation family"},
        "VirtualAccountRuntime": {"clock_bundle": "BinanceClockBundle", "account": "VirtualAccount", "genesis": "VirtualGenesisReceipt"},
        "native_factory": "async build_virtual_account_runtime(*, bootstrap: BootstrapConfig, rows: tuple[ConfigRow, ...], transport: HttpTransport, clock: Clock, budgets: Mapping[HostKind, WeightBudget], book: RiskBook) -> VirtualAccountRuntime",
    },
    "implementation_handshake": {
        "l0_exports": ["VirtualSeedOrigin", "VirtualAccountConfig", "VirtualGenesis", "build_flat_virtual_genesis", "copy_virtual_account_config", "copy_virtual_genesis"],
        "app_exports": ["VirtualAccount", "_PendingVirtual(config)", "_OwnedVirtual(original_receipt)"],
        "strict_copy": "Complete ORIGINAL graph/type checks before canonical-equivalence reconstruction; no RiskState.from_record/default repair.",
        "owner_construction": "VirtualAccount(repository,book) after actual Root/Lock/clockcontroller; reads actual pending child, no caller config/snapshot; fixed repository._virtual_accounts mapping.",
        "candidate": "Prepare _Book(1,genesis.states,originalledger,originalholds,owned) and Root7 offlock; no dynamic admission registry.",
        "trust": "Public config/origin DTOs and CONFIG_ROW/HUMAN strings are forgeable scenario data. Actual native build_settings invocation plus its unique selected row/default is the producer association; donated DTOs do not authenticate it.",
    },
    "creation_dataflow": [
        "Strict-check complete original Bootstrap/ConfigRow/actor graphs before normalization; actual build_settings chooses registered scalar/default and actual version. Missing/corrupt selected graph fails, never falls back through get/version_of. No raw Settings authority claim.",
        "Capture only seed's nonsecret origin. Use actual trader.admin.ctl.market_real_wiring.production_read_settings(settings), unchanged native budgets/read primitives. Create ONE native bundle with the explicit pending book/empty H1 and no scope state. Precreate one real admission/virtual owner; generic undeclared ledger-without-states still refuses. Repository __init__ refuses an existing _root BEFORE config/copy/mutation, not only after a later controller guard.",
        "Await ONE real service.refresh_once, no fake installed result or hidden retries. Any stale/rejected/error/missing correction prevents ready return. Borrowed transport not closed, installed clocks not rolled back.",
        "Fixed owner resolves existing owned receipt BEFORE new readings. Otherwise capture actual whole Root BEFORE M0/U/M1/copy callbacks. Read ONLY its actual bound Clock; snapshot is from that exact Root.clock, source BINANCE. No request-supplied reading or plan DTO.",
        "Strict copy owned snapshot, actual public project_bracket offlock, retain chosen original and bracket observation. Actual bound native read_bracket if available or fixed own M0/U/M1 reads; no supplied DTO. Require stable selected/ordered-reason branch and existing corrected-time availability. T=actualU+originaloffset. Existing point-T day constructors remain; uncertainty can span a day and no new cross-day threshold is invented. This is historical creation observation, not final ENTRY clock certificate or chronology proof.",
        "Pure L0 builder creates account/paper/scoped state graph once; all private copies, receipt, returned copies and candidate maps/shells prepared outside lock.",
        "OFFLOCK validate captured pristine state/ledger/holds graph and absence of prior decisions for that book. SAME actual publication lock compares only original whole Root/book/pending references and fixed revision integers; one pointer swap installs both scopes+owned common account and revision+1. Keep exact H1/holds/audit/index/otherbook/market/clock references. No index scan/callback/codec/projector/time/model work under lock.",
        "Actual intervening writer => STALE without rebase. Failed preparation preserves any legitimate concurrent winner. Exact repeat returns original detached receipt before clock/CAS; conflicting config/new capital cannot reset/mint/re-date.",
    ],
    "flat_projection": {
        "allocation": "Exactly one BINANCE_USDM/USDT pool with the scalar once; no alternate per-venue allocation or fabricated zero-funded coin/USDC pool.",
        "account": "durableFalse, internally reconciled flat book, explicit virtual one-way/single-asset/unlocked modes; wallet=margin=available=capital, positions()/working_entries().",
        "paper": "Same original balances/observation, no positions/dispatched pending, day/reference=capital, own E_v HWM1/nav_units=capital, fastPnL0, initial latches false, authorities empty, actual genesis ordinal facts_seq0.",
        "states": "RiskState.start twice at the SAME T, durableFalse, scopes AGGREGATE/VENUE(BINANCE); own marked NAV/day; no reused GR1 ledger. Existing start working defaults are initial constructor semantics, not current effective control producer.",
        "guard": "UNAVAILABLE, no CeilingView/PaperSteps/canary/GuardOrigin donor input. Pure diagnostic paper_guard_snapshot can be tested but cannot become owner facts. Guard persistence trap remains explicit.",
        "capture": "Same-lock pointer capture then deep-copy outside; no time read, guard reprojection, rest reset, day transition, event, TTL renewal or as_of refresh.",
        "cash": "Raw A remains full original available, no local H subtraction. Existing captured cash commit charges retained fullH once and carries virtual child unchanged. No dispatched pending/fill/settlement synthesized from H1.",
    },
    "private_state_transition_surface": {"supported": ["absent configuration -> explicitly declared pending at actual construction", "pending -> one owned flat genesis using actual clock and wholeRootCAS", "owned -> detached historical duplicate/capture only"], "unsupported": ["arbitrary static book or public account import", "mark/price event", "deposit/withdrawal/flow", "fill/dispatch/fees/funding/settlement/outcome", "day/rest/HWM/resume transition", "reseed/reset/config reload mutation", "guard or LIVE/durable restoration"]},
    "alternatives": [
        {"name": "Disconnected source-only child", "decision": "Rejected as adequate next common-account component: no actual configured financial scope/book."},
        {"name": "Constructor-first complete materialization", "decision": "Requires pre-owned corrected observation before constructing the same fixed native clock/provider; importing external samples/time or creating a parallel repo is excluded. Pending slot breaks cycle without fabricated FRESH state."},
        {"name": "Pending _Book.virtual then sameRoot oneCAS", "decision": "Preferred proposal; explicit config-only pending path, precreated admission, no Root8/optional source grant."},
    ],
    "proof_cases": [
        "Pure builder exact/tiny positive/hostile Decimal plus native-type/zero/nonfinite/LIVE refusal; both projections/scopes numeric/basis identities.",
        "Actual build_settings default vs selected HUMAN/SYSTEM rows/AI refusal; complete original field/native type corruption before normalization; missing selected source cannot get a fresh10000 fallback.",
        "Declared pending only: old generic ledger-without-state still refuses; genuine increase refuses while pending and after failed genesis; no dynamic admissions.",
        "Actual repository repeated __init__ fails BEFORE any supplied config/copy callback or mutation, preserving exact existing Root/controller/admission graph; no reset through late OwnedClockController refusal.",
        "Real fixed-provider measurement and original bound M0/U/M1; no request sample/ClockPlan import, unavailable clocks close, retained snapshot/read/projection detached.",
        "Genuine clock/market/book Root winner during actual reads/copy => STALE and all winner fields exact; no partial venue/aggregate state/account.",
        "Config duplicate before all clock callbacks/no as_of or revision refresh; conflicting seed/config refuses/no reset.",
        "Return/private/source alias forgery and copy failure before publication; legitimate reentrant winner never rolled back.",
        "Actual admission object+Root arity7 retained, exact unrelated financial/audit/H1/cash/clock/market preserved.",
        "Genuine reserve after initialized book carries original account/PaperAccount rawA; full H counted once, not inserted as dispatched paper pending.",
        "Read/capture never advances UTC/day/HWM/rest; no guard facts authority or complete temporal/prelude/ENTRY claim.",
    ],
    "root_settled_design_choices": [
        "pending_virtual: tuple[VirtualAccountConfig,...] = (); generic undeclared ledger without states still refuses.",
        "Initial configuration materialization keeps audit head/records unchanged, like constructor baseline, and book revision advances once; retain origin/creation receipt, no DB policy-write/audited-decision claim.",
        "SAME pending-risk-increase refusal after exact duplicate and before candidate prep; reductions remain independent.",
        "Five sources: root L0/memory, router_tests app owner/admin factory/clock edit; recorder three new test modules plus support if needed. Exact claim/adoption still pending.",
    ],
    "root_choices_before_claim": ["Final whole API read/peer clearance and exact five-source/three-test-plus-support claim/adoption before implementation."],
    "remaining_debt": ["Actual CLI/control invocation and production bootstrap integration", "Actual current account/control/guard/ceiling producers and complete mandatory collector", "GR1 exact E_v temporal state transitions and R8 state-prelude orchestration", "Lifecycle/settlement/outcome identity and exact native money", "Durable recovery/UNRESTORED for real accounts", "Original quality correctedUTC association", "Complete69 temporal categories/P01-P18 +mandatory source-aware final commit", "No ENTRY/live/fullR11 acceptance"],
}
target = HERE / "virtual-account-genesis-api.json"
if target.exists():
    preserved = HERE / "virtual-account-genesis-api-history/pre-root-finite-corrections-5f6ec8d3" / target.name
    assert target.read_bytes() == preserved.read_bytes(), "preserve a new version before regenerating"
with target.open("w", encoding="utf-8", newline="\n") as stream:
    json.dump(report, stream, indent=2)
    stream.write("\n")
print(json.dumps({"json_sha256": hashlib.sha256(target.read_bytes()).hexdigest(), "md_sha256": report["markdown"]["sha256"], "source_pins": len(sources), "status": report["status"]}))
