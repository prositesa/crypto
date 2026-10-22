"""Root-granted source/AST preparation only. No product imports or execution."""
import ast
import copy
import difflib
import hashlib
import json
from pathlib import Path

H = Path(__file__).resolve().parent
OUT = H / "finite-causal6-v1"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_bytes())
dump = lambda n: ast.dump(n, include_attributes=False)
astsha = lambda n: hashlib.sha256(dump(n).encode()).hexdigest()
inv = lambda p: {q.relative_to(p).as_posix(): sha(q) for q in sorted(p.rglob("*")) if q.is_file()}


def write(path, value):
    assert not path.exists(), path
    path.write_bytes((json.dumps(value, indent=2) + "\n").encode())


def node_path(tree, target):
    if tree is target:
        return []
    for field, value in ast.iter_fields(tree):
        if isinstance(value, ast.AST):
            tail = node_path(value, target)
            if tail is not None:
                return [[field, None], *tail]
        elif isinstance(value, list):
            for index, child in enumerate(value):
                if isinstance(child, ast.AST):
                    tail = node_path(child, target)
                    if tail is not None:
                        return [[field, index], *tail]
    return None


def parent_at(tree, route):
    for field, index in route[:-1]:
        tree = getattr(tree, field)
        if index is not None:
            tree = tree[index]
    return tree, *route[-1]


assert sha(H / "finite-causal6-preparation-root-grant-v1.json") == "1408c34d5ce3abdd1f313a1fd12a9ce6e476bee897a806380d9bffa62b37e1a5"
grant = read(H / "finite-causal6-preparation-root-grant-v1.json")
assert grant["runtime_grant"] is False
plan_path = H / "finite-causal-plan-independent-r11-v1.json"
assert sha(plan_path) == grant["plan_sha256"]
design = read(plan_path)
baseline_packet = H / "runtime-first-RED-completed-packet-linux-01a16039-v1.json"
assert sha(baseline_packet) == grant["baseline_packet_sha256"]
for path, field in (("runtime-first-RED-completed-root-review-v1.json", "baseline_root_sha256"),
    ("runtime-first-RED-independent-execution-peer-r11-v1.json", "baseline_peer_sha256")):
    assert sha(H / path) == grant[field]
proof_path = H / "fresh-runtime/epoch-1792657970823371700/amd64-A/proof.json"
baseline = read(proof_path)
passed = [p["nodeid"] for p in baseline["phase_reports"] if p["when"] == "call" and p["outcome"] == "passed"]
assert len(passed) == len(set(passed)) == 63 and baseline["pytest_exit"] == 1
positive_ids = [p for p in passed if "::test_real_b1_and_b2_roundtrip_releases_only_after_truthful_terminal_sink[" in p]
assert len(positive_ids) == 2
source_pins = read(H / "runtime-input-pins-v1.json")
assert len(source_pins) == 30 and inv(H / "runtime-source-v1") == source_pins
assert inv(H / "source") == inv(H / "frozen-source-v1") == design["whole_source29_pins"]
assert not OUT.exists()
OUT.mkdir()
rows = []
for recipe in design["cases"]:
    key = recipe["id"]
    directory = OUT / "mutants" / key
    source = directory / "source"
    source.mkdir(parents=True)
    anchor = recipe["exact_one_edit_anchor"]
    relative = anchor["path"]
    raw = (H / "runtime-source-v1" / relative).read_bytes()
    assert sha(H / "runtime-source-v1" / relative) == anchor["file_sha256"]
    text = raw.decode("utf-8")
    tree = ast.parse(raw)
    targets = [n for n in ast.walk(tree) if getattr(n, "lineno", None) == anchor["line"]
        and getattr(n, "end_lineno", None) == anchor["end_line"] and astsha(n) == anchor["whole_AST_sha256"]]
    assert len(targets) == 1, key
    target = targets[0]
    assert ast.get_source_segment(text, target) == anchor["original_text"]
    for section in ("original_function", "selected_test"):
        info = recipe[section]
        assert sha(H / "runtime-source-v1" / info["path"]) == info["file_sha256"]
        scope = ast.parse((H / "runtime-source-v1" / info["path"]).read_bytes())
        matches = [n for n in ast.walk(scope) if isinstance(n, ast.FunctionDef) and n.lineno == info["line"] and astsha(n) == info["whole_AST_sha256"]]
        assert len(matches) == 1
    selected = recipe["nodeid_forecast_requires_baseline_confirmation"]
    assert selected in passed
    replacement = recipe["replacement_text_recipe_only"]
    lines = text.splitlines(keepends=True)
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))
    start = offsets[target.lineno - 1] + target.col_offset
    end = offsets[target.end_lineno - 1] + target.end_col_offset
    route = node_path(tree, target)
    assert route
    expected = copy.deepcopy(tree)
    parent, field, index = parent_at(expected, route)
    deleting = replacement == "DELETE_THIS_ONE_ASSIGNMENT"
    if deleting:
        assert isinstance(target, ast.Assign) and index is not None
        assert lines[target.lineno - 1].strip() == anchor["original_text"]
        start, end = offsets[target.lineno - 1], offsets[target.end_lineno]
        replacement = ""
        del getattr(parent, field)[index]
    else:
        parsed = ast.parse(replacement)
        newnode = parsed.body[0] if isinstance(target, ast.stmt) else ast.parse(replacement, mode="eval").body
        if index is None:
            setattr(parent, field, newnode)
        else:
            getattr(parent, field)[index] = newnode
    mutated = text[:start] + replacement + text[end:]
    mutant_tree = ast.parse(mutated)
    assert dump(mutant_tree) == dump(expected), key
    inverse = copy.deepcopy(mutant_tree)
    parent, field, index = parent_at(inverse, route)
    if deleting:
        getattr(parent, field).insert(index, copy.deepcopy(target))
    elif index is None:
        setattr(parent, field, copy.deepcopy(target))
    else:
        getattr(parent, field)[index] = copy.deepcopy(target)
    assert dump(inverse) == dump(tree)
    recovered = mutated[:start] + text[start:end] + mutated[start + len(replacement):]
    assert recovered.encode("utf-8") == raw
    for path, digest in source_pins.items():
        destination = source / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(mutated.encode("utf-8") if path == relative else (H / "runtime-source-v1" / path).read_bytes())
    pins = inv(source)
    assert len(pins) == 30 and [p for p in source_pins if pins[p] != source_pins[p]] == [relative]
    assert all(pins[p] == source_pins[p] for p in source_pins if p != relative)
    (directory / "one-edit.diff").write_text("".join(difflib.unified_diff(text.splitlines(True), mutated.splitlines(True), fromfile="original-v1/" + relative, tofile=key + "/" + relative)), encoding="utf-8", newline="\n")
    write(directory / "source-pins.json", pins)
    if key in {"BC02", "BC04", "BC05"}:
        first = {"class_fragment": "Failed: DID NOT RAISE", "source_location_fragment": "test_output_check_owner.py:207: in refused", "statement_fragment": "with pytest.raises(GroundingContractError) as caught:", "required_message_fragment": "DID NOT RAISE <class 'trader_domain.brain_grounding.GroundingContractError'>"}
    else:
        first = {
            "BC01": {"source_location_fragment": "test_prompt_binding.py:154:", "statement_fragment": "assert first.binding.core_text_pair_v1_sha256 != second.binding.core_text_pair_v1_sha256"},
            "BC03": {"source_location_fragment": "test_output_check_owner.py:337:", "statement_fragment": "assert link.sent[0][1] == 5 * NS"},
            "BC06": {"source_location_fragment": "test_output_check_owner.py:485:", "statement_fragment": "assert caught.value is original"},
        }[key]
        first["class_fragment"] = "AssertionError"
    row = {"id": key, "nodeid": selected, "source_relative": "mutants/" + key + "/source",
        "pins_relative": "mutants/" + key + "/source-pins.json", "pins_sha256": sha(directory / "source-pins.json"),
        "changed_path": relative, "old_sha256": source_pins[relative], "new_sha256": pins[relative],
        "original_node_AST_sha256": astsha(target), "original_function_AST_sha256": recipe["original_function"]["whole_AST_sha256"],
        "selected_test_AST_sha256": recipe["selected_test"]["whole_AST_sha256"], "AST_path": route,
        "exact_one_edit_AST_proof": True, "whole_module_inverse_AST_exact": True, "inverse_bytes_exact": True,
        "other29_raw_exact_including_all_tests_config_conftest": True, "baseline_selected_actual_PASS": True,
        "expected_first_oracle": recipe["expected_first_oracle"], "first_oracle_rules": first,
        "genuine_positive_prerequisite": recipe["genuine_positive_prerequisite"],
        "guard_interactions_and_limits": recipe["guard_interactions_and_limits"],
        "later_assertions_credit": False, "kill_or_survival_observed": None}
    write(directory / "case.json", row)
    rows.append(row)
write(OUT / "source-preparation-proof-v1.json", {"status": "SIX_ISOLATED_MUTANTS_PREPARED_NOT_EXECUTED", "cases": rows,
    "baseline": "Original65 RED63PASS+2FAIL; each selected case actualPASS and two genuine roundtrips PASS. No65GREEN or fresh baseline claim.",
    "baseline_proof_sha256": sha(proof_path), "baseline_positive_roundtrip_actual_ids": positive_ids,
    "grant_sha256": sha(H / "finite-causal6-preparation-root-grant-v1.json"), "design_sha256": sha(plan_path),
    "original_runtime30_before_after_exact": inv(H / "runtime-source-v1") == source_pins,
    "actual_HF_SAME2_git_sync_writes": False, "product_import_collection_or_execution": 0,
    "helper_sha256": sha(Path(__file__))})
print(json.dumps({"directory": str(OUT), "cases": len(rows), "proof_sha256": sha(OUT / "source-preparation-proof-v1.json"), "execution": False}))
