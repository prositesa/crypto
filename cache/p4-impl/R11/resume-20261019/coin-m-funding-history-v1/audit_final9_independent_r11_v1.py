"""Independent cache artifact/AST review; never imports product or reruns tools."""

import ast
from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def tree(path):
    return ast.parse(path.read_bytes())


def dump(node):
    return ast.dump(node, include_attributes=False)


packet_path = HERE / "candidate-packet-v6.json"
assert sha(packet_path) == "45961760c713e68ee8b579adc336f28280e37f999ce13b8ec8e11b5618e13cb2"
p = read(packet_path)
assert len(p["evidence_pins"]) == 235
for name, expected in p["evidence_pins"].items():
    path = HERE / name
    assert path.resolve().is_relative_to(HERE) and sha(path) == expected, name
assert len(p["external_pins"]) == 7
for name, expected in p["external_pins"].items():
    assert sha(ROOT / name) == expected, name
assert sha(HERE / "root-cache-scope.json") == p["root_scope_sha256"] == "312fc8f6d9aa3b0bc5a17c17bdbdab9740130dc00fb105a532b06b2b376c5684"
source = HERE / p["source"]
pins = p["candidate_pins"]
assert len(pins) == 9 and set(pins) == set(p["paths9"])
assert {x.relative_to(source).as_posix(): sha(x) for x in source.rglob("*.py")} == pins
for name, expected in p["base_preimages_unchanged_now"].items():
    if expected is None:
        assert not (ROOT / name).exists()
    else:
        assert sha(ROOT / name) == sha(HERE / "preimages" / name) == expected
assert len(p["selective_original_dependencies_unchanged_now"]) == 13
for row in p["selective_original_dependencies_unchanged_now"]:
    assert sha(ROOT / row["path"]) == row["sha256"]
prod4 = {name: digest for name, digest in pins.items() if name.startswith("src/")}
assert len(prod4) == 4 and all(sha(HERE / "candidates-v4" / name) == digest for name, digest in prod4.items())

removed_imports = {
    "src/trader/adapters/binance/market_client.py": {"COIN_M_FUNDING_HISTORY", "START_TIME_PARAM", "parse_coin_m_funding_history", "FundingHistoryPage", "FundingHistoryRequest"},
    "src/trader/adapters/binance/parse_market_rest.py": {"cast", "FundingHistoryPage", "FundingHistoryRequest", "FundingHistoryRow"},
    "tests/unit/binance_market/test_market_endpoints.py": {"COIN_M_FUNDING_HISTORY"},
}
inverse = []
for name, expected in p["base_preimages_unchanged_now"].items():
    if expected is None:
        continue
    old, current = tree(ROOT / name), tree(source / name)
    normalized = deepcopy(current)
    removed = []
    for node in list(normalized.body):
        if isinstance(node, ast.ImportFrom):
            keep = []
            for alias in node.names:
                if alias.name in removed_imports.get(name, set()):
                    removed.append(alias.name)
                else:
                    keep.append(alias)
            node.names = keep
            if not keep:
                normalized.body.remove(node)
    assert set(removed) == removed_imports.get(name, set())
    if name == "src/trader/adapters/binance/market_client.py":
        before = next(x for x in old.body if isinstance(x, ast.ClassDef) and x.name == "BinanceMarketClient")
        after = next(x for x in normalized.body if isinstance(x, ast.ClassDef) and x.name == before.name)
        methods = [x for x in after.body if isinstance(x, ast.AsyncFunctionDef) and x.name == "fetch_coin_m_funding_history"]
        assert len(methods) == 1
        after.body.remove(methods[0])
        assert dump(before) == dump(after)
    elif name == "src/trader/adapters/binance/parse_market_rest.py":
        additions = [x for x in normalized.body if isinstance(x, ast.FunctionDef) and x.name in {"_funding_history_row", "parse_coin_m_funding_history"}]
        assert len(additions) == 2
        normalized.body = [x for x in normalized.body if x not in additions]
    elif name == "src/trader/adapters/binance/market_endpoints.py":
        additions = [x for x in normalized.body if isinstance(x, ast.AnnAssign) and isinstance(x.target, ast.Name) and x.target.id in {"START_TIME_PARAM", "COIN_M_FUNDING_HISTORY"}]
        assert len(additions) == 2
        normalized.body = [x for x in normalized.body if x not in additions]
        endpoint_tuples = [x for x in ast.walk(normalized) if isinstance(x, ast.Tuple) and any(isinstance(v, ast.Name) and v.id == "COIN_M_FUNDING_HISTORY" for v in x.elts)]
        assert len(endpoint_tuples) == 1
        endpoint_tuples[0].elts = [x for x in endpoint_tuples[0].elts if not isinstance(x, ast.Name) or x.id != "COIN_M_FUNDING_HISTORY"]
        exports = next(x.value for x in normalized.body if isinstance(x, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__all__" for t in x.targets))
        assert sum(isinstance(x, ast.Constant) and x.value in {"COIN_M_FUNDING_HISTORY", "START_TIME_PARAM"} for x in exports.elts) == 2
        exports.elts = [x for x in exports.elts if not isinstance(x, ast.Constant) or x.value not in {"COIN_M_FUNDING_HISTORY", "START_TIME_PARAM"}]
    elif name == "tests/unit/binance_market/test_market_endpoints.py":
        addition = next(x for x in normalized.body if isinstance(x, ast.FunctionDef) and x.name == "test_coin_m_funding_history_is_one_explicit_ordinary_weight_one_read")
        normalized.body.remove(addition)
    else:
        literal = "/dapi/v1/fundingRate" if name.endswith("test_scope_law.py") else "fetch_coin_m_funding_history"
        sets = [x for x in ast.walk(normalized) if isinstance(x, ast.Set) and any(isinstance(v, ast.Constant) and v.value == literal for v in x.elts)]
        assert len(sets) == (2 if name.endswith("test_scope_law.py") else 1)
        for item in sets:
            item.elts = [x for x in item.elts if not isinstance(x, ast.Constant) or x.value != literal]
    assert dump(old) == dump(normalized), name
    old_asserts = Counter(dump(x) for x in ast.walk(old) if isinstance(x, ast.Assert))
    normalized_asserts = Counter(dump(x) for x in ast.walk(normalized) if isinstance(x, ast.Assert))
    assert old_asserts == normalized_asserts
    inverse.append({"path": name, "whole_module_inverse_exact": True, "old_assert_count": sum(old_asserts.values()), "normalized_AST_sha256": hashlib.sha256(dump(normalized).encode()).hexdigest()})
assert len(inverse) == 6

fixture = tree(source / "tests/unit/binance_market/test_coin_m_funding_history.py")
capture = deepcopy(next(x.value for x in fixture.body if isinstance(x, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "CAPTURE" for t in x.targets)))
class NativeSymbolLiteral(ast.NodeTransformer):
    def visit_Name(self, node):
        assert node.id == "SYMBOL"
        return ast.Constant(value="BTCUSD_PERP")
captured_rows = ast.literal_eval(NativeSymbolLiteral().visit(capture))
assert list(captured_rows) == read(ROOT / ".cache/design/coinm/out/22_fundingRate_perp.json")
assert read(ROOT / ".cache/design/coinm/out/23_fundingRate_dlv.json") == []
utility = ROOT / ".cache/p4-impl/R11/resume-20261019/minimum-feasibility-v1/audit_combined_full_01a16039.py"
assert sha(utility) == "58fb83307bca1b3b88114d7e4a06b097da2b22f26cf7ed24c658e6edd8ed3814"
count_cases = runpy.run_path(str(utility), run_name="AST_forecast_only")['count_cases']
forecasts = {}
for name, count in (("tests/unit/domain/test_funding_history.py", 84), ("tests/unit/binance_market/test_coin_m_funding_history.py", 77)):
    assert count_cases(source / name) == (count, [])
    forecasts[name] = {"families": sum(isinstance(x, ast.FunctionDef) and x.name.startswith("test_") for x in tree(source / name).body), "forecast_only": count}
assert [forecasts[x]["families"] for x in forecasts] == [20, 25]

ruff_path = HERE / "statics-v6-final/receipt.json"
ruff = read(ruff_path)
assert ruff["functional_runtime"] is False and len(ruff["tools"]) == 18
assert sha(HERE / "check_final_ruff_v6.py") == ruff["helper_sha256"]
assert Counter((r["path"], r["action"]) for r in ruff["tools"]) == Counter((name, action) for name in pins for action in ("check", "format"))
for row in ruff["tools"]:
    assert row["exit"] == 0 and row["sha256"] == pins[row["path"]]
    assert row["command"][-3:] == ["--stdin-filename", row["path"], "-"]
    assert "--fix" not in row["command"] and "--no-cache" in row["command"]
    for channel in ("stdout", "stderr"):
        assert sha(ruff_path.parent / row[channel]) == row[channel + "_sha256"]
    assert (ruff_path.parent / row["stderr"]).read_bytes() == b""
mypy_path = HERE / "mypy-v6-final/receipt.json"
mypy = read(mypy_path)
assert mypy["exit"] == 0 and mypy["functional_runtime"] is False and mypy["candidate"] == pins
assert len(mypy["pins"]) == 153 and mypy["command"][-9:] == sorted(pins)
assert "--strict" in mypy["command"] and "--follow-imports=silent" in mypy["command"]
assert sha(HERE / "run_static_closure.py") == mypy["helper_sha256"]
closure = mypy_path.parent / "closure"
for name, record in mypy["pins"].items():
    assert sha(closure / name) == record["sha256"]
    if record["candidate"]:
        assert pins[name] == record["sha256"]
    else:
        assert sha(ROOT / name) == record["actual_preimage"] == record["sha256"]
assert sha(closure / "pyproject.toml") == sha(ROOT / "pyproject.toml") == mypy["pyproject_sha256"]
for channel in ("stdout", "stderr"):
    assert sha(mypy_path.parent / (channel + ".txt")) == mypy[channel + "_sha256"]
assert (mypy_path.parent / "stderr.txt").read_bytes() == b""
assert (mypy_path.parent / "stdout.txt").read_text() == "Success: no issues found in 9 source files\n"
scan_path = HERE / "original-scanners-v6/receipt.json"
scan = read(scan_path)
assert scan["functional_runtime"] is scan["product_imports"] is scan["actual_architecture_acceptance"] is False
assert scan["scanner_exemptions_or_grants"] == [] and len(scan["helper_pins"]) == 7
assert sha(HERE / "run_original_scanners.py") == scan["helper_sha256"]
for name, expected in scan["helper_pins"].items():
    assert sha(ROOT / name) == sha(scan_path.parent / "architecture-helpers" / name) == expected
assert {r["path"]: r["sha256"] for r in scan["targets"]} == prod4
assert all(row["findings"] == [] for row in scan["targets"])

out = {
    "status": "CLEAR_CACHE9_SOURCE_AND_STATIC_ARTIFACTS_FOR_ROOT_ACTUAL_SCOPE_REVIEW_ONLY",
    "reviewer": "/root/r11_feasibility", "packet_sha256": sha(packet_path), "evidence235_external7_original13_checked": True,
    "candidate9_pins": pins, "production4_raw_exact_reviewed_v4": True,
    "own_independent_inverse_whole_module_AST": inverse, "original_MarketClient_class_exact_after_only_new_method_removal": True,
    "read_full_source": "New domain whole body; production3 and old3 test diffs; both NEW tests in full (263+502 lines).",
    "source_findings": [],
    "source_review": [
        "Exact native venue/string/int/Decimal/container checks precede offered protocols; bool/subclasses fail without donor methods. Decimal is finite, digits40 and abs(adjusted)<=30 without scalar reduction or tolerance; direct DTO is intentionally broader than original plain-number wire grammar.",
        "Known wire projection checks ALL native string keys before lookup, ignores extra values without evaluating them, refuses a whole page on malformed known row, preserves arrival order/duplicates/signed zero/scale and opaque rateType. Existing JSON decoder member-key collapse is explicitly outside this projection's evidence.",
        "One identity-pinned unsigned COIN-M /dapi/v1/fundingRate DATA GET weight1 uses original configured ORDINARY cap/shared admission, ban/throttle/refund/no-retry/error pipeline. No UM 5-minute budget, ReadClient/settings/budget/MarketRest protocol change.",
        "Public method constructs explicit request then original query symbol validation before budget/transport; keeps None versus zero and fixed parameter order. Original clock/exchange-now source hooks are not read. Page contains request+rows only, with no invented raw hash/fetched/as_of/current/prediction/coverage/native authority.",
        "NEW test oracles include original captured three rows and delivery-empty literal, exact types before donor protocols, count-before-access, unknown values never called, invalid whole-page refusal, actual original scripted single GET/endpoint identity/shared weight1, two configured caps, original transport refund/rate/ban/no-retry semantics, fixed diagnostics and zero observation-clock calls. They are unexecuted source oracles here."
    ],
    "captured_public_rows3_AST_literal_exact": True, "new_case_static_forecast": forecasts,
    "statics": {"platform": "Windows original tools, not Linux functional gate", "ruff9_check_and_format18_exit0_raw_exact": True, "strict9_follow_imports_silent_exit0_closure153_all_raw_checked": True, "original_HYG_scope_prod4_zero_findings": True, "scanner_helpers7_raw_exact": True, "scanner_grants": [], "ruff_receipt_sha256": sha(ruff_path), "mypy_receipt_sha256": sha(mypy_path), "scanner_receipt_sha256": sha(scan_path)},
    "historical_RED_epochs_preserved": p["epoch_history"],
    "review_operations": "Stdlib AST/hash/artifact inspection only; no functional/tool/scanner rerun, product import, network, exchange, account, actual source/shared docs/memory/Git edits.",
    "actual_adoption": False, "collected_or_executed_cases": 0, "runtime_or_functional_acceptance": False, "whole_or_full_R11_acceptance": False,
    "limits": "Selective original13 and pinned closure153 inspected; no new full-tree/HEAD/SAME2 freeze continuity assertion. Root owns actual claim/adoption/focused suites and combined authoritative whole gate. History facts do not prove semantic completeness, Regular/Special settlement role, latest funding prediction/currentness, coverage, temporal compiler or economic authority.",
    "auditor_sha256": sha(Path(__file__)),
}
target = HERE / "source9-static-independent-peer-r11-v1.json"
assert not target.exists()
target.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"path": target.relative_to(ROOT).as_posix(), "sha256": sha(target), "status": out["status"]}))
