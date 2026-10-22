"""Prepare only five exact match literal repairs; stdlib AST/byte evidence, no runtime."""

import ast
from collections import Counter
from copy import deepcopy
import difflib
import hashlib
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
OUT = HERE / "test-oracle-repair-v1"
TARGET = "tests/unit/binance_market/test_coin_m_funding_history.py"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def dump(node):
    return ast.dump(node, include_attributes=False)


def read(path):
    return json.loads(path.read_bytes())


before = (ROOT / TARGET).read_bytes()
assert digest(before) == "7109a7b4952a83848cc111fe9493efe2ecb1622de17692b8955cb1931e4693eb"
assert not OUT.exists()
rules = [
    ("exceeds requested limit", r"^funding_history:response\?exceeds\?requested\?limit$", 2, "funding_history", "response exceeds requested limit"),
    ("native text keys", r"^funding_history\.row:expected\?native\?text\?keys$", 2, "funding_history.row", "expected native text keys"),
    ("differ from request", r"^funding_history:rows\?differ\?from\?request$", 1, "funding_history", "rows differ from request"),
]
after = before
for old, new, count, _location, _reason in rules:
    old_bytes = ('match="' + old + '"').encode()
    new_bytes = ('match=r"' + new + '"').encode()
    assert after.count(old_bytes) == count
    after = after.replace(old_bytes, new_bytes)
restored = after
for old, new, count, _location, _reason in rules:
    old_bytes = ('match="' + old + '"').encode()
    new_bytes = ('match=r"' + new + '"').encode()
    assert restored.count(new_bytes) == count
    restored = restored.replace(new_bytes, old_bytes)
assert restored == before
old_tree, new_tree = ast.parse(before), ast.parse(after)
normalized = deepcopy(new_tree)
inverse_map = {new: old for old, new, *_rest in rules}
changes = []
for function in normalized.body:
    if not isinstance(function, ast.FunctionDef):
        continue
    for node in ast.walk(function):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        if not isinstance(node.func.value, ast.Name) or node.func.value.id != "pytest" or node.func.attr != "raises":
            continue
        assert node.args and isinstance(node.args[0], ast.Name) and node.args[0].id == "ParseFailure" or not any(k.arg == "match" and isinstance(k.value, ast.Constant) and k.value.value in inverse_map for k in node.keywords)
        for keyword in node.keywords:
            if keyword.arg == "match" and isinstance(keyword.value, ast.Constant) and keyword.value.value in inverse_map:
                current = keyword.value.value
                changes.append({"function": function.name, "line": keyword.value.lineno, "old": inverse_map[current], "new": current})
                keyword.value.value = inverse_map[current]
assert len(changes) == 5
assert dump(normalized) == dump(old_tree)
assert Counter(x["old"] for x in changes) == {old: count for old, _new, count, *_rest in rules}
assert Counter(dump(x) for x in ast.walk(old_tree) if isinstance(x, ast.Assert)) == Counter(dump(x) for x in ast.walk(new_tree) if isinstance(x, ast.Assert))
old_functions = {x.name: x for x in old_tree.body if isinstance(x, ast.FunctionDef)}
new_functions = {x.name: x for x in new_tree.body if isinstance(x, ast.FunctionDef)}
assert old_functions.keys() == new_functions.keys()
assert all([dump(d) for d in old_functions[name].decorator_list] == [dump(d) for d in new_functions[name].decorator_list] for name in old_functions)

raw_path = ROOT / ".cache/linux-gate/R11-FUNDING-HISTORY-FOCUSED/run-0001/pytest-B.log"
assert sha(raw_path) == "232ca70e09e8ef62042a855457d45f08151308080ced59dacf805d491a890ef8"
raw = raw_path.read_text(encoding="utf-8")
record = [json.loads(line.removeprefix("LINUX-GATE-RESULT ")) for line in raw.splitlines() if line.startswith("LINUX-GATE-RESULT ")]
assert len(record) == 1
report = record[0]["steps"]["pytest-B"]["report"]
assert report["exit_status"] == 1 and report["outcomes"] == {"failed": 7, "passed": 442}
assert report["deselected"] == 0 and report["skips"] == {}
selectors = [row["id"] for row in report["failures"]]
assert len(selectors) == len(set(selectors)) == 7
assert set(x.split("::")[1].split("[")[0] for x in selectors) == {x["function"] for x in changes}
assert all(x.startswith(TARGET + "::") for x in selectors)
actual_messages = re.findall(r"Actual message: '([^']+)'", raw)
assert len(actual_messages) == 7
parsing = ROOT / "src/trader/adapters/binance/parsing.py"
assert sha(parsing) == "cca7814bf41bc11c8cb6a48ad297249f7220309712bcb1b538f960d5e80003c1"
parser = ROOT / "src/trader/adapters/binance/parse_market_rest.py"
assert sha(parser) == "0561c549535f73b1ce2ccd83f439fdeb68f0f404c7074f4e9737e53279a01bb2"
sanitizer_tree = ast.parse(parsing.read_bytes())
safe = next(x.value.args[0].value for x in sanitizer_tree.body if isinstance(x, ast.AnnAssign) and isinstance(x.target, ast.Name) and x.target.id == "_SAFE_LOCATION")
cap = next(x.value.value for x in sanitizer_tree.body if isinstance(x, ast.AnnAssign) and isinstance(x.target, ast.Name) and x.target.id == "_FAILURE_TEXT_MAX_CHARS")
assert safe == r"[^A-Za-z0-9_.\[\]-]" and cap == 80
sanitizer_kind = next(x for x in sanitizer_tree.body if isinstance(x, ast.ClassDef) and x.name == "ParseFailure")
sanitizer_init = next(x for x in sanitizer_kind.body if isinstance(x, ast.FunctionDef) and x.name == "__init__")
parser_tree = ast.parse(parser.read_bytes())
sanitized = {}
for old, pattern, count, location, reason in rules:
    origin_calls = [x for x in ast.walk(parser_tree) if isinstance(x, ast.Call) and isinstance(x.func, ast.Name) and x.func.id == "ParseFailure" and len(x.args) == 2 and all(isinstance(v, ast.Constant) for v in x.args) and [v.value for v in x.args] == [location, reason]]
    assert len(origin_calls) == 1
    message = re.sub(safe, "?", location)[:cap] + ":" + re.sub(safe, "?", reason)[:cap]
    assert re.fullmatch(pattern, message)
    assert message in actual_messages
    sanitized[old] = {"actual_sanitized_message": message, "exact_anchored_regex": pattern, "literal_sites": count, "parser_raise_line": origin_calls[0].lineno}
assert set(actual_messages) == {row["actual_sanitized_message"] for row in sanitized.values()}
peer_red = HERE / "funding-focused-independent-completed-audit-linux-01a16039-v1.json"
assert sha(peer_red) == "9bfe670161b73992e601d5bf2490d9d0faea59403170cf0a562f921fa42039b5"
assert read(peer_red)["status"] == "CLOSED_INDEPENDENT_FUNDING_FOCUSED_RED_NO_COMPONENT_OR_WHOLE_ACCEPTANCE"
adoption = read(HERE / "actual15-adoption-and-freeze.json")
other14 = {name: row["candidate_sha256"] for name, row in adoption["paths15"].items() if name != TARGET}
assert len(other14) == 14 and all(sha(ROOT / name) == expected for name, expected in other14.items())

destination = OUT / "candidate" / TARGET
destination.parent.mkdir(parents=True)
destination.write_bytes(after)
(OUT / "original-test.py").write_bytes(before)
diff = "".join(difflib.unified_diff(before.decode().splitlines(True), after.decode().splitlines(True), fromfile=TARGET, tofile="candidate/" + TARGET))
(OUT / "five-match-literals.diff").write_text(diff, encoding="utf-8", newline="")
(OUT / "exact-seven-failed-node-selectors.json").write_text(json.dumps(selectors, indent=2) + "\n", encoding="utf-8")
(OUT / "exact-seven-failed-node-selectors.txt").write_text("\n".join(selectors) + "\n", encoding="utf-8")
proof = {"status": "EXACT_FIVE_MATCH_CONSTANTS_ONLY_INVERSE_WHOLE_AST_AND_BYTES", "original_sha256": digest(before), "candidate_sha256": digest(after), "changes": changes, "inverse_whole_module_AST_exact": True, "reverse_only_five_replacements_recovers_original_bytes_exact": True, "all_assertions_and_decorators_and_parameter_cases_exact": True, "original_assertions": sum(isinstance(x, ast.Assert) for x in ast.walk(old_tree)), "top_level_test_families_unchanged": sum(x.startswith("test_") for x in old_functions), "sanitizer_original_file_sha256": sha(parsing), "sanitizer_original_init_AST_sha256": digest(dump(sanitizer_init).encode()), "original_parser_sha256": sha(parser), "derived_sanitized_messages_and_anchored_regexes": sanitized, "semantic_limit": "Only pytest.raises diagnostic matches change to exact anchored escaped messages already emitted by original sanitizer. Production refusal predicates/errors and test assertions/parameters remain exact. No execution or positive result is inferred."}
(OUT / "inverse-ast-and-byte-proof.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
packet = {"status": "CACHE_ONLY_EXACT_FIVE_DIAGNOSTIC_ORACLE_LITERALS_READY_FOR_ROOT_REVIEW", "author": "/root/r11_feasibility", "target": TARGET, "candidate": destination.relative_to(ROOT).as_posix(), "candidate_sha256": digest(after), "preimage_sha256": digest(before), "exact_failed_cases7": selectors, "source14_unchanged_selective_pins_now": other14, "raw_RED_pins": {raw_path.relative_to(ROOT).as_posix(): sha(raw_path), peer_red.relative_to(ROOT).as_posix(): sha(peer_red)}, "sanitizer_and_parser_pins": {parsing.relative_to(ROOT).as_posix(): sha(parsing), parser.relative_to(ROOT).as_posix(): sha(parser)}, "evidence": {x.relative_to(OUT).as_posix(): sha(x) for x in OUT.rglob("*") if x.is_file()}, "functional_tests_or_tools_run": False, "actual_write": False, "RED_reclassified": False, "whole_or_component_acceptance": False, "helper_sha256": sha(Path(__file__)), "next": "Root reviews cache candidate/proof; publishes exact test-only claim before actual write, statics for changed test and only failed7 meaningful rerun. Original442 passed untouched; no duplicate original native172 or funding449 suite is credited here."}
packet_path = OUT / "packet.json"
packet_path.write_text(json.dumps(packet, indent=2) + "\n", encoding="utf-8")
assert (ROOT / TARGET).read_bytes() == before
assert all(sha(ROOT / name) == expected for name, expected in other14.items())
print(json.dumps({"packet": packet_path.relative_to(ROOT).as_posix(), "packet_sha256": sha(packet_path), "candidate_sha256": digest(after), "five_literals_only": True, "selectors": len(selectors), "runtime": False}))
