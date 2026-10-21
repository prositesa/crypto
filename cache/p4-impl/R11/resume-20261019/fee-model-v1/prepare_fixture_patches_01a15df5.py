"""CACHE ONLY concrete fixture candidates/diffs; no product imports or tracked writes."""

import ast
import difflib
import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = ROOT / ".cache/p4-impl/R11/resume-20261019/fee-model-v1"
DESTINATION = HERE / "test-candidates"
FREEZE = ROOT / ".cache/p4-impl/R11/resume-20261019/dry-run-v1/fullgate-before.json"


def sha(value):
    return hashlib.sha256(value).hexdigest()


def candidate(relative, old, new):
    path = DESTINATION / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    ast.parse(new)
    path.write_bytes(new.encode("utf-8"))
    patch = "".join(difflib.unified_diff(old.splitlines(keepends=True), new.splitlines(keepends=True), fromfile="a/" + relative, tofile="b/" + relative))
    return patch, {"candidate": str(path), "sha256": sha(path.read_bytes()), "bytes": len(path.read_bytes())}


def main():
    freeze = json.loads(FREEZE.read_bytes())
    receipt = {}
    patches = []
    relative = "tests/unit/risk/test_owned_account_source.py"
    original = (ROOT / relative).read_bytes()
    assert sha(original) == freeze["pins"][relative]
    old = original.decode("utf-8").replace("\r\n", "\n")
    tree = ast.parse(old)
    name = "test_genuine_entry_uses_actual_genesis_states_and_does_not_double_debit_h1"
    definition = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == name)
    assert definition.end_lineno is not None
    lines = old.splitlines(keepends=True)
    new_definition = '''def test_genuine_genesis_without_configuration_refuses_executable_entry() -> None:
    """Genesis alone supplies no active fee owner; positive cash oracle moved to native wiring."""
    world = pending_world()
    receipt = world.initialize().receipt
    child = world.repo._capture_root().books[RiskBook.PAPER].virtual
    case = _bound_case(world)
    unit = _unit(world.repo, case)
    assert unit.answer.approval is not None
    assert world.repo.paper_configuration(RiskBook.PAPER) is None
    root, projection = world.repo._capture_root(), world.projection()
    with pytest.raises(InvalidCommit, match="actual configured fees"):
        world.repo.commit(unit)
    assert world.repo._capture_root() is root
    assert world.projection() == projection
    assert world.repo.lookup(unit.request) is None
    account = world.owner.account(RiskBook.PAPER, VenueId.BINANCE)
    assert account is not None
    assert account.pools[0].available_balance == 10_000
    assert world.owner.capture() == receipt
    assert receipt.genesis.paper_account.venues[0].pending_entries == ()
    assert world.repo._capture_root().books[RiskBook.PAPER].virtual is child
    world.clock.forbid = True
    duplicate = world.owner.initialize()
    assert isinstance(duplicate, VirtualGenesisCommitted)
    assert duplicate.duplicate
    assert duplicate.receipt == receipt
    assert _snapshot(world.repo).ledger == empty_ledger(RiskBook.PAPER)
'''
    new = "".join(lines[:definition.lineno - 1]) + new_definition + "".join(lines[definition.end_lineno:])
    # Every other original definition retains its complete AST, not merely assertions.
    before = [ast.dump(node) for node in tree.body if node is not definition]
    after = [ast.dump(node) for node in ast.parse(new).body if not isinstance(node, ast.FunctionDef) or node.name != "test_genuine_genesis_without_configuration_refuses_executable_entry"]
    assert before == after
    patch, evidence = candidate(relative, old, new)
    evidence.update({"original_sha256": sha(original), "all_other_original_definitions_ast_exact": True,
                     "replaced_test": name, "new_negative_test": "test_genuine_genesis_without_configuration_refuses_executable_entry",
                     "positive_oracles_migrated_to": "tests/unit/ctl/test_paper_fee_wiring.py::test_genuine_configured_entry_preserves_original_no_double_debit_oracles"})
    receipt[relative] = evidence
    patches.append(patch)

    relative = "tests/unit/ctl/test_stage_a_wiring.py"
    original = (ROOT / relative).read_bytes()
    assert sha(original) == freeze["pins"][relative]
    old = original.decode("utf-8").replace("\r\n", "\n")
    new = old.replace("from trader_domain.risk_intent import RiskBook, TradeIntent\n", "from trader_domain.risk_inputs import FeeRates\nfrom trader_domain.risk_intent import RiskBook, TradeIntent\n", 1)
    old_block = '''    now = -(-account.as_of_utc_ns // NS_PER_MS) * NS_PER_MS
    case = retimed_entry_case(_case(), now_utc_ns=now)
    state = next(item for item in snapshot.states if item.scope == case[3].scope)
    bound = (
        case[0],
        case[1].model_copy(update={"accounts": (account,)}),
        case[2],
        state,
        *case[4:],
    )
'''
    new_block = '''    configuration = world.runtime.configuration
    assert configuration is not None
    activation = configuration.capture().activation
    assert activation is not None
    original_t = activation.final_time.activation_utc_ns
    now = -(-max(account.as_of_utc_ns, original_t) // NS_PER_MS) * NS_PER_MS
    case = retimed_entry_case(_case(), now_utc_ns=now)
    state = next(item for item in snapshot.states if item.scope == case[3].scope)
    fees: list[FeeRates] = []
    for original in case[1].fees:
        selected = configuration.fee_rates(original.key)
        assert selected is not None
        assert selected.as_of_utc_ns == original_t
        fees.append(selected)
    assert case[5].gate_policy is not None
    policy = replace(
        case[5],
        paper_fee_selection=activation.payload.selection,
        paper_fee_effective_at_utc_ns=original_t,
        gate_policy=replace(case[5].gate_policy, fee_max_age_ns=None),
    )
    bound = (
        case[0],
        case[1].model_copy(update={"accounts": (account,), "fees": tuple(fees)}),
        case[2],
        state,
        case[4],
        policy,
    )
'''
    assert new.count(old_block) == 1
    new = new.replace(old_block, new_block, 1)
    assert new != old
    before_tree, after_tree = ast.parse(old), ast.parse(new)
    chosen = "test_native_stage_a_collects_candidate_and_genuine_retained_reservation_keys"
    before_defs = {node.name: ast.dump(node) for node in before_tree.body if isinstance(node, ast.FunctionDef | ast.ClassDef) and node.name != chosen}
    after_defs = {node.name: ast.dump(node) for node in after_tree.body if isinstance(node, ast.FunctionDef | ast.ClassDef) and node.name != chosen}
    assert before_defs == after_defs
    before_test = next(node for node in before_tree.body if isinstance(node, ast.FunctionDef) and node.name == chosen)
    after_test = next(node for node in after_tree.body if isinstance(node, ast.FunctionDef) and node.name == chosen)
    original_assertions = [ast.dump(node) for node in ast.walk(before_test) if isinstance(node, ast.Assert)]
    new_assertions = [ast.dump(node) for node in ast.walk(after_test) if isinstance(node, ast.Assert)]
    assert all(assertion in new_assertions for assertion in original_assertions)
    patch, evidence = candidate(relative, old, new)
    evidence.update({"original_sha256": sha(original), "all_other_original_definitions_ast_exact": True,
                     "all_original_target_test_assertions_ast_retained": True,
                     "only_synthetic_fixture_time_rebuilt": True, "source_rates_and_T_unchanged": True})
    receipt[relative] = evidence
    patches.append(patch)
    patch_path = HERE / "existing-fixture-migrations-01a15df5.patch"
    patch_path.write_bytes("\n".join(patches).encode("utf-8"))
    receipt["patch"] = {"path": str(patch_path), "sha256": sha(patch_path.read_bytes())}
    receipt["scope"] = "cache-only candidates/AST review; no product imports, source mutations or executed tests"
    receipt_path = HERE / "existing-fixture-migrations-review-01a15df5.json"
    receipt_path.write_bytes((json.dumps(receipt, indent=2) + "\n").encode("ascii"))
    print(json.dumps({"receipt": str(receipt_path), "sha256": sha(receipt_path.read_bytes()), "patch_sha256": sha(patch_path.read_bytes())}))


if __name__ == "__main__":
    main()
