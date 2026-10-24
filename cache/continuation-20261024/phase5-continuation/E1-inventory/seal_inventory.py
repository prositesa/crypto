"""Read-only E1 source/authority inventory; no project imports or acceptance execution."""

import ast
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
OUT = Path(__file__).resolve().parent
roots = {
    "canonical": ROOT,
    "PR9": ROOT / ".claude/worktrees/codex-phase4-integration",
    "97e": ROOT / ".cache/continuation-20261024/linux-archives/P4-CLOSE-97E/source",
    "E0": ROOT / ".claude/worktrees/codex-p5-e0-guardrails",
}
paths = [
    "src/trader_domain/exec_ids.py", "src/trader_domain/venue_models.py",
    "src/trader_domain/venue_ports.py", "src/trader_domain/outcomes.py",
    "src/trader_domain/risk_codes.py", "src/trader_domain/guard_wire.py",
    "src/trader_domain/contract_family.py", "src/trader_domain/venues.py",
    "tests/unit/execution/__init__.py", "tests/unit/execution/test_ids.py",
    "tests/unit/execution/test_write_outcome.py", "tests/unit/execution/test_venue_models.py",
    "tests/unit/execution/test_oms_properties.py",
]


def pin(path):
    return {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "bytes": path.stat().st_size}


presence = {
    name: {
        relative: {"exists": path.is_file(), **(pin(path) if path.is_file() else {})}
        for relative in paths
        for path in [base / relative]
    }
    for name, base in roots.items()
}
raw = subprocess.run(
    ["git", "-c", "core.fsmonitor=false", "ls-tree", "-r", "-z", "--name-only", "refs/remotes/origin/sync-state"],
    cwd=ROOT, capture_output=True, check=True,
).stdout
names = [part.decode("utf-8", "surrogateescape") for part in raw.split(b"\0") if part]
target_basenames = {
    "exec_ids.py", "venue_models.py", "venue_ports.py", "test_write_outcome.py",
    "test_venue_models.py", "test_oms_properties.py",
}
retained_matches = [name for name in names if name.rsplit("/", 1)[-1] in target_basenames]
assert retained_matches == []
for base in roots.values():
    tree = ast.parse((base / "src/trader_domain/outcomes.py").read_bytes())
    classes = {node.name: node for node in tree.body if isinstance(node, ast.ClassDef)}
    members = [node.targets[0].id for node in classes["OutcomeClass"].body if isinstance(node, ast.Assign)]
    assert members == ["ACCEPTED", "REJECTED", "RETRYABLE_FAILURE", "RATE_LIMITED", "AUTH_OR_CLOCK", "STATE_CONFLICT", "INDETERMINATE"]
    assert not any(isinstance(node, ast.FunctionDef) and node.name == "classify_write_outcome" for node in tree.body)

receipt = {
    "status": "READ_ONLY_E1_DELTA_INVENTORY_CODE_AND_ACCEPTANCE_NOT_STARTED",
    "source_roots": {name: str(base) for name, base in roots.items()},
    "presence_and_pins": presence,
    "authority_pins": {
        relative: pin(ROOT / relative)
        for relative in [".cache/p5-design/PLAN.md", ".cache/mv-design/PLAN.md", ".cache/kr-design/PLAN.md", ".cache/fv-design/PLAN.md", ".cache/ROADMAP.md"]
    },
    "authority_ranges": [
        "P5PLAN1041-1079 E1", "P5PLAN751-775 write classification;83-101 canonical deterministic cid pre-amendment",
        "P5PLAN2035-2055 AMEND4", "P5PLAN2103-2116 gate outcome ownership", "P5PLAN2165-2168 AMEND5 E1",
        "P5PLAN2266-2273 AMEND FV; FVPLAN1294-1297; FV0/FV1 ordering1369/1395",
        "KRPLAN2289 VenueCapabilities(KRAKEN) per4.6; full Kraken write producer is KR16, not E1",
    ],
    "claim_and_partial_check": {
        "board": "Current canonical HANDOFF Now/workboard claims FULL E0 to kr4_review; E1-E19 open. No E1 claim found in the targeted board reads.",
        "owner_confirmation": "kr4_review confirms no known additional E1 partial/claim beyond H5-01, and E0 final is frozen c1e86b4f.",
        "current_four_roots": "All three new E1 producer files and all four E1 named test modules absent in canonical/PR9/97e/E0.",
        "known_stopped_worktree_cache": "project-status-remaining-dd262f/.cache/p5-design-work contains tables and verify research only; targeted E1 basename lookup returned none.",
        "origin_sync_state_target_basename_matches": retained_matches,
        "qualification": "Targeted named paths/known partial locations checked; this is not a claim to have scanned arbitrary user files or proved absence of every differently named hypothetical draft."
    },
    "reuse_without_rebuild": {
        "H5_01": {
            "source_inventory": ".cache/continuation-20261024/phase5-continuation/inventory.json#H5_01",
            "types": ["TradeIntent", "RiskVerdict", "ApprovedOrderIntent", "RiskCode", "AccountState", "RiskInputs"],
            "events": ["TradeApproved", "TradeRejected", "LimitBreached", "LimitsChanged", "KillSwitchEngaged", "KillSwitchReleased", "RiskEvent", "RiskEventRecord"],
            "boundary": "Existing Phase4 L0 ABI, not durable execution or a completed E1. Reuse PR9/97e/E0 risk_codes f036c09e, not canonical's older91dc0a6b enum."
        },
        "P1_P2": "Saved27 research files and11 table artifacts already inventoried and validated. Reuse .cache/p5-design/{verify,tables}; no repeated official-page research or table generator execution.",
        "gate_wire": "trader_domain.guard_wire already defines GateEnvelope (596), WriteRequest (616), GateRefusal (630), GateOutcome (655), with native refusal-kind and exactly-one-outcome invariants. E1 venue_models should bind/reuse those L0 types rather than make divergent copies or import trader_safebox.",
        "venue_identity": "ContractVenue and VenueId already exist. AMEND4 explicitly cancels the old proposed Venue{FAPI,DAPI}; reuse listing segment + account venue identity.",
        "read_outcomes": "outcomes.py is byte-identical bf6c073d across all four roots. Existing seven OutcomeClass members, read classifier, tables and read tests remain unchanged. NOT_SENT and write classifier are genuinely absent."
    },
    "remaining_code_delta": [
        {
            "path": "src/trader_domain/exec_ids.py",
            "work": "New pure ClientIdRole, BookLetter, DispatchPurpose, DispatchKey, deterministic client_id, ownership regex and classifier.",
            "final_form": "role3+book1+attempt2+26 Crockford characters =32, no dash (AMEND4 replaces33-character C01). Hash canonical {v:1,ti,revision,purpose,attempt,slice,venue,book}; no entropy, host clock or counter.",
            "roles": "17 mintable core roles (original15+drl+lgu); recognize gps/gfl/gfd only for classification, never mint them (AMEND5). FV adds no role now.",
            "ownership": "Exchange-generated ownership is set by each venue adapter from native fields under AMEND4. Do not treat a Binance prefix as universal evidence for other venues. Retain P1 F05b both settlement spellings per venue as future Binance adapter/recon inputs, not a global hard-coded inference."
        },
        {
            "path": "src/trader_domain/outcomes.py",
            "work": "Append OutcomeClass.NOT_SENT last; additive classify_write_outcome and WRITE_REJECTED_EXTRA/WRITE_INDETERMINATE_EXTRA/EXCH_CODE_BY_RULE. Preserve every old enum value/order/read-classifier AST.",
            "boundaries": "Code outranks HTTP; only200/noerror ACCEPTED; CONNECT/local refusal NOT_SENT; WRITE/READ unknown, -5028 and unknown codes INDETERMINATE. Apply typed gate categorical/race/NOT_READY/fault/SENT mappings from AMD5; SENT remains venue-adapter classification, not reuse of the read classifier.",
            "saved_P2_debt": "P2 README364+ records concrete segment divergence (-4188 FAPI rejected vs DAPI account-restricted, DAPI -4087/-4088, and other DOC unknown-code rows). Carry per-segment/adapter mappings from saved facts; do not blindly copy the old single Binance table. P2 also explicitly leaves HTTP200 status=REJECTED classification open; do not silently infer fill or acceptance."
        },
        {
            "path": "src/trader_domain/venue_models.py",
            "work": "New frozen Decimal request/snapshot/capability records with explicit STP and no synthetic/default price. IDs strings; every order and position carries ContractVenue/VenueId and contract family. Include OrderRequest/AlgoRequest/CancelRequest/AmendRequest/SettingRequest, VenueOrder/Algo/Fill/Position/Balance/Config/Result, VenueCapabilities and request enum vocabulary.",
            "capability_delta": "AMEND4 adds margin_mode_scope, ack_semantics, attached_stop, conditional_store, qty_unit, price_band, gtd, post_only_tif, dead_man; base UNVERIFIED/UNPROVEN values remain fail-closed; Kraken capability4.6 must be explicit.",
            "existing_gate_records": "Reuse guard_wire GateEnvelope/GateOutcome/GateRefusal/WriteRequest; project ApprovedOrderIntent metadata without inventing facts or new signing permission."
        },
        {
            "path": "src/trader_domain/venue_ports.py",
            "work": "New typed VenueReads/VenueWrites/VenueEvents Protocols and DispatchToken. Seven writes take token first; only future execution/dispatch.py constructs it and calls writes. No backend/I/O implementation in E1.",
            "dependency_debt": "VenueEvents UserEvent typing must bind to the planned normalized event ABI rather than import a nonexistent concrete E9 producer. Exact7 SCOPE-TRADE defines grants and corresponding independent pins will be required when these methods are introduced; E0 grants are currently empty."
        },
        {
            "paths": ["src/trader_domain/risk_codes.py", "docs/GLOSSARY.md"],
            "work": "Append-only Phase5 reason codes/fixed messages and matching glossary rows, preserving existing catalogue order and KR1 additions. Existing STOP_ALREADY_CROSSED and ABNORMAL_LATENCY are reused.",
            "new_values": ["RISK.SYMBOL_LOCKED_MANUAL", "RISK.STOP_LOOSENING_REFUSED", "NTC.MISSING_PROTECTION", "NTC.SYMBOL_FROZEN", "NTC.STOP_LIVE_ACTIVE", "NTC.EMERGENCY_ACTIVE", "NTC.EXCESSIVE_SLIPPAGE", "EXCH.REJECTED_FILTER", "EXCH.REJECTED_MARGIN", "EXCH.REJECTED_REDUCE_ONLY", "EXCH.REJECTED_OTHER", "EXCH.RETRYABLE_FAILURE", "EXCH.RATE_LIMITED", "EXCH.AUTH_OR_CLOCK", "EXCH.STATE_CONFLICT", "EXCH.INDETERMINATE", "EXCH.SYMBOL_RESTRICTED", "EXCH.ACCOUNT_RESTRICTED", "MODE.WIND_DOWN_REDUCE_ONLY", "EXCH.GATE_REFUSED", "NTC.GATE_DOWN", "NTC.SAFEBOX_KEY_MISSING", "NTC.GUARD_BACKSTOP", "NTC.RELAY_PATH"],
            "additional_field": "CodeDomain currently lacks EXCH; append its domain member before new RiskCode.domain can expose EXCH codes. Existing _MESSAGES completeness and glossary two-way consumers need meaningful additive catalogue controls, without changing Phase4 evaluation logic."
        }
    ],
    "required_named_tests_not_yet_present": ["tests/unit/execution/test_ids.py", "tests/unit/execution/test_write_outcome.py", "tests/unit/execution/test_venue_models.py", "tests/unit/execution/test_oms_properties.py (OP-4)"],
    "meaningful_checks_for_later_release_only": ["CID literal golden vectors, deterministic restart rederive,32char/regex,all field/cross-book/cross-venue separation and guard-role mint refusal", "Every saved DOC write row including -4116/-5028/CONNECT vs WRITE/READ and independent gate typed cases", "OP-4 totality and explicit no ACCEPTED without200/noerror", "NOT_SENT last; all old read members/classifier AST and read results preserved", "Frozen Decimal and no invented price/STP/capabilities; real multi-venue family rows", "Append-only glossary/code catalogue agreement"],
    "smallest_useful_next_code_bundle": {
        "paths": ["src/trader_domain/exec_ids.py", "tests/unit/execution/__init__.py", "tests/unit/execution/test_ids.py"],
        "reason": "A complete deterministic identifier component with native golden/negative/property witnesses is independent of the moving outcome/codes/ports ABI and needs no live/provider/secret or write permission. It is a bounded first E1 implementation slice, not full E1 acceptance.",
        "handoff": "After root claims/syncs exact paths and rebases the source context by ordinary reviewed integration, implement in the SAME existing Phase5 task branch. Do not create another checkout/memory or take active E0/B6 shared files.",
        "later_shared_paths": ["tests/architecture/rules/scope.py", "tests/architecture/test_tripwires.py"],
        "coordination": "Port grants wait for E0 freeze and B6 tripwire reservation release; no concurrent edit."
    },
    "formal_dependencies_not_waived": ["E0 actual native/mutations/gate (source review alone is not GREEN)", "P4-V/LX-V/B12 and FV0/FV1 ordered acceptance remain explicit; human permits parallel preparation, not fictional prerequisite results", "E1 full named oracles/mutation list8 and authoritative gate remain open"],
    "actions": {"source_edits": 0, "git_writes": 0, "project_imports": 0, "tests_or_native_runs": 0, "mutant_executions": 0, "web_research": 0, "provider_or_account_calls": 0, "new_completion_credit": 0}
}
(OUT / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"status": receipt["status"], "sha256": pin(OUT / "receipt.json")["sha256"]}, indent=2))
