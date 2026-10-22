"""Independent stdlib-only artifact/AST audit; never imports candidate code."""

import ast
import copy
import hashlib
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
REPO = BASE.parents[3]
REPORT = BASE / "source-static-independent-peer-linux-01a16039-v2.json"
assert not REPORT.exists(), "Do not overwrite an independent terminal receipt"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def js(path):
    return json.loads(path.read_bytes())


def dump(node):
    return ast.dump(node, include_attributes=False)


def same(a, b):
    assert dump(a) == dump(b)


def inventory(directory):
    return {p.relative_to(directory).as_posix(): sha(p)
            for p in sorted(directory.rglob("*")) if p.is_file()}


packet_path = BASE / "source-static-preparation-packet-r11-v1.json"
assert sha(packet_path) == "5539fd98c128b44a2d3383296d61272e629b55959f2b13c1e2ea9f20712de8aa"
packet = js(packet_path)
evidence_meta = packet["evidence_pins"]
assert sha(BASE / evidence_meta["path"]) == evidence_meta["sha256"]
evidence = js(BASE / evidence_meta["path"])
assert len(evidence) == evidence_meta["count"] == 296
for rel, expected in evidence.items():
    target = (BASE / rel).resolve()
    assert target.is_relative_to(BASE)
    assert sha(target) == expected, rel

external = packet["external_basis"]
assert external == js(BASE / "external-basis-pins.json")
for item in external.values():
    assert sha(REPO / item["path"]) == item["sha256"], item

pins = js(BASE / packet["source22_pins"]["path"])
base_pins = js(BASE / packet["baseline21_pins"]["path"])
assert len(pins) == 22 and len(base_pins) == 21
for field in ("source22_pins", "baseline21_pins", "source_inverse", "test_style_inverse", "statics"):
    item = packet[field]
    assert sha(BASE / item["path"]) == item["sha256"]
assert inventory(BASE / "source") == inventory(BASE / "frozen-source22") == pins
assert inventory(BASE / "baseline-source21") == base_pins
assert inventory(BASE.parent / "atomic-writer-v1/source") == base_pins
source_rel = "src/trader_safebox/vault/filevault.py"
test_rel = "tests/safebox/vault/test_held_index_auth.py"
assert set(pins) - set(base_pins) == {test_rel}
assert {rel for rel in base_pins if pins[rel] != base_pins[rel]} == {source_rel}
assert packet["candidate2"] == {rel: pins[rel] for rel in (source_rel, test_rel)}

old = ast.parse((BASE / "baseline-source21" / source_rel).read_bytes())
new = ast.parse((BASE / "source" / source_rel).read_bytes())
old_funcs = {n.name: n for n in old.body if isinstance(n, ast.FunctionDef)}
new_funcs = {n.name: n for n in new.body if isinstance(n, ast.FunctionDef)}
assert set(new_funcs) - set(old_funcs) == {"_open_authenticated_at", "_read_authenticated_fd"}
assert len(old_funcs) == 28
for name, function in old_funcs.items():
    if name != "_perform":
        same(function, new_funcs[name])

old_perform = old_funcs["_perform"]
new_perform = new_funcs["_perform"]
read_helper = new_funcs["_read_authenticated_fd"]
open_helper = new_funcs["_open_authenticated_at"]
assert len(old_perform.body) == 2 and len(new_perform.body) == 4
old_try, path_try = old_perform.body[1], new_perform.body[1]
assert isinstance(old_try, ast.Try) and isinstance(path_try, ast.Try)
same(old_perform.body[0], new_perform.body[0])
assert len(path_try.body) == 3
for a, b in zip(old_try.body[:3], path_try.body, strict=True):
    same(a, b)
for a, b in zip(old_try.handlers, path_try.handlers, strict=True):
    same(a, b)
assert path_try.orelse == path_try.finalbody == []
assert isinstance(read_helper.body[0], ast.Expr) and isinstance(read_helper.body[0].value, ast.Constant)
for a, b in zip(old_try.body[6:], read_helper.body[1:], strict=True):
    same(a, b)

class ParentName(ast.NodeTransformer):
    def visit_Name(self, node):
        node = copy.deepcopy(node)
        if node.id == "parent_fd":
            node.id = "parent"
        return node


assert len(open_helper.body) == 4 and isinstance(open_helper.body[0], ast.Expr)
same(open_helper.body[1], ast.parse("fd: int | None = None").body[0])
same(open_helper.body[2], old_try.body[3])
open_try = open_helper.body[3]
assert isinstance(open_try, ast.Try) and len(open_try.body) == 3 and open_try.finalbody == []
same(ParentName().visit(open_try.body[0]), old_try.body[4])
same(open_try.body[1], old_try.body[5])
same(open_try.body[2], ast.parse("reason, answer = _read_authenticated_fd(fd, uid, keys, namespace)").body[0])
for old_handler, new_handler in zip(old_try.handlers, open_try.handlers, strict=True):
    shortened = copy.deepcopy(new_handler)
    assert len(shortened.body) == 1 and isinstance(shortened.body[0], ast.Return)
    assert isinstance(shortened.body[0].value, ast.Tuple)
    assert len(shortened.body[0].value.elts) == 3
    same(shortened.body[0].value.elts.pop(), ast.Name(id="fd", ctx=ast.Load()))
    same(old_handler, shortened)
same(open_try.orelse[0], ast.parse("return reason, answer, fd").body[0])
assert len(open_try.orelse) == 1
same(new_perform.body[2], ast.parse("reason, answer, _ = _open_authenticated_at(parent, uid, keys, namespace, fds)").body[0])
same(new_perform.body[3], ast.parse("return reason, answer").body[0])
rebuilt_perform = copy.deepcopy(new_perform)
rebuilt_perform.body = rebuilt_perform.body[:2]
rebuilt_perform.body[1].body += [copy.deepcopy(open_helper.body[2]),
    ParentName().visit(open_try.body[0]), copy.deepcopy(open_try.body[1]),
    *copy.deepcopy(read_helper.body[1:])]
same(old_perform, rebuilt_perform)
rebuilt_module = copy.deepcopy(new)
rebuilt_module.body = [rebuilt_perform if isinstance(n, ast.FunctionDef) and n.name == "_perform" else n
    for n in rebuilt_module.body if not (isinstance(n, ast.FunctionDef) and n.name in {"_read_authenticated_fd", "_open_authenticated_at"})]
same(old, rebuilt_module)

early_test_path = BASE / "statics/run-1792649524712011500-check/source" / test_rel
assert sha(early_test_path) == "842dcc496556acbf3732d7e729842ade1a31ebca203d721e2240e59c9a9a2a06"
early_test = ast.parse(early_test_path.read_bytes())
final_test = ast.parse((BASE / "source" / test_rel).read_bytes())

class FlattenAssertions(ast.NodeTransformer):
    def visit_Assert(self, node):
        def atoms(value):
            if isinstance(value, ast.BoolOp) and isinstance(value.op, ast.And):
                return [atom for item in value.values for atom in atoms(item)]
            return [value]
        return [ast.Assert(test=copy.deepcopy(item), msg=copy.deepcopy(node.msg)) for item in atoms(node.test)]


class FixtureReplace(ast.NodeTransformer):
    changed = 0
    def visit_Call(self, node):
        node = self.generic_visit(node)
        if isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) and node.func.value.id == "os" and node.func.attr == "replace":
            assert len(node.args) == 2 and node.keywords == []
            self.changed += 1
            node.func = ast.Attribute(value=node.args.pop(0), attr="replace", ctx=ast.Load())
        return node


early_normalized = FlattenAssertions().visit(copy.deepcopy(early_test))
replace = FixtureReplace()
early_normalized = replace.visit(early_normalized)
assert replace.changed == 1
final_normalized = copy.deepcopy(final_test)
control = next(n for n in final_normalized.body if isinstance(n, ast.FunctionDef) and n.name == "test_active_read_control_survives_caller_cleanup_with_a_distinct_control")
helpers = [n for n in control.body if isinstance(n, ast.FunctionDef) and n.name == "run_with_owned_cleanup"]
assert len(helpers) == 1 and len(helpers[0].body) == 1 and isinstance(helpers[0].body[0], ast.Try)
control.body.remove(helpers[0])
rewritten = 0
for node in control.body:
    if isinstance(node, ast.With) and len(node.body) == 1 and dump(node.body[0]) == dump(ast.parse("run_with_owned_cleanup()").body[0]):
        node.body = copy.deepcopy(helpers[0].body)
        rewritten += 1
assert rewritten == 1
same(early_normalized, final_normalized)
assert sum(isinstance(n, ast.Assert) for n in ast.walk(early_test)) == 75
assert sum(isinstance(n, ast.Assert) for n in ast.walk(final_test)) == 94
families = {}
for function in final_test.body:
    if isinstance(function, ast.FunctionDef) and function.name.startswith("test_"):
        count = 1
        for decorator in function.decorator_list:
            if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == "parametrize":
                assert len(decorator.args) == 2 and isinstance(decorator.args[1], (ast.Tuple, ast.List))
                count *= len(decorator.args[1].elts)
        families[function.name] = count
assert families == packet["new_test_families"] and sum(families.values()) == 28

statics = []
for receipt_path in sorted((BASE / "statics").glob("*/receipt.json")):
    directory = receipt_path.parent
    receipt = js(receipt_path)
    stage_pins = js(directory / "source22-pins.json")
    scanner_pins = js(directory / "scanner13-pins.json")
    assert len(stage_pins) == 22 and len(scanner_pins) == 13
    assert inventory(directory / "source") == stage_pins == receipt["source22_before"]
    assert inventory(directory / "scanners") == scanner_pins
    for rel, expected in scanner_pins.items():
        assert sha(REPO / rel) == expected
    assert receipt["source22_pins_sha256"] == sha(directory / "source22-pins.json")
    assert receipt["scanner13_pins_sha256"] == sha(directory / "scanner13-pins.json")
    for stream in ("stdout", "stderr"):
        assert sha(directory / (stream + ".txt")) == receipt[stream + "_sha256"]
    lines = (directory / "stdout.txt").read_bytes().splitlines()
    parsed = [json.loads(line.removeprefix(b"HELD_AUTH_STATIC_RESULT "))
              for line in lines if line.startswith(b"HELD_AUTH_STATIC_RESULT ")]
    assert parsed == [receipt["proof"]]
    proof = receipt["proof"]
    if receipt["mode"] == "check":
        assert receipt["source22_after"] == stage_pins
        assert proof["formatted_owned_candidates_hex"] == {}
    else:
        formatted = proof["formatted_owned_candidates_hex"]
        assert set(formatted) == {source_rel, test_rel}
        for rel, before_hash in stage_pins.items():
            if rel in formatted:
                rendered = bytes.fromhex(formatted[rel])
                assert hashlib.sha256(rendered).hexdigest() == receipt["source22_after"][rel]
                same(ast.parse((directory / "source" / rel).read_bytes()), ast.parse(rendered))
            else:
                assert receipt["source22_after"][rel] == before_hash
    assert proof["product_runtime_imports"] is False and proof["functional_tests_or_collection"] == 0
    assert proof["uid"] == 1000 and proof["HOME"] == "/home/tester" and proof["machine"] == "x86_64"
    assert proof["python"].startswith("3.14.8 ") and proof["scanner_exemptions_or_grants"] == []
    assert proof["original_HYG_scope_findings"] == []
    for tool in proof["tools"]:
        for stream in ("stdout", "stderr"):
            assert hashlib.sha256(tool[stream].encode("utf-8")).hexdigest() == tool[stream + "_sha256"]
    command = receipt["command"]
    assert command == js(directory / "start.json")["command"]
    assert command[:4] == ["docker", "run", "--rm", "--pull=never"]
    assert command[command.index("--network") + 1] == "none"
    assert command[command.index("--user") + 1] == "1000:1000"
    assert "--read-only" in command and "no-new-privileges" in command
    assert command[command.index("--cap-drop") + 1] == "ALL"
    assert receipt["image"] == "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
    assert receipt["image"] in command
    mounts = [command[i+1] for i, word in enumerate(command) if word == "--mount"]
    assert len(mounts) == 3 and all(m.endswith(",readonly") for m in mounts)
    assert all(str(directory) in m for m in mounts)
    assert receipt["actual_repo_or_account_mounts"] is False
    assert receipt["product_imports_collection_or_functional_runs"] == 0
    statics.append({"path": receipt_path.relative_to(BASE).as_posix(), "sha256": sha(receipt_path),
                    "mode": receipt["mode"], "exit": receipt["exit"],
                    "tool_exits": [t["exit"] for t in proof["tools"]], "HYG_scope": []})

final_receipt = js(BASE / packet["statics"]["path"])
assert final_receipt["source22_before"] == final_receipt["source22_after"] == pins
assert final_receipt["exit"] == 0 and [t["exit"] for t in final_receipt["proof"]["tools"]] == [0, 0, 0]
assert len(statics) == 5
assert [s["tool_exits"] for s in statics] == [[0], [1, 0, 0], [0, 1, 0], [0], [0, 0, 0]]

report = {
    "kind": "INDEPENDENT_CACHE_HELD_AUTH_SOURCE_STATIC_COMPLETED_PEER",
    "status": "CLEAR_SOURCE_STATIC_ONLY_NO_RUNTIME_OR_ADOPTION_CLEARANCE",
    "reviewer": "linux_mail_review / 01a16039 / different author from r11_feasibility",
    "packet": {"path": packet_path.name, "sha256": sha(packet_path)},
    "candidate2": packet["candidate2"],
    "verified_evidence_pins": {"count": len(evidence), "sha256": sha(BASE / evidence_meta["path"])},
    "external4": external,
    "snapshots": {"source22": len(pins), "frozen22": len(pins), "baseline21": len(base_pins),
        "accepted_kernel21_rawexact": True, "unchanged20_rawexact": True,
        "new_test_only": test_rel, "only_changed_original": source_rel},
    "independent_AST": {
        "whole_module_inverse_exact": True, "original_other_functions_exact": 27,
        "public_read_index_exact": True, "kernel_declarations_exact": True,
        "read_tail_matches_original_exact": True,
        "primary_acquire_handlers_exact_except_returned_fd_extension": True,
        "delegate_outside_path_try_prevents_secondary_errno_reclassification": True,
        "test_style_whole_module_inverse_exact": True, "early_asserts": 75, "final_asserts": 94,
        "same_ordered_assertion_atoms_preserved": True, "single_stdlib_replace_fixture_normalization": True,
        "exact_try_finally_helper_inlined": True},
    "test_families_forecast_only": families,
    "forecast_cases_not_collection": 28,
    "static_runs_verified_including_preserved_RED": statics,
    "final_statics": {"exit": 0, "tools": [0, 0, 0], "original_HYG_scope": [],
        "metadata_only_conftest": True, "original_scanner13_rawexact": True,
        "source22_before_after_exact": True, "raw_marker_matches_receipt_proof": True,
        "stdout_stderr_and_tool_stream_hashes_verified": True},
    "source_read_conclusions": [
        "Same checked parent-relative fixed primary and same opened FD are retained on success and post-open refusal; helpers do not close borrowed descriptors.",
        "Original no-follow/type/uid/mode/cap+1/pre-post-stat/authentication ordering and error precedence are preserved by exact subtree extraction.",
        "Registration failures retain original exception/control and attempt one close of the unregistered descriptor; old caller cleanup remains whole-AST exact.",
        "Delegate is outside path error handler; a secondary errno getter failure reaches existing public STORAGE boundary after cleanup rather than being reclassified twice.",
        "Fresh offset-zero descriptor and checked parent are private caller preconditions. Tuples, raw FD integers, and the original UNAVAILABLE success-reason label confer no authentication/lock/publication authority."],
    "limits": [
        "No candidate product import, pytest collection, functional run, or statics rerun by this reviewer.",
        "28 is AST forecast only; original reader70 needs separate runtime release because _perform changed. Unchanged kernel53 is not repeated.",
        "No full transaction owner, flock, duration, transform, nonce, write/entry API, latestness, rollback, malicious same-UID isolation, or powerloss guarantee.",
        "Source/static review does not transfer old reader/kernel runtime evidence to the new source SHA or permit actual adoption."],
    "findings": [],
    "preserved_reviewer_helper_stop": {"path": "independent-audit-v1-stop-linux-01a16039.json",
        "sha256": sha(BASE / "independent-audit-v1-stop-linux-01a16039.json"),
        "meaning": "v1 assumed format before==after; v2 checks formatted returned bytes and AST. No candidate changes or reruns."},
    "review_helper": {"path": Path(__file__).name, "sha256": sha(Path(__file__))},
    "actual_source_docs_memory_git_sync_or_policy_changes": False,
}
REPORT.write_bytes((json.dumps(report, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
print(json.dumps({"report": REPORT.name, "sha256": sha(REPORT), "status": report["status"]}))
