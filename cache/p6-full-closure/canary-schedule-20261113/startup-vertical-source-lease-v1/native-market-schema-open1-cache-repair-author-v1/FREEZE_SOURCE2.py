"""Ignored source-only proof/freeze tool. Standard library only; never imports product/tests."""
from pathlib import Path
import ast
import copy
import datetime
import difflib
import hashlib
import json
import re

R = Path("C:/Users/NSDAA/CRYPTO")
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
A = B / "native-market-schema-cache-author-v1"
S = A / "checkpoint-003-final-source1"
Q = B / "native-market-schema-open1-cache-repair-author-v1"
F = Q / "checkpoint-001-final-source2"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(name, value):
    path = F / name
    assert not path.exists(), path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return sha(path.read_bytes())


def definitions(tree):
    found = {}

    def visit(parent, prefix=""):
        for node in ast.iter_child_nodes(parent):
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                name = prefix + node.name
                found[name] = node
                visit(node, name + ".")
            else:
                visit(node, prefix)

    visit(tree)
    return found


def node_bytes(text, node):
    start = min([node.lineno, *(d.lineno for d in node.decorator_list)])
    return "".join(text.splitlines(keepends=True)[start - 1 : node.end_lineno]).encode("utf-8")


def apply_patch_bytes(original, patch, reverse=False):
    if not patch:
        return original
    old = original.decode("utf-8").splitlines(keepends=True)
    lines = patch.decode("utf-8").splitlines(keepends=True)
    assert lines[0].startswith("--- ") and lines[1].startswith("+++ ")
    output, cursor, index = [], 0, 2
    while index < len(lines):
        match = re.fullmatch(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@\n", lines[index])
        assert match, lines[index]
        old_start, old_count, new_start, new_count = match.groups()
        start, count = (new_start, new_count) if reverse else (old_start, old_count)
        start, count = int(start), int(count) if count is not None else 1
        start = start - 1 if count else start
        assert start >= cursor
        output.extend(old[cursor:start])
        cursor = start
        index += 1
        while index < len(lines) and not lines[index].startswith("@@ "):
            sign, body = lines[index][0], lines[index][1:]
            if reverse and sign in "+-":
                sign = "+" if sign == "-" else "-"
            if sign in " -":
                assert cursor < len(old) and old[cursor] == body
                cursor += 1
            if sign in " +":
                output.append(body)
            assert sign in " +-", sign
            index += 1
    output.extend(old[cursor:])
    return "".join(output).encode("utf-8")


def patch_pair(before, after, rel, directory, absent=False):
    patch = "".join(
        difflib.unified_diff(
            before.decode("utf-8").splitlines(keepends=True),
            after.decode("utf-8").splitlines(keepends=True),
            fromfile="/dev/null" if absent else "a/" + rel,
            tofile="b/" + rel,
        )
    ).encode("utf-8")
    assert apply_patch_bytes(before, patch) == after
    assert apply_patch_bytes(after, patch, reverse=True) == before
    path = F / directory / (rel + ".patch")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(patch)
    return {"before_sha256": sha(before), "after_sha256": sha(after), "patch_sha256": sha(patch), "forward_reverse_byte_exact": True, "before_absent": absent}


def literal_cases(node):
    count = 1
    rows = []
    for decorator in node.decorator_list:
        if not (isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == "parametrize"):
            continue
        names = ast.literal_eval(decorator.args[0])
        names = [x.strip() for x in names.split(",")] if isinstance(names, str) else list(names)
        assert all(isinstance(x, str) and x != "request" for x in names), (node.name, names)
        values = decorator.args[1]
        assert isinstance(values, (ast.List, ast.Tuple)), node.name
        count *= len(values.elts)
        rows.append({"names": names, "literal_rows": len(values.elts), "payload_AST_sha256": sha(ast.dump(values, include_attributes=False).encode("utf-8"))})
    return count, rows


assert sha((S / "CHECKPOINT.json").read_bytes()) == "fa066b6e6e79650443e94b09977a1fd106fd60925209e6f7b721a9c4b3c0c705"
assert sha((B / "native-market-schema-open1-cache-repair-claim-v1/CLAIM.json").read_bytes()) == "a08de8376509f396da75a2f32a054652041dc71a25dbbd09ad9401dba6cecfc7"
assert sha((B / "native-market-schema-review-v1/PRODUCTION6_REVIEW.json").read_bytes()) == "c63117081b4f63c9b9e1d484724884ff8017cc474f9d693478d060741dc82ef1"
cp = read_json(S / "CHECKPOINT.json")
own = read_json(Q / "CLAIM.json")
prior_proof = read_json(S / "SOURCE_PROOF.json")
prior_static = read_json(S / "STATIC.json")
new_static = read_json(Q / "SOURCE2_STATIC_FINAL.json")
typing = read_json(Q / "SOURCE8_MYPY_FINAL.json")
assert typing["exit_code"] == 0 and typing["identity_held"]
assert all(row["Ruff_exit"] == row["format_exit"] == 0 and row["format_bytes_exact"] for row in new_static["rows"])
assert sha((R / "pyproject.toml").read_bytes()) == prior_static["pyproject_sha256"]
assert not F.exists()

for rel, expected in cp["before"].items():
    path = R / rel
    if expected == "ABSENT_NEW_PATH":
        assert not path.exists(), rel
    else:
        assert sha(path.read_bytes()) == expected, rel
        assert sha((A / "original" / rel).read_bytes()) == expected, rel
for rel, expected in {**own["plans_reverified"], **own["fixed_inputs_reverified"]}.items():
    assert sha((R / rel).read_bytes()) == expected, rel

allowed = {"src/trader/store/market_schema.py", "tests/unit/store/test_market_schema.py"}
after_hashes, source1_bytes, candidate_bytes = {}, {}, {}
for rel, expected in cp["candidate10_sha256"].items():
    previous = (S / "candidate" / rel).read_bytes()
    original = (Q / "original" / rel).read_bytes()
    candidate = (Q / "candidate" / rel).read_bytes()
    assert sha(previous) == sha(original) == expected, rel
    if rel not in allowed:
        assert candidate == previous, rel
    assert b"\r" not in candidate, rel
    source1_bytes[rel], candidate_bytes[rel] = previous, candidate
    after_hashes[rel] = sha(candidate)
    if rel.endswith(".py"):
        assert typing["source_before"][rel] == typing["source_after"][rel] == sha(candidate), rel
        compile(ast.parse(candidate.decode("utf-8"), filename=rel), rel, "exec")

producer = "src/trader/store/market_schema.py"
tests = "tests/unit/store/test_market_schema.py"
old = source1_bytes[producer].decode("utf-8")
after = candidate_bytes[producer].decode("utf-8")
result_line = "            result = future.result(timeout=budget / 1000)\n"
inner = "            now = clock.monotonic_ns()\n            refused = not self._result_current(settings, clock)\n"
outer = "        now = clock.monotonic_ns()\n        refused = not self._result_current(settings, clock)\n"
assert old.count(result_line) == old.count(outer) == 1
expected = old.replace(result_line, result_line + inner).replace(outer, "")
assert after == expected
inverse = after.replace(inner, "", 1).replace("            failures.finish()\n        if (", "            failures.finish()\n" + outer + "        if (", 1)
assert inverse == old
assert ast.dump(ast.parse(inverse), include_attributes=False) == ast.dump(ast.parse(old), include_attributes=False)

old_test = source1_bytes[tests].decode("utf-8")
new_test = candidate_bytes[tests].decode("utf-8")
old_import = "    from collections.abc import Callable, Iterator\n"
new_import = old_import + "    from datetime import datetime\n"
prefix = old_test.replace(old_import, new_import, 1)
assert new_test.startswith(prefix + "\n\nclass _FinalCallerClockFault:")
assert prefix.replace(new_import, old_import, 1) == old_test
tree = ast.parse(new_test)
tree.body = [n for n in tree.body if not isinstance(n, (ast.ClassDef, ast.FunctionDef)) or n.name not in {"_FinalCallerClockFault", "test_actual_final_caller_clock_failure_poisons_completed_market_owner_without_resurrection"}]
for node in tree.body:
    if isinstance(node, ast.If):
        node.body = [n for n in node.body if not (isinstance(n, ast.ImportFrom) and n.module == "datetime")]
assert ast.dump(tree, include_attributes=False) == ast.dump(ast.parse(old_test), include_attributes=False)

definition_guards = {}
for rel in allowed:
    before_text, after_text = source1_bytes[rel].decode("utf-8"), candidate_bytes[rel].decode("utf-8")
    before_defs, after_defs = definitions(ast.parse(before_text)), definitions(ast.parse(after_text))
    changed, held = [], []
    for name, node in before_defs.items():
        assert name in after_defs
        a, z = node_bytes(before_text, node), node_bytes(after_text, after_defs[name])
        if a != z:
            changed.append(name)
        else:
            assert ast.dump(node, include_attributes=False) == ast.dump(after_defs[name], include_attributes=False)
            held.append(name)
    assert set(changed) == ({"MarketSchemaOwner", "MarketSchemaOwner._call"} if rel == producer else set())
    definition_guards[rel] = {"changed_old_exact_allowlist": changed, "all_other_old_definition_bytes_AST_exact": True, "held_definitions": held, "new_definitions": sorted(set(after_defs) - set(before_defs))}

census, previous_census, selector_lines, new_selector_lines = [], [], [], []
for rel in cp["candidate10_sha256"]:
    if not rel.startswith("tests/") or not rel.endswith(".py"):
        continue
    physical_before = cp["before"][rel]
    initial_tree = ast.parse((A / "original" / rel).read_text(encoding="utf-8")) if physical_before != "ABSENT_NEW_PATH" else ast.Module(body=[], type_ignores=[])
    original_test_names = {name for name in definitions(initial_tree) if name.rsplit(".", 1)[-1].startswith("test_")}
    for source, target in [(source1_bytes[rel], previous_census), (candidate_bytes[rel], census)]:
        source_tree = ast.parse(source.decode("utf-8"))
        for name, node in definitions(source_tree).items():
            if not name.rsplit(".", 1)[-1].startswith("test_"):
                continue
            cases, param_rows = literal_cases(node)
            if name in original_test_names:
                continue
            row = {"selector": rel + "::" + name.replace(".", "::"), "cases": cases, "parametrize": param_rows, "definition_sha256": sha(node_bytes(source.decode("utf-8"), node))}
            target.append(row)
for row in previous_census:
    assert row in census, row["selector"]
assert len(previous_census) == 23 and sum(x["cases"] for x in previous_census) == 45
new_cases = [row for row in census if row not in previous_census]
assert len(new_cases) == 1 and new_cases[0]["cases"] == 1
assert len(census) == 24 and sum(x["cases"] for x in census) == 46

F.mkdir()
patches, delta_patches = {}, {}
for rel, raw in candidate_bytes.items():
    path = F / "candidate" / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    before = b"" if cp["before"][rel] == "ABSENT_NEW_PATH" else (A / "original" / rel).read_bytes()
    patches[rel] = patch_pair(before, raw, rel, "patches", cp["before"][rel] == "ABSENT_NEW_PATH")
    delta_patches[rel] = patch_pair(source1_bytes[rel], raw, rel, "delta-patches")

selector_path = F / "SELECTORS.txt"
selector_path.write_text("\n".join(row["selector"] for row in census) + "\n", encoding="utf-8")
delta_selector_path = F / "DELTA_SELECTORS.txt"
delta_selector_path.write_text("\n".join(row["selector"] for row in new_cases) + "\n", encoding="utf-8")
now = datetime.datetime.now(datetime.UTC).isoformat()
proof_hash = save("SOURCE_PROOF.json", {"format": "p6.market-cache10-open1-source-proof.v1", "at_utc": now, "source1_checkpoint_sha256": sha((S / "CHECKPOINT.json").read_bytes()), "source1_proof_sha256": sha((S / "SOURCE_PROOF.json").read_bytes()), "Root_beforeedit_claim_sha256": sha((B / "native-market-schema-open1-cache-repair-claim-v1/CLAIM.json").read_bytes()), "author_beforeedit_claim_sha256": sha((Q / "CLAIM.json").read_bytes()), "physical_original7_new3_absence": cp["before"], "physical_original7_new3_absence_held": True, "source1_candidate10": cp["candidate10_sha256"], "candidate10_sha256": after_hashes, "only_source2_changed_other8_byteheld": True, "definition_guards": definition_guards, "producer_whole_byte_AST_inverse": True, "producer_exact_delta": "Only the existing final Clock/currentness two statements move immediately after actual Future.result within the same existing job-result error capture. No extra Clock call, result guard deletion, budget refresh, validation relaxation or retirement edit.", "test_whole_byte_prefix_and_AST_inverse": True, "test_exact_delta": "One TYPE_CHECKING datetime import + append private initial delegating Clock/profile/assertion rig + one genuine Store/Future final-caller fault test. All source1 old test/helper definition bytes/AST, 23fn45 payloads/oracles/limits held.", "full_original10_patch_inverses": patches, "source1_to_source2_delta_inverses": delta_patches, "whole_original_inverses_reused": "Original source1 whole module/SQL/architecture inverses ce50ce1e retained for exact unchanged8; changed2 are physically absent new modules, full /dev/null patches proven. Source1->repair whole byte/AST inverses for changed2 above.", "new_test_census": census, "old23fn45_held": previous_census, "new_delta_census": new_cases, "counts": {"new_total_functions": 24, "new_total_literal_cases": 46, "delta_functions": 1, "delta_literal_cases": 1}, "all_literal_parametrize_names_no_reserved_request": True, "all8_AST_compile_only": True, "effective_plans_master": own["plans_reverified"], "fixed_Core_Paper_Store_Reader_Writer_selfcheck_manifest_inputs": own["fixed_inputs_reverified"], "clock_declaring_source_sha256": sha((R / "src/trader_domain/clock.py").read_bytes()), "runtime": "UNRUN. Source proof is author evidence, not independent C0 or collection/native acceptance."})

rows_by_path = {x["path"]: x for x in prior_static["configured_Ruff_format_AST_compile8"]}
for row in new_static["rows"]:
    rows_by_path[row["path"]] = row
for rel, row in rows_by_path.items():
    assert row["sha256"] == after_hashes[rel] and row["Ruff_exit"] == row["format_exit"] == 0 and row["format_bytes_exact"]
static_hash = save("STATIC.json", {"at_utc": now, "status": "CONFIGURED_STATIC8_PASS0_SOURCE_TEXT_ONLY", "configured_Ruff_format_AST_compile8": list(rows_by_path.values()), "Ruff_format_qualification": "Changed2 actually rerun; unchanged6 reuse exact source1 static receipt and pyproject identity. All8 AST/compile parsed again without imports.", "changed2_receipt_sha256": sha((Q / "SOURCE2_STATIC_FINAL.json").read_bytes()), "unchanged6_source1_static_sha256": sha((S / "STATIC.json").read_bytes()), "strict_Mypy8": {"receipt": "../SOURCE8_MYPY_FINAL.json", "sha256": sha((Q / "SOURCE8_MYPY_FINAL.json").read_bytes()), "exit_code": typing["exit_code"], "identity_held": typing["identity_held"], "effective_strict_options": typing["effective_strict_options"], "input_qualification": "Original installed Mypy standard process_options/build; existing6 ordinary shadows + physically absent new2 BuildSource exact text/module/logical paths. No config/strictness waiver or product/test imports."}, "Mypy_tool_sha256": sha((Q / "MYPY_SOURCE_TEXT_CHECK.py").read_bytes()), "pyproject_sha256": prior_static["pyproject_sha256"], "runtime": "UNRUN"})

debt = read_json(S / "ABI_AND_DEBT.json")
debt.update({"format": "p6.market-cache10-open1-abi-debt.v1", "at_utc": now, "source1_ABI_sha256": sha((S / "ABI_AND_DEBT.json").read_bytes()), "Root_repair_claim_sha256": sha((B / "native-market-schema-open1-cache-repair-claim-v1/CLAIM.json").read_bytes()), "author_repair_claim_sha256": sha((Q / "CLAIM.json").read_bytes()), "OPEN1_author_disposition": "SOURCE_REPAIRED_INDEPENDENT_DELTA_REVIEW_OPEN; original source-only finding c6311708 preserved. Final actual Clock/currentness consumption is inside existing Future-result error capture; exact primary object and existing cancellation/_failed latch retained, no budget refresh. No runtime outcome claimed.", "delta_control": "Initial Clock DATA wrapper delegates original ManualClock readings; only original successful Future.result return to original observe caller arms one caller-thread fault. Real Store FULL/NORMAL healthy-before + genuine fresh read/result/actual cancellation event, exact error identity, same-owner restored Clock no admission/no new fact, original NORMAL Store once close/retire/executor join, new fresh healthy owner. No producer/SchemaFact/Future replacement, fake UID or native release fact. Source only UNRUN.", "controls": "24 functions/46 literal cases TOTAL ALL UNRUN: original23fn45 byte/AST/payload/oracle/limit held; one final-Clock causal control appended. No imports/pytest/DB/runtime execution.", "review": "Root independent production delta + original TEST4 frozen fa066 review and separate new delta control review remain OPEN. No author self-C0.", "physical": "All physical original7 bytes held/new3 absent at before and final checkpoint; no source10/Git/HF/main/native edits. All other8 source1 candidates exact."})
abi_hash = save("ABI_AND_DEBT.json", debt)

history_names = ["STATIC_TOOL_SETUP_REFUSAL.json", "SOURCE2_WORKING_CHECKPOINT.json", "SOURCE2_STATIC_FIRST.json", "SOURCE8_MYPY_FIRST.json", "SOURCE2_STATIC_SECOND.json", "SOURCE8_MYPY_SECOND.json", "SOURCE2_STATIC_FINAL.json", "SOURCE8_MYPY_FINAL.json"]
history = []
for name in history_names:
    packet = read_json(Q / name)
    row = {"path": "../" + name, "sha256": sha((Q / name).read_bytes())}
    if "exit_code" in packet:
        row.update({"exit_code": packet["exit_code"], "identity_held": packet.get("identity_held"), "errors": packet.get("errors")})
    history.append(row)
history_hash = save("HISTORICAL_RECEIPTS.json", {"at_utc": now, "prior_source1_checkpoint": sha((S / "CHECKPOINT.json").read_bytes()), "prior_review_OPEN1_sha256": sha((B / "native-market-schema-review-v1/PRODUCTION6_REVIEW.json").read_bytes()), "receipts": history, "source1_history_sha256": sha((S / "HISTORICAL_RECEIPTS.json").read_bytes()), "qualification": "Original source1/OPEN1/RED receipts retained unchanged; earlier static failures have no runtime or gate credit. First Ruff51stat/product+test53stat/composite assertions and first Mypy test stale mutable narrowing preserved. Corrected with exact two-statement producer move, split NEW assertion/helper scopes, no old oracle or flags waived. Setup guard failure occurred before Mypy tool write, preserved without static credit."})

checkpoint = {"format": "p6.native-market-schema-cache10-open1-source2-checkpoint.v1", "at_utc": now, "owner": "/root/p6_disable_role_review original CACHE10 author; returned Root custody", "status": "CACHE10_SOURCE2_STATIC_PASS_REVIEW_OPEN_RUNTIME_UNRUN_PARTIAL_ROOT_FACTS_HOLD", "source1_checkpoint_sha256": sha((S / "CHECKPOINT.json").read_bytes()), "Root_beforeedit_repair_claim_sha256": sha((B / "native-market-schema-open1-cache-repair-claim-v1/CLAIM.json").read_bytes()), "author_beforeedit_repair_claim_sha256": sha((Q / "CLAIM.json").read_bytes()), "production_OPEN1_review_sha256": sha((B / "native-market-schema-review-v1/PRODUCTION6_REVIEW.json").read_bytes()), "before": cp["before"], "source1_candidate10_sha256": cp["candidate10_sha256"], "candidate10_sha256": after_hashes, "source_proof_sha256": proof_hash, "static_sha256": static_hash, "selectors_sha256": sha(selector_path.read_bytes()), "delta_selectors_sha256": sha(delta_selector_path.read_bytes()), "ABI_debt_sha256": abi_hash, "history_sha256": history_hash, "new_test_functions_total": 24, "new_literal_cases_total": 46, "delta_new_functions": 1, "delta_literal_cases": 1, "all_original23fn45_and_other8": "BYTE_AST_PAYLOAD_ORACLE_LIMIT_HELD", "physical": "ORIGINAL7_RAW_HELD_NEW3_ABSENT_ALL10_P5_HOLD", "independent_review": "OPEN; author evidence only, no self-C0", "runtime": "ALL_NEW46_UNRUN_NO_IMPORTS_DB_PYTEST_NATIVE_GATES", "next": "Root independent OPEN1 delta/new control review, original frozen TEST4 review, P5 physical handover/current dependency qualification, then governed original acceptance/native lifecycle/export/install/release. Exact missing Core Root-export/native binding remains HOLD. Full phases5/6 OPEN."}
save("CHECKPOINT.json", checkpoint)

# Final custody check, after evidence freeze. Never inspect any protected bootstrap path.
for rel, expected in cp["before"].items():
    path = R / rel
    assert not path.exists() if expected == "ABSENT_NEW_PATH" else sha(path.read_bytes()) == expected, rel
for rel, expected in cp["candidate10_sha256"].items():
    assert sha((S / "candidate" / rel).read_bytes()) == expected, rel
for rel, expected in after_hashes.items():
    assert sha((Q / "candidate" / rel).read_bytes()) == sha((F / "candidate" / rel).read_bytes()) == expected, rel
print(json.dumps({"checkpoint": str(F / "CHECKPOINT.json"), "sha256": sha((F / "CHECKPOINT.json").read_bytes()), "source_proof": proof_hash, "static": static_hash, "ABI": abi_hash, "selectors": sha(selector_path.read_bytes()), "delta_selectors": sha(delta_selector_path.read_bytes()), "source2": {rel: after_hashes[rel] for rel in sorted(allowed)}, "counts": [len(census), sum(x["cases"] for x in census)], "status": checkpoint["status"]}, ensure_ascii=False, indent=2))
