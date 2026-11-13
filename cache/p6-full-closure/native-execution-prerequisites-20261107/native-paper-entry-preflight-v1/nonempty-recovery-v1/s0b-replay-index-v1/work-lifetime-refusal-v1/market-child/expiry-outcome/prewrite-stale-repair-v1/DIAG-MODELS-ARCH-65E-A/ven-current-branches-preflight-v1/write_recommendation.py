"""Save bounded engineering recommendations from the pinned read-only inventory."""

import hashlib
import json
from pathlib import Path


HERE = Path(__file__).parent
ROOT = Path("//?/C:/Users/NSDAA/CRYPTO")
WORK = ROOT / ".claude/worktrees/wf_716d3a0b-6d1-1"
inventory_path = HERE / "SOURCE_INVENTORY.json"
inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
assert hashlib.sha256(inventory_path.read_bytes()).hexdigest() == "4a7f01cdb1341f43be4e7878209528218846b9b512b8e8296a129ded8f8b558e"


def record(function, owner, classification, behavior, guard_operand, location, preserve):
    return {
        "function": function,
        "effective_owner": owner,
        "classification": classification,
        "actual_behavior": behavior,
        "minimum_proposal": "After original type/authentication refusal checkpoints, call the original require_binance_segment on the exact compared operand before the existing specialized branch; add only this exact file/function to the existing guarded registry. Preserve original error/code on foreign segments using the established funding_history._instrument error-translation pattern where needed.",
        "exact_guard_operand": guard_operand,
        "ordering_constraint": location,
        "preserve": preserve,
        "row_only_is_insufficient": True,
    }


cases = [
    record("NativeBinanceCapabilities.snapshot", "P5 E8/E17 + MV21 native Binance capability provider; service composition owns the adapter boundary", "LEGITIMATE_EXACT_BINANCE_PROVIDER_MISSING_LOCAL_GUARD_AND_REGISTRATION", "Constructor guards its scope at50, snapshot rechecks graph/key/scope but its own USD-M discriminator at130 has no same-function guard. It selects Binance conditional-order capabilities; it is not a generic capability implementation.", "key.segment", "After existing graph and key/scope/deadline refusal, before WRITE_TABLE/SEGMENT_PROFILES selection and registry await. Constructor guard does not satisfy scanner or a later snapshot boundary.", ["current graph and exact registry rows", "clock/deadline checks before and after awaits", "unknown GTD/post-only stays unavailable", "no extra I/O"]),
    record("_paper_keys", "P5 E17 current native PAPER startup; MV21 owns eventual multi-venue composition", "LEGITIMATE_EXACT_NATIVE_PAPER_LISTING_REJECTION", "Rejects a non-Listing or non-USD-M listing before selecting actual trading CRYPTO_PERPETUAL/USDT instruments. Existing startup explicitly asks the original hub for USD_M.", "listing.venue", "Retain exact Listing type refusal before reading venue; guard before the existing USD-M predicate and instrument selection.", ["same RuntimeInputsUnavailableError/code", "no dropped stale member", "no non-native product enabled", "whole supported actual universe"]),
    record("NativePaperFinancialSource.__init__", "P5 E15/E17 native flat funded source + S9 prerequisite; existing Source owner", "LEGITIMATE_EXACT_FUNDED_PAPER_SOURCE_REJECTION", "Private-seal/original Store/Clock/market and finite exact unique InstrumentKey checks precede supported USD-M-only funded Source creation. It seeds only the original USDT pool.", "key.segment", "Do not invoke a getter or new callback before seal/original types/tuple/member/uniqueness checks. An earlier same-function for-key guard must dominate the existing comprehension without bypassing those checks.", ["private seal/original constructor custody", "same original input refusal", "USDT seed/fees/financial math unchanged", "new alias supplier must be closed by existing defining source custody"]),
    record("_snapshot", "P5 native PAPER funding input over original public market source; H-FV1 funding/position-facts ownership remains separate", "LEGITIMATE_EXACT_USDM_PUBLISHED_ESTIMATE_REJECTION", "Uses an actually selected key and current private-root publication/connection before requiring matching current USD-M crypto-perpetual stream funding snapshot. This is a refusal predicate, not a COIN-M fallback.", "snapshot.record.venue", "Retain exact selected key and current private-root/publication/connection authentication before snapshot fields; new guard must not precede original Source proof or change original unavailable errors.", ["published/current snapshot identity", "stream-only rate", "original age limit/capture/validate", "no REST refresh or new Source authority"]),
    record("NativePaperFunding.__init__", "P5 native funding producer for original PAPER graph", "LEGITIMATE_EXACT_USDM_FUNDING_CONSTRUCTION_REJECTION", "Refuses foreign Source/type/duplicate/empty/unsupported key universe before reading original bundle/hub and acquiring original stream/history resources.", "k.segment", "Original construction and tuple/exact-member/uniqueness checks first; guard every actual k using the same AST operand as the existing comprehension, before original hub/bundle delegation.", ["same PaperFundingUnavailableError/code", "one finite original public source graph", "same resource close/retirement", "no larger funding age"]),
    record("NativePaperPlans.__init__", "P5 E2/E12/E15/E17 native PAPER plans/entry preparation, not a generic venue planner", "LEGITIMATE_EXACT_NATIVE_PAPER_PLAN_REJECTION", "Original surface/construction-once attempt is recorded, then non-PAPER/non-Binance/non-USD-M scope is refused before Runtime/financial/venue input joins.", "scope.segment", "Keep _PLAN_SURFACE.check and construction-once/attempt order. Exact VenueScope type must be refused before segment access; original consumed guard must precede retained USD-M comparison.", ["same plan supported-scope error", "original Source/Runtime and loan joins", "protection/setting limits and write ownership", "no new execution policy"]),
    record("native_usdm_paper_profile", "P5 E15 consumes MV20 VenueProfile; native model fee/RTT producer owner", "LEGITIMATE_EXACT_NATIVE_USDM_PROFILE_REJECTION", "Original profile input loan/currentness is checked first; actual Binance Source and key must be USD-M before selecting owned filters, model fees and RTT.", "key.segment", "Keep _CHECK(inputs) and inputs.check_current before all new consumers, exact InstrumentKey before getter, and same original source/field checks before profile selection.", ["same PaperConfigurationUnavailable code", "original fee/filter/RTT inputs", "no new caller profile DTO", "no instrument freshness grant"]),
    record("_joined_flat_census", "P5 E13/S9 native PAPER recovery flat census; full nonflat/working-debt producers remain owned and open", "LEGITIMATE_EXACT_USDM_USDT_ACCOUNTING_REJECTION", "After authentic current complete financial/risk/machine join and empty unresolved physical debts, rejects any non-USD-M or non-USDT pool before Saved/state conservation. It cannot recover arbitrary venue accounting.", "pool.segment", "Only after original complete/current census and authenticated projection/cut; guard actual pool operands before the existing USD-M/asset refusal. Do not move it before original lineage checks.", ["pending effects/unresolved dispatch/cash hold refusals", "same supported accounting error", "Saved/state conservation", "working UNKNOWN and unsupported debts stay held"]),
    record("NativePaperService.__init__", "P5 E17 original native PAPER composition; MV21 cross-venue composition remains separate Root task", "LEGITIMATE_EXACT_NATIVE_PAPER_COMPOSITION_REJECTION", "Original service construction and Runtime metadata require actual Store/Binance public parts/wiring plus exact finite unique USD-M keys. No key secret or private write path is introduced.", "key.segment", "Keep _service_inputs and _runtime_metadata first; exact original input/tuple/key/uniqueness refusals precede guard/getter. Do not call new aliases before original provider/metadata fences.", ["same original-input error", "original DI and boot/Clock/Writer identities", "startup/close lifecycle", "no new venue enabled"]),
    record("NativeFlatInstrumentGenesis.paper_only", "P5 E15 native flat financial DATA schema, consumed by original funded Source", "LEGITIMATE_EXACT_NATIVE_FLAT_DATA_SCHEMA_REJECTION", "NATIVE_FLAT_POOL_V1 requires PAPER/BINANCE/USD-M/USDT assets and zero isolated collateral/leverage-one semantics; it is not the universal VenueProfile schema.", "self.profile.key.segment", "Use only the already strictly validated nested profile/key DATA, before the current specialized comparison, keeping existing ValueError and all book/venue/asset conditions.", ["schema kind and strict codec", "wallet/collateral/leverage values", "no native Source/receipt authority from DATA", "other product schemas remain untouched"]),
    {
        "function": "same_read_position_config",
        "effective_owner": "P5 E3 original pure same-read position-config join; previously delivered native Binance position-facts slice. P6 consumes that slice and must not gain a new defaults/receipt producer.",
        "classification": "LEGITIMATE_BINANCE_V3_JOIN_INSIDE_SHARED_MODEL_USE_EXISTING_TYPED_TOTAL_VOCABULARY",
        "actual_behavior": "Accepts only missing-margin Binance USD-M position DATA and exactly one own same-read position plus exactly one SYMBOL_CONFIG; derives no defaults or extra read. The direct ContractVenue comparison is the listed source cause.",
        "minimum_proposal": "Replace only the segment discriminator with original margin_model_of(row.scope.segment) is not MarginModel.BINANCE_USDM; preserve VenueId.BINANCE and UNKNOWN checks and the entire original same-read/config agreement. Use the original typed total vocabulary, not a caller-provided model or string alias. No new guarded-row grant for the generic recon module.",
        "equivalence_domain": "For all five current strictly typed ContractVenue members, only USD_M maps to BINANCE_USDM; AST table proof in SOURCE_INVENTORY. Malformed DATA remains fail-closed and must preserve original typed error contract; do not use defaults/get(...).",
        "preserve": ["RECON_POSITION_FACT_MISMATCH", "exact read.segment/positions identity and symbol config count", "margin/leverage conflict refusals", "no extra GET, TTL, cache, receipt or native Source grant"],
    },
    {
        "function": "_project_position",
        "effective_owner": "P5 E3 generic reconciliation/account projection across current venues; MV21 wires per-venue Recon/AccountReader",
        "classification": "WRONG_LAYER_DIRECT_SEGMENT_SPECIAL_CASE_NO_GLOBAL_BINANCE_GUARD",
        "actual_behavior": "Generic projection processes all connected venue positions. Only the Binance USD-M UNKNOWN-margin branch invokes the original same-read helper; other venues continue through original supplement and position/protection joins.",
        "minimum_proposal": "Replace only scope.segment is ContractVenue.USD_M with original margin_model_of(scope.segment) is MarginModel.BINANCE_USDM, retaining the existing VenueId.BINANCE/UNKNOWN predicates. Reuse the total typed vocabulary already named by MV0/MV20 rather than a new policy table/framework. Prove original behavior for all current segments and native same-read control inputs.",
        "forbidden_fix": "Do not call require_binance_segment unconditionally here or register the whole generic projector as Binance-only; valid Bybit/OKX/Kraken projection would then be refused.",
        "preserve": ["same missing supplement handling", "zero-position early return", "all original position/leverage/price/margin/protection agreement", "other venues and UNKNOWN exposure retained", "no caller model authority"],
    },
    record("_instrument", "P5/H-FV1 exact USD-M funding-history pure schema/parser; existing COIN-M sibling remains unchanged", "LEGITIMATE_EXACT_USDM_HISTORY_VALIDATOR_REJECTION", "Explicitly rejects non-exact ContractVenue or any segment other than USD_M before invoking symbol protocols. This is the USD-M sibling of the already guarded/registered COIN-M funding_history._instrument.", "venue", "Preserve exact enum-type refusal first; reuse the literal original sibling try require_binance_segment / except ValueError -> same original ValueError from None pattern before the USD-M check.", ["native symbol protocol/type constraints", "all strict history row/period/order checks", "existing funding_history sibling", "no API call or age default"]),
]
assert len(cases) == 13
by_name = {row["function"]: row for row in inventory["current_case_inventory"]}
for row in cases:
    row["source"] = by_name[row["function"]]

policy = [
    {"source": ".cache/p5-design/PLAN.md", "sha256": inventory["effective_policy_pins"][".cache/p5-design/PLAN.md"]["sha256"], "clauses": ["AMENDMENT4:2098-2115: one VenueId plus ContractVenue, per-venue profiles/PAPER instances/Recon, MV21 composition", "AMENDMENT5:2125-2142,2223-2252: original Core/SafeBox/process/write/read boundaries remain; scope registrations are not transport/key/LIVE grants", "AMENDMENT FV:2329-2336: every product built only through owning FV task files/exact grants; no withdrawal/transfer/wallet relaxation"]},
    {"source": ".cache/mv-design/PLAN.md", "sha256": inventory["effective_policy_pins"][".cache/mv-design/PLAN.md"]["sha256"], "clauses": ["C1:103-112 and K1:77: shared venue vocabulary, every Binance-only path fail-closed", "MV0:799-858: direct guarded exact allow-list; total vocabulary maps, no new unlisted binary branch", "Law9:723: static pins change only under named task; never widen to make a test pass", "MV20:1610-1623: profile per segment, PaperVenue per VenueId", "MV21:1632-1645: composition/registry/parallel recovery and AccountReader owner, no dropped UNKNOWN exposure"]},
    {"source": ".cache/fv-design/PLAN.md", "sha256": inventory["effective_policy_pins"][".cache/fv-design/PLAN.md"]["sha256"], "clauses": ["89-115: four venues/all products built, futures default; non-futures off behind HUMAN switches, older no-spot blanket text superseded", "9.2:1292-1303 P5 and SafeBox exact product homes and one owner per product switch piece", "Do not treat the currently narrow native PAPER prerequisite as whole multi-venue/full-product phase acceptance"]},
    {"source": "docs/spec/RULES-PRECEDENCE.md:65 and current docs/HANDOFF.md", "pins": {name: row for name, row in inventory["source_pins"].items() if name in {"docs/spec/RULES-PRECEDENCE.md", "docs/spec/readme-answers.md"}}, "clauses": ["later all-products scope wins over old Binance/futures-only blanket limits", "current P5 venue branch confinement row: Root/recovery_source readonly", "MV21 Root current closure row; earlier position-facts delivery preserved, do not reopen its accepted math or touch P6 consumers without lease"]},
]
recommendation = {
    "status": "READONLY_PREFLIGHT_COMPLETE_SOURCE_CODING_NOT_RELEASED",
    "owner": inventory["owner"],
    "inventory": {"path": str(inventory_path), "sha256": hashlib.sha256(inventory_path.read_bytes()).hexdigest()},
    "outcome": "All13 original branch AST and whole defining-function AST are still exact on current source; original rule and20-row registry also unchanged. Actual original VEN1 cause persists in source. This is not a new test result.",
    "case_by_case": cases,
    "classification_counts": {"exact_binance_owner_guard_and_registration": 11, "shared_recon_use_original_typed_total_model_discriminator": 2},
    "rule_contract": {"path": "tests/architecture/test_venue_static.py", "sha256": inventory["source_pins"]["tests/architecture/test_venue_static.py"]["current_sha256"], "selector": inventory["actual_original"]["selector"], "definition": "_branch_nodes345-357 sees any member comparison, including explicit supported-scope rejection. scan_branches532-546 requires exact path+qualified function row, then earlier direct require_binance_segment with same dumped AST operand in same function. A constructor/other-function guard does not count.", "minimum_registry_delta": "Only11 exact rows, conditional on real dominating guards. Preserve original20 rows and original typed-margin exception. No whole-file/function/method wildcard, no broad refusal-predicate exemption, no alias/string-hiding change."},
    "effective_policy_and_ownership": policy,
    "source_proposal_scope": {"production_files": sorted({row["source"]["path"] for row in cases}), "architecture": ["tests/architecture/test_venue_static.py: exact11 rows, original20 pin preservation and causal guard controls"], "actual_consumer_tests": ["existing unit/service native scope validators and current closed-source donor/refusal controls affected by new consumed guard aliases", "existing unit/recon same-read position-config and multi-venue projection cases", "existing unit/paper native flat strict model and exact USD-M history cases"], "release": "Root must claim exact production/rule/test files before authoring. No source lease inferred from this readonly task."},
    "source_authenticity_constraints_for_later_author": ["A new guard import is a consumed callable, never new provenance authority. Retain its defining function/code/namespace/operands in the existing original-source metadata path before use; no donated alias allowed to execute first.", "Do not run a new guard or field getter ahead of original seal/type/Source/metadata checks. Preserve exact invalid-type/foreign-scope error code and first original failure; use existing narrow ValueError translation where needed, no BaseException catch.", "Do not move or alter Clock/deadline/financial/Writer/custody/QUERY/V2 or recovery debt checks to satisfy the scanner.", "Recon's original total MarginModel supplier must be obtained from the genuine typed vocabulary and closed wherever the original native consumer requires it; no passed-in model or fake checked flag."],
    "minimum_future_controls_not_executed": ["Original20 registry and all untouched production bytes/AST inverse; exact11 new sites each require its own earlier same-operand guard.", "For each new site: missing/late/wrong-operand guard and copied foreign-file/function stay findings; any second unrelated branch in registered function remains guarded independently.", "Foreign current Bybit/OKX/Kraken segments refuse each exact Binance path before I/O/delegation, malformed types before getters, original native USD-M healthy path retained; COIN-M remains accepted only where it was already accepted.", "Recon: prove typed5-segment discriminator equivalence, valid other-venue projection preserved, UNKNOWN/config-absent/conflicting/native same-read refusals unchanged. No synthetic default, new GET, or extra authority.", "Run only changed/failed/affected architecture and relevant genuine scope controls after final source/context identity; do not replay1480 unchanged passes or label a focused pass as phase acceptance."],
    "remaining_acceptance": "OPEN: no proposed edits, scanner/test execution, runtime qualification, independent changed-source review, merge or full Phase5 closure performed by this preflight",
}
for name, row in inventory["source_pins"].items():
    assert hashlib.sha256((WORK / name).read_bytes()).hexdigest() == row["current_sha256"]
for name, row in inventory["effective_policy_pins"].items():
    assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == row["sha256"]
destination = HERE / "CASE_BY_CASE_RECOMMENDATION.json"
destination.write_text(json.dumps(recommendation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
ledger = {
    "owner": inventory["owner"],
    "actions": [
        {"action": "Discover exact architecture file/selector and canonical actual archive", "exit": 0},
        {"action": "Parse original full diff only into exact13 strings and pin actual65e summary/raw/BEFORE/receipt", "exit": 0},
        {"action": "Read original/current rule20 rows, original and current13 defining functions, actual5-member total model vocabulary; all AST DATA only", "exit": 0},
        {"action": "Read effective d89/MV/FV/KR amendments and current ownership; record exact scope and source pins", "exit": 0},
        {"action": "Final stdlib collect_preflight.py via extended-path loader", "exit": 0, "result_sha256": hashlib.sha256(inventory_path.read_bytes()).hexdigest()},
        {"action": "Save bounded case-by-case proposals and recheck all consumed current source/policy pins", "exit": 0},
    ],
    "preparation_failures_and_limits": [
        {"action": "Initial rg of worktree .cache/p5-design/PLAN.md", "exit": 1, "cause": "cache is canonical Root-owned, not mirrored into generated worktree; reread canonical path"},
        {"action": "Broad independent source/policy reads", "cause": "tool output truncation; final evidence from bounded exact spans and explicit case AST inventory; no empty/complete inventory inferred"},
        {"action": "One stdout policy span print", "exit": 1, "cause": "cp1256 cannot encode a mathematical minus; source bytes retained unchanged; reran -X utf8"},
        {"action": "First long collector invocation by normal relative Windows path", "exit": 1, "cause": "MAX_PATH; exact extended-path loader used, not missing inventory"},
        {"action": "First extended collector", "exit": 1, "cause": "preparation script attempted ast.parse on Markdown support input; restricted AST parse to .py only; no output accepted from failed attempt"},
    ],
    "not_run": ["project/test imports", "VEN1 scanner/test replay", "pytest/gates", "Ruff/Mypy on unchanged production", "runtime/native/Docker/SSH/API", "Git/ref/source mutation"],
}
ledger_path = HERE / "ACTION_LEDGER.json"
ledger_path.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"recommendation": str(destination), "sha256": hashlib.sha256(destination.read_bytes()).hexdigest(), "ledger_sha256": hashlib.sha256(ledger_path.read_bytes()).hexdigest(), "source_policy_identity": True, "cases": len(cases)}, ensure_ascii=True))
