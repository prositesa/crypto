"""Read-only tracked fixture audit; writes only its bounded cache receipt."""

import ast
import copy
import hashlib
import json
import subprocess
from pathlib import Path

root = Path("C:/Users/NSDAA/CRYPTO")
cache = root / ".cache/p4-impl/R11/resume-20261019/mapped-economics-v1"
path = "tests/unit/risk/test_verify_independence.py"
claim = "1232a1b9f28c52a3db601e54ff8c5330dbdb9e27"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=root)


before_bytes = git("show", f"{claim}:{path}")
after_bytes = (root / path).read_bytes()
before = ast.parse(before_bytes.decode())
after = ast.parse(after_bytes.decode())
pruned = copy.deepcopy(after)
function_name = "test_coin_wallet_k_consumes_account_headroom_without_reducing_trade_budget"
target = next(node for node in pruned.body if isinstance(node, ast.FunctionDef) and node.name == function_name)
matches = []
for node in ast.walk(target):
    if isinstance(node, ast.Dict):
        for index, key in enumerate(node.keys):
            if isinstance(key, ast.Constant) and key.value == "coin_mappings":
                matches.append((node, index))
assert len(matches) == 1
node, index = matches[0]
added = node.values[index]
expected = ast.parse(
    "(*inputs.coin_mappings, CoinMappingFacts(venue=inverse.venue, symbol=inverse.symbol, "
    "match=CoinMatch.MATCHED, coin='BTC', multiplier=D(1), "
    "reference_symbol=intent.reference_symbol, as_of_ms=NOW_UTC_NS // 1_000_000),)",
    mode="eval",
).body
assert ast.dump(added) == ast.dump(expected)
del node.keys[index]
del node.values[index]
assert ast.dump(pruned) == ast.dump(before)

old_asserts = [ast.dump(n) for n in ast.walk(before) if isinstance(n, ast.Assert)]
new_asserts = [ast.dump(n) for n in ast.walk(after) if isinstance(n, ast.Assert)]
assert old_asserts == new_asserts
diff = git("diff", "--numstat", claim, "--", path).decode().strip()
assert diff.split("\t")[:2] == ["12", "0"]
head = git("rev-parse", "HEAD").decode().strip()
assert subprocess.run(["git", "merge-base", "--is-ancestor", claim, head], cwd=root).returncode == 0

pins = json.loads((cache / "verifier-before.json").read_text())
current_sha = hashlib.sha256(after_bytes).hexdigest()
assert pins["pins"][path] == current_sha
green = json.loads((cache / "verifier-green-root-audit.json").read_text())
run = root / ".cache/linux-gate/R11-MAPPED-ECONOMICS/run-0003"
for name, digest in green["rawSha256"].items():
    assert hashlib.sha256((run / name).read_bytes()).hexdigest() == digest
assert green["verdict"] == "GREEN"
assert green["allPinnedBytesUnchanged"] is True
assert green["steps"]["pytest-B"]["report"]["outcomes"] == {"passed": 14}
red = json.loads((cache / "focused-red-root-audit.json").read_text())
assert red["steps"]["pytest-B"]["report"]["outcomes"] == {"failed": 1, "passed": 2980}

counterfactual = json.loads((cache / "independent-underlying-counterfactual-actual.json").read_text())
assert counterfactual["baseline_verified"] is True
assert counterfactual["one_step_over_original_limit_verified"] is False
assert counterfactual["same_candidate_only_underlying_limit_relieved_verified"] is True
assert counterfactual["changed_economic_limit_fields"] == ["max_underlying_notional_fraction"]

receipt = {
    "schema": "same-r11-independent-fixture-amendment-audit-v1",
    "reviewer": "Codex multiplier_review subagent, session 01a15df5-6257-7fc3-afe6-b80353d44d12",
    "scope": "Read-only git/AST/retained-evidence audit; no tracked edit, pytest, branch, router or account action.",
    "claim_commit": claim,
    "observed_head": head,
    "path": path,
    "diff": {"added_lines": 12, "removed_lines": 0},
    "current_sha256": current_sha,
    "claim_blob_sha256": hashlib.sha256(before_bytes).hexdigest(),
    "ast_equal_after_removing_exact_added_mapping_key": True,
    "all_original_assertions_identical": True,
    "assertions_count": len(old_asserts),
    "no_prior_gate_or_oracle_change": True,
    "mapping_matches_actual_fixture": {
        "fixture": "make_coin_m_spec() with no overrides; input_support.py:136-160",
        "key": "COIN_M:BTCUSD_PERP (uses actual inverse.venue and inverse.symbol)",
        "coin": "BTC; original spec_fields base_asset BTC; coin pool and reservation margin BTC",
        "multiplier": "Decimal(1), the native supported inverse unit",
        "reference": "intent.reference_symbol; original _case and support.make_intent reference BTCUSDT",
        "observed_time": "NOW_UTC_NS // 1_000_000; same fixture observation instant as the rest of the inputs",
        "existing_mappings": "Preserved by *inputs.coin_mappings; no replacement or fallback",
    },
    "regression_reason": "Existing inverse reservation introduced a new consumed instrument without its mapping. The tightened raw gate correctly rejected it. Adding the precise matching fixture fact restores required coverage and preserves the original K > 4000 oracle and expected True/False boundary.",
    "retained_linux_evidence": {
        "red": "run-0002: 2980 passed / 1 failed; original failure preserved",
        "green": "run-0003: 14 passed / 0 deselected; Python 3.14.8",
        "current_target_matches_green_before_launch_pin": True,
        "raw_log_and_summary_hashes_rechecked": True,
        "root_all961_pinned_bytes_stable": True,
        "scope_limit": "This audit verifies retained log/receipt hashes and target pin, not an independent full-suite rerun.",
    },
    "counterfactual_receipt_observed": {
        "path": "independent-underlying-counterfactual-actual.json",
        "baseline": True,
        "one_grid_step_over_original_limit": False,
        "same_candidate_with_only_underlying_limit_relieved": True,
        "only_economic_limit_changed": "max_underlying_notional_fraction",
        "scope": "Read the retained actual root-produced JSON; did not execute this helper or alter tracked tests/limits.",
    },
    "conclusion": "CLOSED: additive fixture completeness repair only, no assertion, gate, threshold, independent verification or oracle weakening.",
}
out = cache / "independent-fixture-amendment-review-01a15df5.json"
assert not out.exists()
out.write_text(json.dumps(receipt, indent=2) + "\n")
print(json.dumps({"receipt": str(out), "conclusion": receipt["conclusion"], "sha256": hashlib.sha256(out.read_bytes()).hexdigest()}))
