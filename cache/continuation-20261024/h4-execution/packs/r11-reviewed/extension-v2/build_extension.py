"""Materialize the manually read C3 oracle review; no project import or execution.

The original first-pass catalogue and its static edit/compile evidence are inputs,
not outputs. This extension changes eligibility metadata for C3 only.
"""

from __future__ import annotations

import ast
from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path


ROOT = Path("C:/Users/NSDAA/CRYPTO")
BASE = ROOT / ".cache/continuation-20261024"
PACKS = BASE / "h4-execution/packs"
PRIOR = PACKS / "r11-reviewed"
OUT = PRIOR / "extension-v2"
ARCHIVE = BASE / "linux-archives/P4-RESIDUAL-CLOSURE"
SOURCE = ARCHIVE / "source"
HEAD = "0431127aa1b6b7889d03898bb63f9b39ac77c50a"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def digest(path: Path) -> str:
    return sha(path.read_bytes())


def write(name: str, value: object) -> None:
    (OUT / name).write_text(
        json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


PINNED_INPUTS = {
    PRIOR / "catalogue.json": "167766cc336e046a61867a7bde10d225496b1f4aba5f32ecb1cc440daf3a1c52",
    PRIOR / "review.json": "8fbbb8adc1bb72558366a49ebcff85e47d9635d2e8cfa73dd7cf29a10751a449",
    PRIOR / "pack-finalization.json": "1d862950180c67e2c7541ad7303762d6956ad9e1ffdb9248cac042875c585f49",
    PRIOR / "mapping-blockers.json": "3f94f508f724079e7490673884a93cecafeac8c0525c144db0650bb296b5a1a3",
    PACKS / "root-legacy/R11-static-catalogue.json": "d43ba5e451a0c1e7f95e8edf862bba0d2bad56140ee4649fc1fee3e592c325c2",
    BASE / "../p4-impl/R11/mutations.json": "7bf7218d008aa3065872f9fc65c88fc21d697d29b15a3e68c70057e60d01290a",
    BASE / "../p4-impl/R11/excluded.json": "cbdc5e557d4f8044255d3fcae1b5b3bb234aea6e77651d7b90a0d118e18d10bf",
    ARCHIVE / "manifest.json": "efd6797be804bd34b48c1dc3e067d61d723ac0d56acfd7f2e7fcdff0d914ac12",
}
assert all(digest(path) == expected for path, expected in PINNED_INPUTS.items())
manifest = json.loads((ARCHIVE / "manifest.json").read_bytes())
assert manifest["head"] == HEAD and len(manifest["files"]) == 1257
original = json.loads((PRIOR / "catalogue.json").read_bytes())
assert original["source_head"] == HEAD
pack = deepcopy(original)
rows = {row["origin"]["id"]: row for row in pack["mutations"]}


# These are conclusions from reading actual current functions and their call
# ordering, not conclusions inferred from historical kills or anchor existence.
NOTES = {
    1: ("SEMANTIC_PYTEST_FAIL_POLICY_REVIEW", "The second valid sequential simulation commit needs facts freshly derived from its new root. Comparing the declared current facts with activation payload.facts can refuse that commit; _bound catches InvalidCommit and calls pytest.fail. The previous-root negative still has an independent origin.virtual_account_hash rejection, so this review does not invent a DID NOT RAISE witness."),
    2: ("DIRECT_ASSERTION", "A reserved but undispatched root advances ledger.revision to1 without double-counting R9 reserves. Current tests independently assert facts_seq1, changed virtual hash, and the root-derived facts; returning revision0 changes those values."),
    3: ("DID_NOT_RAISE", "A real dispatched reservation is not projectable until terminal release. The first virtual projection is inside pytest.raises(ValueError, match='dispatched'); after release the same projection succeeds. Removing the dispatched guard removes that expected refusal."),
    4: ("DIRECT_ASSERTION", "The genuine owned account is first read at creation and then after advancing the owned clock by2seconds. Its exact timestamp must advance while the historical capture stays fixed. Reusing genesis time fails the direct later timestamp equality before later work."),
    5: ("DIRECT_ASSERTION", "The genuine owned corrected clock is invalidated, expired, or stepped back, and the unchanged test directly asserts the account API returns None and preserves the owned root. Reading raw clock.now_utc_ns bypasses the owned-reading validity checks; a normal-clock positive checks the available projection too."),
    6: ("DIRECT_ASSERTION", "A real owned configuration has both USD-M BTCUSDT and COIN-M BTCUSD_PERP static rows. The direct exact later account projection and symbol-set assertions require both; projecting () loses them."),
    7: ("DIRECT_ASSERTION", "Owner construction must retain its actual static book. The native activation's first open_count equals1, and the source test checks the retained tuple plus independently derived exact guard risk. Slicing the owned rows to empty changes those values before any later commit."),
    8: ("DIRECT_ASSERTION_OR_DID_NOT_RAISE", "Current guard facts after a new root must have a current bounded time, and invalidating the owned clock must make facts unavailable. Reusing activation time is observed through these current-time/refusal controls, with the actual root unchanged."),
    9: ("DID_NOT_RAISE", "The overspend fixture posts10001USDT from a10000USDT scalar, with all row fields otherwise valid. config(static=book) is the first call inside pytest.raises; it reaches _static_pools without later AccountState validation. Removing available<0 therefore removes the isolated expected funding refusal."),
    10: ("DIRECT_ASSERTION", "The declared static positions are uncovered. Independent Fraction GR1 assertions require full posted margin plus2feeN risk, and metadata requires whole_cover False. PaperPosition validates type/positivity but does not reject True as inconsistent, so this is an observed risk/metadata assertion rather than an invented constructor-error kill."),
    11: ("DIRECT_ASSERTION", "The native static-book snapshot must retain open_count1 and equal the facts derived with the real owned static rows. Passing () only at guard_snapshot changes that direct snapshot assertion."),
    12: ("DID_NOT_RAISE", "The native static-book test deliberately approves a flat no-static derivation and calls _refused(...,late=False) before binding its correct static derivation. Re-deriving () in _check_guard_model aligns both the flat facts and flat origin hash, so the earlier repository.commit pytest.raises(InvalidCommit) boundary is the intended primary witness; this is not based on the later _bound pytest.fail path."),
    13: ("SEMANTIC_CALL_EXCEPTION_POLICY_REVIEW", "For a valid initialized owned world, a1ms UTC step back within tolerance remains a usable owned reading but lies before genesis. The API contract is None. Removing account's pre-genesis check reaches virtual_account_state outside its reading-only try/except, then _read_time raises raw ValueError before the None assertion compares. This is a semantic valid-call regression, not an import or infrastructure fault."),
    14: ("DIRECT_ASSERTION", "One scalar buys the COIN-M margin pool once. Independent Fraction wallet/margin/equity expectations for coin-only and mixed books require USDT margin_balance equal the remaining wallet; returning original capital double-counts the purchase."),
    15: ("DIRECT_ASSERTION", "Long and short static fixtures make the predicted signed funding payment larger than the last payment. Independent Fraction max-signed-rate reserve, open risk and total headroom assertions distinguish predicted from last; reusing last undercounts those actual measured values."),
    16: ("SEMANTIC_CALL_EXCEPTION_POLICY_REVIEW", "The first fixture is a valid isolated ETHUSDT SHORT at2500 with its loss-side stop2600. It is constructed before the later pytest.raises profit-side checks. Forcing long=True makes VirtualStaticPosition.__post_init__ raise raw loss-side ValueError on this valid constructor call before the positive account/metadata assertions. Preserve this valid-call refusal witness for explicit semantic exception policy review."),
    17: ("DID_NOT_RAISE", "The isolated-zero and isolated-negative fixtures construct make_position then VirtualStaticPosition inside pytest.raises. HeldPosition.isolated_wallet is Number (finite supported range, not Positive); its model validator only couples presence to ISOLATED. Thus removing margin<=0 specifically permits those declarations through the actual row guard, losing the expected refusal."),
    18: ("DIRECT_ASSERTION", "The valid long and short static rows keep declared loss-side stops81518.60 and2600 in derived guard PositionFacts. PaperPosition accepts a positive entry-valued s_star and imposes no loss-side relation, so replacing the declared stop by entry is observed through the unchanged direct s_star metadata assertions."),
    19: ("DID_NOT_RAISE", "The foreign-coin fixture copies the otherwise valid BTCUSD_PERP held row with margin_asset ETH. Its positive margin, face, price and stop still satisfy other row guards. Removing the contract's-own-coin prefix check loses the exact pytest.raises(TypeError,ValueError) boundary on _coin_row."),
    20: ("DID_NOT_RAISE", "The live forged genesis retains an otherwise valid graph. virtual_account_state ignores the returned book after _genesis_scalars, making _book the actual LIVE rejection. Removing scalar validation admits that projection and loses its first pytest.raises boundary; the separate negative-capital case is preserved without claiming it is the sole witness."),
    21: ("DIRECT_ASSERTION", "The native activation itself must contain the real static position before later snapshots or commits. Passing () only in _prepare makes its first original.activation facts open_count1 assertion fail."),
    22: ("SEMANTIC_PYTEST_FAIL_POLICY_REVIEW", "The copied SBOX_LAST canary has direct select/copy positives, but replacing _declared_canary only during commit can still refuse the earlier forged CIJ case through an independent origin-source mismatch. It then wrongly refuses the valid SBOX commit; _bound reports this real API regression with pytest.fail rather than DID NOT RAISE. Preserve the original unchanged selectors and classify only under a later explicit semantic assertion policy."),
    23: ("DIRECT_ASSERTION", "The genuine PAPER snapshot must preserve the copied canary values, SBOX_LAST origin, venue scope and PAUSE data. Direct assertions precede its bind. Passing None,None at snapshot derivation removes these observable facts; SIMULATION's no-copy refusal/positive controls remain as originally written."),
    24: ("DID_NOT_RAISE", "The source test explicitly calls _copied_canary with a valid copied map for SIMULATION, BACKTEST and LIVE inside pytest.raises(ValueError,match='only PAPER'); absent-copy positives follow. Deleting only the book guard removes this actual book-isolation refusal."),
    25: ("DID_NOT_RAISE", "A valid derived canary is paired with a CIJ source twin and passed directly to _declared_canary inside pytest.raises(PaperGuardUnavailable). Removing the SBOX_LAST-only check loses the exact provenance refusal without relying on commit wrappers."),
    26: ("DID_NOT_RAISE", "The scope-without-canary fixture calls actual derivation with None canary and PAUSE scope inside pytest.raises; the simulation snapshot checks the same forbidden pair. Removing this exact _copied_canary branch loses the expected structural refusal."),
    27: ("DID_NOT_RAISE", "The direct current-time source test calls _guard_now using unsupported ManualClock and an uninitialized SystemClock inside pytest.raises(PaperGuardUnavailable). Returning raw now_utc_ns admits a time where the original supported owned corrected bracket is required, losing the actual refusal."),
    28: ("DID_NOT_RAISE", "Both account and paper positive reads at DAY+7 are stamped with their own time. The first negative DAY-1 is itself a valid timestamp and is wrapped in pytest.raises, isolating the before-genesis guard rather than type/range rejection of later-1 orTrue cases."),
    29: ("DIRECT_ASSERTION", "Coin and mixed-book fixtures independently compute USDT wallet/margin/equity after the one scalar's coin purchase. Returning capital as wallet skips exactly that deduction and fails the direct numerical assertions."),
    30: ("DIRECT_ASSERTION", "The USD static AccountState positions equality and the short account's symbol/direction list assertions occur before paper projection or later position unpacking. Returning positions=() therefore has an existing actual assertion witness, not merely a later indexing/unpacking exception."),
    31: ("SEMANTIC_EXPRESSION_EXCEPTION_POLICY_REVIEW", "AccountState's static position assertion still passes, but an empty PaperAccount loses its derived guard positions. In the USD primary, evaluating venue.positions[0] inside the existing x_pos assertion raises IndexError before an AssertionError. The other primary directly compares open_count1. Keep all original selectors: this mixed semantic expression-exception/assertion outcome needs explicit policy review, not selector removal or an infrastructure label."),
}
HOLDS = {1, 13, 16, 22, 31}
assert len(NOTES) == 31

TEXT: dict[str, str] = {}
TREES: dict[str, ast.Module] = {}
USED_PINS: dict[str, str] = {}


def source_text(path: str) -> str:
    if path not in TEXT:
        data = (SOURCE / path).read_bytes()
        assert sha(data) == manifest["files"][path], path
        USED_PINS[path] = sha(data)
        TEXT[path] = data.decode("utf-8")
        TREES[path] = ast.parse(TEXT[path], filename=path)
    return TEXT[path]


def definition(path: str, qualified: str) -> ast.AST:
    source_text(path)
    node: ast.AST = TREES[path]
    for part in qualified.split("."):
        candidates = [
            item for item in node.body
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and item.name == part
        ]
        assert len(candidates) == 1, (path, qualified)
        node = candidates[0]
    return node


def reference(path: str, qualified: str, selector: str | None = None) -> dict:
    node = definition(path, qualified)
    text = TEXT[path]
    first = min([node.lineno, *(d.lineno for d in getattr(node, "decorator_list", []))])
    segment = "".join(text.splitlines(keepends=True)[first - 1:node.end_lineno])
    assertions = []
    raises = []
    explicit_fail = []
    for item in ast.walk(node):
        if isinstance(item, ast.Assert):
            assertions.append({"line": item.lineno, "source": ast.get_source_segment(text, item)})
        if isinstance(item, ast.Call) and isinstance(item.func, ast.Attribute):
            if isinstance(item.func.value, ast.Name) and item.func.value.id == "pytest":
                if item.func.attr == "raises":
                    raises.append({"line": item.lineno, "source": ast.get_source_segment(text, item)})
                elif item.func.attr == "fail":
                    explicit_fail.append({"line": item.lineno, "source": ast.get_source_segment(text, item)})
    return {
        "path": path, "qualified_name": qualified, "selector": selector,
        "first_line": first, "last_line": node.end_lineno,
        "file_sha256": USED_PINS[path],
        "definition_source_sha256": sha(segment.encode("utf-8")),
        "definition_ast_sha256": sha(ast.dump(node, include_attributes=False).encode("utf-8")),
        "assertions": assertions, "pytest_raises": raises,
        "pytest_fail": explicit_fail,
    }


HELPERS = {
    "tests/unit/ctl/test_native_guard_policy_binding.py": ["_bound", "_refused", "_derived", "_approved"],
    "tests/unit/risk/test_virtual_account.py": ["_usd_row", "_coin_row", "_coin_held", "_short_held", "_facts"],
    "tests/unit/risk/input_support.py": ["make_position"],
    "src/trader/risk/virtual_account.py": ["VirtualAccount.account"],
    "src/trader/risk/paper_guard.py": ["PaperGuardOwner._check_guard_model", "PaperGuardOwner.guard_snapshot", "PaperGuardOwner._prepare", "PaperGuardOwner.__init__", "_guard_now", "_copied_canary", "_declared_canary"],
    "src/trader_domain/virtual_account.py": ["VirtualStaticPosition.__post_init__", "_held", "_genesis_scalars", "_read_time", "_static_pools", "_static_book", "_account_state", "_paper_position", "_paper_account", "virtual_account_state", "paper_account_of"],
    "src/trader_domain/risk_inputs.py": ["HeldPosition", "_in_range"],
    "src/trader_domain/risk_ceilings.py": ["PaperPosition", "_paper_amounts"],
}
helper_refs = [reference(path, name) for path, names in HELPERS.items() for name in names]
primary_refs: dict[str, dict] = {}
batch_review = []
for number in range(1, 32):
    old_id = f"C3-M{number}"
    row = rows[old_id]
    assert row["status"] == "BLOCKED"
    static = row["current_static_edit_review"]
    assert static["status"] == "EXACT_STATIC_EDIT_VALID_NOT_EXECUTED"
    assert static["anchor_count"] == row["static_anchor_matches"] == 1
    source_text(row["path"])
    assert USED_PINS[row["path"]] == row["base_sha256"]
    scope_node = definition(row["path"], row["application"]["scope"])
    scope_text = "".join(TEXT[row["path"]].splitlines(keepends=True)[scope_node.lineno - 1:scope_node.end_lineno])
    assert scope_text.count(row["application"]["old"]) == 1
    offset = scope_text.index(row["application"]["old"])
    anchor_line = scope_node.lineno + scope_text[:offset].count("\n")
    refs = []
    for selector in row["primary_nodes"]:
        if selector not in primary_refs:
            path, name = selector.split("[", 1)[0].split("::", 1)
            primary_refs[selector] = reference(path, name, selector)
        refs.append(primary_refs[selector])
    kind, conclusion = NOTES[number]
    row["status"] = "BLOCKED" if number in HOLDS else "READY"
    row["primary_causal_review"] = {
        "status": "READ_ONLY_MANUAL_CURRENT_SOURCE_CONTROL_FLOW_REVIEW",
        "expected_behavior": conclusion,
        "oracle_kind": kind,
        "references": refs,
        "shared_helper_evidence": "reviewed-functions.json",
        "assertion_policy": (
            "Default eligibility requires a fresh same-source/settings green baseline, actual designated call AssertionError or DID NOT RAISE, zero import/collection/setup errors, exact imported origins and byte-exact restores. Empty marker lists do not accept arbitrary failures. This review does not change the driver or grant exceptions."
        ),
        "semantic_policy_review_required": number in HOLDS,
        "potential_outcome_is_not_an_import_or_infrastructure_classification": number in HOLDS,
        "fresh_kill_credit": 0,
    }
    row["disposition"] = (
        "BLOCKED for declared semantic call/expression/pytest.fail policy review; exact baseline fixture and source flow retained. No source, test, selector or classifier change. "
        if number in HOLDS else
        "C3 manual current-source oracle/control-flow review completed: READY eligibility only, not a baseline, actual kill or phase acceptance. "
    ) + conclusion
    row["extension_v2_evidence"] = {
        "review": "review.json", "prior_pack": str(PRIOR / "catalogue.json"),
        "prior_pack_sha256": PINNED_INPUTS[PRIOR / "catalogue.json"],
        "reused_exact_static_edit_compile_proof": True,
        "new_mutant_compile_or_execution": False,
        "current_anchor_first_line": anchor_line,
        "current_anchor_last_line": anchor_line + row["application"]["old"].count("\n") - 1,
    }
    batch_review.append({
        "id": row["id"], "origin_id": old_id, "status": row["status"],
        "path": row["path"], "scope": row["application"]["scope"],
        "anchor_first_line": anchor_line, "oracle_kind": kind,
        "primary_nodes": row["primary_nodes"], "conclusion": conclusion,
    })

# Preserve every non-C3 row structurally, including all previous READY rows,
# unresolved mapping blockers and the41 excluded metadata-only witnesses.
for before, after in zip(original["mutations"], pack["mutations"], strict=True):
    if not before["origin"]["id"].startswith("C3-"):
        assert before == after, before["id"]
    else:
        for field in ("id", "origin", "legacy_table", "legacy_status", "path", "base_sha256", "candidate_mutant_sha256", "application", "current_static_edit_review", "primary_nodes", "tests", "root_static_mapping_preserved"):
            assert before[field] == after[field], (before["id"], field)
assert len(batch_review) == 31
counts = dict(Counter(row["status"] for row in pack["mutations"]))
assert counts == {"READY": 37, "BLOCKED": 472}, counts
assert len(pack["mutations"]) == 509
pack.update({
    "pack_id": "r11-reviewed-extension-v2-c3",
    "status": "BOUNDED_C3_STATIC_ORACLE_EXTENSION_NOT_EXECUTED_NOT_COMPLETE",
    "prior_review_sha256": PINNED_INPUTS[PRIOR / "review.json"],
    "prior_catalogue_sha256": PINNED_INPUTS[PRIOR / "catalogue.json"],
    "manual_original_rows_reviewed": 42,
    "new_manual_original_rows_reviewed": 31,
    "remaining_original_rows_not_manually_reviewed": 426,
    "reviewed_semantic_policy_holds": [f"H4-R11-C3-M{n}" for n in sorted(HOLDS)],
})
write("catalogue.json", pack)
write("reviewed-functions.json", {
    "schema": "h4-static-oracle-function-index-v1",
    "source_head": HEAD,
    "manual_read_means_current_body_and_relevant_call_order_not_execution": True,
    "primaries": list(primary_refs.values()),
    "shared_helpers_and_data_models": helper_refs,
    "module_assignment_fixtures_read": [
        {"path": "tests/unit/risk/test_virtual_account.py", "names": ["_UNSOUND_ROWS", "_FORGED_GENESES"], "file_sha256": USED_PINS["tests/unit/risk/test_virtual_account.py"]},
    ],
})


def source_excerpt(path: str, qualified: str, needle: str | None = None) -> dict:
    """Save pinned semantic witness text, without importing the source module."""
    node = definition(path, qualified)
    text = TEXT[path]
    lines = text.splitlines(keepends=True)
    first, last = node.lineno, node.end_lineno
    if needle is not None:
        found = [i for i in range(first - 1, last) if needle in lines[i]]
        assert len(found) == 1, (path, qualified, needle, found)
        first = max(node.lineno, found[0] - 2 + 1)
        last = min(node.end_lineno, found[0] + 4 + 1)
    return {
        "path": path, "qualified_name": qualified, "file_sha256": USED_PINS[path],
        "first_line": first, "last_line": last,
        "source": "".join(lines[first - 1:last]),
    }


domain_path = "src/trader_domain/virtual_account.py"
owner_path = "src/trader/risk/virtual_account.py"
guard_path = "src/trader/risk/paper_guard.py"
native_path = "tests/unit/ctl/test_native_guard_policy_binding.py"
virtual_test_path = "tests/unit/risk/test_virtual_account.py"
policy_details = {
    1: {
        "expected_valid_api": "Every sequential simulation commit binds using facts of its own new root.",
        "potential_semantic_outcome": "pytest.fail explicit commit-refused assertion; not DID NOT RAISE and not an import/infrastructure label.",
        "path": [source_excerpt(native_path, "_bound"), source_excerpt(guard_path, "PaperGuardOwner._check_guard_model", "or declared != encode(owned_facts)"), source_excerpt(guard_path, "PaperGuardOwner._check_guard_model", "origin.virtual_account_hash != owned_origin.virtual_account_hash")],
    },
    13: {
        "expected_valid_api": "A valid initialized account read1ms before genesis within clock tolerance returns None.",
        "potential_semantic_outcome": "Raw ValueError from _read_time after account's removed pre-genesis boundary, before the None assertion compares.",
        "path": [source_excerpt(owner_path, "VirtualAccount.account"), source_excerpt(domain_path, "virtual_account_state"), source_excerpt(domain_path, "_read_time")],
    },
    16: {
        "expected_valid_api": "Accept the valid isolated ETHUSDT SHORT entry2500/loss-side stop2600 before testing invalid profit-side stops.",
        "potential_semantic_outcome": "Raw ValueError at VirtualStaticPosition.__post_init__ loss-side guard during the valid initial constructor call.",
        "path": [source_excerpt(virtual_test_path, "_short_held"), source_excerpt(domain_path, "VirtualStaticPosition.__post_init__", "long = held.direction is PositionDirection.LONG")],
    },
    22: {
        "expected_valid_api": "A valid PAPER copied SBOX_LAST canary commit binds; forged CIJ provenance remains independently refused.",
        "potential_semantic_outcome": "pytest.fail explicit commit-refused assertion reached by _bound after a valid SBOX commit is wrongly refused.",
        "path": [source_excerpt(native_path, "_bound"), source_excerpt(guard_path, "PaperGuardOwner._check_guard_model", "_declared_canary(facts, origin)"), source_excerpt(guard_path, "PaperGuardOwner._check_guard_model", "origin.canary_source is not owned_origin.canary_source")],
    },
    31: {
        "expected_valid_api": "PaperAccount carries the same valid static row into derived risk facts and open_count1.",
        "potential_semantic_outcome": "IndexError evaluating venue.positions[0] within the unchanged USD risk assertion; another retained primary has a direct open_count assertion. No selector removal or automatic credit.",
        "path": [source_excerpt(domain_path, "_paper_account"), source_excerpt(virtual_test_path, "test_static_usd_m_row_appears_in_account_guard_facts_and_book_exposures", "Fraction(venue.positions[0].x_pos_usd)")],
    },
}
for number, details in policy_details.items():
    details["id"] = f"H4-R11-C3-M{number}"
    details["current_driver_disposition"] = "BLOCKED_PENDING_ROOT_SEMANTIC_POLICY_REVIEW"
    details["baseline_fixture_and_call_source"] = [
        source_excerpt(ref["path"], ref["qualified_name"])
        for ref in rows[f"C3-M{number}"]["primary_causal_review"]["references"]
    ]
    details["actual_native_baseline_or_mutant_executed_in_this_review"] = False
write("policy-review-holds.json", {
    "schema": "h4-static-semantic-call-policy-witnesses-v1",
    "source_head": HEAD, "source_manifest_sha256": PINNED_INPUTS[ARCHIVE / "manifest.json"],
    "static_potential_paths_only_not_actual_outcomes": True,
    "classifier_changed": False, "tests_or_selectors_changed": False,
    "root_policy_instruction": "Preserve valid-call semantic exceptions with exact provenance; do not call them import/infrastructure faults. Default strict driver remains unchanged, so these rows stay BLOCKED until separately reviewed.",
    "rows": list(policy_details.values()),
})
review = {
    "schema": "h4-r11-bounded-static-extension-v2",
    "status": "FROZEN_BOUNDED_C3_REVIEW_26_ELIGIBLE_FIVE_SEMANTIC_POLICY_HOLDS",
    "source_head": HEAD, "source_files": 1257,
    "source_manifest_sha256": PINNED_INPUTS[ARCHIVE / "manifest.json"],
    "source_archive_sha256_reused": original["source_archive_sha256"],
    "catalogue_sha256": digest(OUT / "catalogue.json"),
    "new_original_rows_reviewed": 31,
    "new_READY_eligibility_only": 26,
    "new_reviewed_policy_holds": 5,
    "original_rows_manually_reviewed_total": 42,
    "unreviewed_original_rows_remaining": 426,
    "statuses": counts, "inventory_rows_not_fresh_mutant_count": 509,
    "original_rows": 468, "preserved_historical_exclusion_metadata_witnesses": 41,
    "preserved_prior_C2_ready_without_re_review": 11,
    "preserved_mapping_blockers": {"anchor_problems": 5, "selector_problems": 6},
    "batch": batch_review,
    "source_and_test_pins": USED_PINS,
    "original_inputs_sha256": {str(p.resolve()): expected for p, expected in PINNED_INPUTS.items()},
    "first_pass_compile_and_candidate_hash_proofs_reused_not_repeated": True,
    "non_C3_rows_exactly_preserved": True,
    "C3_original_anchors_tests_and_provenance_exactly_preserved": True,
    "fresh_kill_credit": 0, "baseline_green_claim": False, "acceptance_complete": False,
    "tests_started": 0, "project_imports": 0, "mutant_executions": 0, "Docker_calls": 0,
    "next_steps": [
        "Root reviews the five explicit semantic call/expression/pytest.fail policy holds without conflating them with import/infrastructure faults; no automatic credit or test rewrite.",
        "Review the426 genuinely unreviewed original rows in later coherent bounded groups; preserve the five anchor, six selector and41 historical-exclusion blockers.",
        "Only after native release: same-source/settings green baselines, actual named-call causal outcomes, imported origin pins and exact restoration. This static review grants no fresh kill or H4 completion credit.",
    ],
}
assert all(digest(path) == expected for path, expected in PINNED_INPUTS.items())
assert all(digest(SOURCE / name) == pin for name, pin in USED_PINS.items())
review["original_inputs_and_relevant_current_pins_unchanged"] = True
write("review.json", review)
(OUT / "README.md").write_text(
    "# R11 bounded C3 extension — static only\n\n"
    "The original first-pass catalogue and receipts remain untouched. This new clone preserves all509 inventory rows (468 original mutations plus41 blocked historical-exclusion metadata witnesses).\n\n"
    "Actual current C3 primary functions and relevant helper ordering were read once. Of31 newly reviewed rows,26 are READY eligibility only and5 remain BLOCKED for semantic policy review: C3-M1/M22 report valid-commit refusal through pytest.fail; C3-M13/M16 can raise raw ValueError on valid API inputs; C3-M31 can raise IndexError while evaluating an existing assertion. These are semantic call/assertion witnesses, not import or infrastructure classifications. No policy is widened here.\n\n"
    "Totals:37 eligible (11 prior C2 preserved plus26 C3),472 blocked;426 original rows remain unreviewed. All5 known anchor and6 selector problems and41 historical exclusions are retained. No test, source import, mutant, Docker or Git action occurred. Prior static compile/edit proofs were reused, not repeated.\n\n"
    "`review.json` records per-row reasoning and pins; `reviewed-functions.json` records exact definition/AST hashes and original assertion/raises/fail lines. `catalogue.json` is eligibility metadata, never a fresh kill table or phase acceptance.\n",
    encoding="utf-8",
)
files = ["inspect_batch.py", "build_extension.py", "catalogue.json", "reviewed-functions.json", "policy-review-holds.json", "review.json", "README.md"]
write("pack-finalization.json", {
    "status": "FROZEN_BOUNDED_C3_EXTENSION_INCOMPLETE_NATIVE_PENDING",
    "source_head": HEAD, "source_files": 1257,
    "files_sha256": {name: digest(OUT / name) for name in files},
    "READY_eligibility_only": 37, "new_READY_eligibility_only": 26, "BLOCKED": 472,
    "new_policy_holds": 5, "unreviewed_original_rows_remaining": 426,
    "original_inputs_unchanged": True, "source_and_test_pins_unchanged": True,
    "tests_started": 0, "project_imports": 0, "mutant_executions": 0,
    "Docker_calls": 0, "fresh_kill_credit": 0, "acceptance_complete": False,
})
print(json.dumps({"status": review["status"], "new_eligible": 26, "new_policy_holds": 5, "remaining_unreviewed_original_rows": 426, "catalogue_sha256": digest(OUT / "catalogue.json"), "review_sha256": digest(OUT / "review.json"), "finalization_sha256": digest(OUT / "pack-finalization.json")}, sort_keys=True))
