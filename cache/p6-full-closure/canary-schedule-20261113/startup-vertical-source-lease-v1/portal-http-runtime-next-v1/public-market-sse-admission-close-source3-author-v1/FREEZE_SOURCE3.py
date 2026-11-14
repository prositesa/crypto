"""Ignored source proof tool: stdlib only, no product/tests/predicates executed."""
from pathlib import Path
import ast
import collections
import copy
import datetime
import difflib
import hashlib
import json
import re

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-public-market-stream"
H = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1"
A = Path("\\\\?\\" + str(H / "public-market-sse-admission-close-source3-author-v1"))
F = A / "checkpoint-002-final-source3"
CORE = "src/trader_dash/core.py"
UNIT = "tests/unit/dash/test_core_market.py"
ARCH = "tests/architecture/test_tripwires.py"
OLD_FAIL = "test_real_core_close_between_updates_is_clean_eof_without_reconnect_or_replay"
NEW_FAIL = "test_real_core_unlink_before_next_refuses_currentness_and_retires_without_reconnect"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(name, packet):
    path = F / name
    assert not path.exists(), path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(packet, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return sha(path.read_bytes())


def topdefs(text):
    return {n.name: n for n in ast.parse(text).body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}


def all_defs(text):
    found = {}

    def walk(parent, prefix=""):
        for node in ast.iter_child_nodes(parent):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = prefix + node.name
                found[name] = node
                walk(node, name + ".")
            else:
                walk(node, prefix)

    walk(ast.parse(text))
    return found


def span(text, node):
    first = min([node.lineno, *(d.lineno for d in node.decorator_list)])
    return "".join(text.splitlines(keepends=True)[first - 1 : node.end_lineno])


def case_row(rel, name, node):
    cases, parameters = 1, []
    for dec in node.decorator_list:
        if not (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == "parametrize"):
            continue
        names = ast.literal_eval(dec.args[0])
        names = [n.strip() for n in names.split(",")] if isinstance(names, str) else list(names)
        assert all(isinstance(n, str) and n != "request" for n in names)
        values = dec.args[1]
        assert isinstance(values, (ast.List, ast.Tuple))
        cases *= len(values.elts)
        ids = [kw.value for kw in dec.keywords if kw.arg == "ids"]
        if ids:
            assert len(ids) == 1
            actual_ids = ast.literal_eval(ids[0])
            assert len(actual_ids) == len(values.elts) == len(set(actual_ids))
        parameters.append({"names": names, "literal_rows": len(values.elts), "payload_AST_sha256": sha(ast.dump(values, include_attributes=False).encode("utf-8"))})
    return {"selector": rel + "::" + name, "cases": cases, "parameters": parameters}


def apply_diff(original, patch, reverse=False):
    if not patch:
        return original
    old = original.decode("utf-8").splitlines(keepends=True)
    lines = patch.decode("utf-8").splitlines(keepends=True)
    assert lines[0].startswith("--- ") and lines[1].startswith("+++ ")
    output, cursor, index = [], 0, 2
    while index < len(lines):
        match = re.fullmatch(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@\n", lines[index])
        assert match, lines[index]
        o, oc, n, nc = match.groups()
        start, count = (n, nc) if reverse else (o, oc)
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
                assert old[cursor] == body
                cursor += 1
            if sign in " +":
                output.append(body)
            assert sign in " +-"
            index += 1
    output.extend(old[cursor:])
    return "".join(output).encode("utf-8")


own = load(A / "CLAIM.json")
root_path = H / "public-market-sse-admission-close-source3-claim-v1/CLAIM.json"
assert sha(root_path.read_bytes()) == "4efc8aa0435e0032997061c45ed671809251fe5e0ee5f065a3be74a1031b358d"
assert sha((H / "public-market-sse-failed1-close-diagnosis-v1/RESULT.json").read_bytes()) == "a07547b506bf47fee1f0a2d09e1cf38b6aa2985e9d62b65181494945562c8180"
static = load(A / "static-002/RESULT.json")
assert static["source3_before"] == static["source3_after"] and len(static["checks"]) == 3
assert all(row["exit"] == 0 for row in static["checks"])
before, after, after_hashes = {}, {}, {}
for rel, expected in own["before_source9"].items():
    before[rel] = (A / "before" / rel).read_bytes()
    after[rel] = (W / rel).read_bytes()
    assert sha(before[rel]) == expected
    if rel not in {CORE, UNIT, ARCH}:
        assert after[rel] == before[rel]
    else:
        assert sha(after[rel]) == static["source3_after"][rel]
        compile(ast.parse(after[rel].decode("utf-8"), filename=rel), rel, "exec")
    after_hashes[rel] = sha(after[rel])
for rel, expected in own["effective6"].items():
    assert sha((R / rel).read_bytes()) == expected

old_core, new_core = before[CORE].decode("utf-8"), after[CORE].decode("utf-8")
oc, nc = all_defs(old_core), all_defs(new_core)
assert oc.keys() == nc.keys()
changed_core = [name for name in oc if span(old_core, oc[name]) != span(new_core, nc[name])]
assert set(changed_core) == {"_MarketChannel", "_MarketChannel.next"}
for name in set(oc) - set(changed_core):
    assert ast.dump(oc[name], include_attributes=False) == ast.dump(nc[name], include_attributes=False)
old_next, new_next = span(old_core, oc["_MarketChannel.next"]), span(new_core, nc["_MarketChannel.next"])
assert old_core.replace(old_next, new_next, 1) == new_core
assert new_core.replace(new_next, old_next, 1) == old_core

old_unit, new_unit = before[UNIT].decode("utf-8"), after[UNIT].decode("utf-8")
ou, nu = topdefs(old_unit), topdefs(new_unit)
assert OLD_FAIL not in nu and NEW_FAIL not in ou
for name in set(ou) - {OLD_FAIL}:
    assert span(old_unit, ou[name]) == span(new_unit, nu[name])
    assert ast.dump(ou[name], include_attributes=False) == ast.dump(nu[name], include_attributes=False)
new_unit_names = set(nu) - set(ou)
new_unit_tests = sorted(n for n in new_unit_names if n.startswith("test_") and n != NEW_FAIL)
assert len(new_unit_tests) == 4
unit_inverse = copy.deepcopy(ast.parse(new_unit))
keep = []
for node in unit_inverse.body:
    if isinstance(node, ast.ImportFrom) and node.module == "tests.support.journal_wait":
        assert [(x.name, x.asname) for x in node.names] == [("FUNCTIONAL_JOURNAL_WAIT_MS", None)]
        continue
    if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "_ADMISSION_WAIT_S" for t in node.targets):
        continue
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        if node.name == NEW_FAIL:
            keep.append(copy.deepcopy(ou[OLD_FAIL]))
            continue
        if node.name in new_unit_names:
            continue
    keep.append(node)
unit_inverse.body = keep
assert ast.dump(unit_inverse, include_attributes=False) == ast.dump(ast.parse(old_unit), include_attributes=False)

old_arch, new_arch = before[ARCH].decode("utf-8"), after[ARCH].decode("utf-8")
oa, na = topdefs(old_arch), topdefs(new_arch)
changed_arch = [n for n in oa if span(old_arch, oa[n]) != span(new_arch, na[n])]
assert set(changed_arch) == {"_portal_market_owned_try", "_assert_portal_market_updates", "test_portal_market_fourth_channel_refuses_same_raw_mutants"}
for name in set(oa) - set(changed_arch):
    assert span(old_arch, oa[name]) == span(new_arch, na[name])
    assert ast.dump(oa[name], include_attributes=False) == ast.dump(na[name], include_attributes=False)
new_arch_names = set(na) - set(oa)
assert new_arch_names == {"test_portal_market_initial_currentness_failure_requires_owned_refusal_and_retirement"}
arch_inverse = copy.deepcopy(ast.parse(new_arch))
arch_inverse.body = [copy.deepcopy(oa[n.name]) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in changed_arch else n for n in arch_inverse.body if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) or n.name not in new_arch_names]
assert ast.dump(arch_inverse, include_attributes=False) == ast.dump(ast.parse(old_arch), include_attributes=False)
prefix = old_arch
for name in changed_arch:
    prefix = prefix.replace(span(old_arch, oa[name]), span(new_arch, na[name]), 1)
assert new_arch == prefix + "\n\n" + span(new_arch, na[next(iter(new_arch_names))])
legacy = "test_portal_market_fourth_channel_refuses_same_raw_mutants"
old_rows = ast.literal_eval(oa[legacy].decorator_list[0].args[1])
new_rows = ast.literal_eval(na[legacy].decorator_list[0].args[1])
assert len(old_rows) == len(new_rows) == 31
row_changes = [(i, x, z) for i, (x, z) in enumerate(zip(old_rows, new_rows, strict=True)) if x != z]
assert row_changes == [(22, ("_MarketChannel", "next", "if task.done():", "if True:"), ("_MarketChannel", "next", "if task is not None and task.done():", "if True:"))]

# Source text only: unique literal inverse/parse preflight; never invoke predicates/scanner.
mutant_preflight = []
def selected_method(owner, method):
    owner_tree = ast.parse(new_core)
    if owner != "module":
        owner_tree = next(n for n in owner_tree.body if isinstance(n, ast.ClassDef) and n.name == owner)
    return next(n for n in owner_tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == method)

mutants = [(owner, method, old, new, "existing31") for owner, method, old, new in new_rows]
admission_node = na[next(iter(new_arch_names))]
admission_rows = ast.literal_eval(admission_node.decorator_list[0].args[1])
assert len(admission_rows) == 10
mutants += [("_MarketChannel", "next", old, new, "new10") for old, new in admission_rows]
for owner, method, old, new, group in mutants:
    node = selected_method(owner, method)
    original_span = span(new_core, node)
    assert original_span.count(old) == 1, (group, owner, method, old)
    changed_span = original_span.replace(old, new, 1)
    assert changed_span.replace(new, old, 1) == original_span
    altered = new_core.replace(original_span, changed_span, 1)
    ast.parse(altered)
    mutant_preflight.append({"group": group, "owner": owner, "method": method, "unique_span_inverse_parses": True})

# Actual executable helper/call reach in the old source, not quoted predicate fragments.
def edges(nodes):
    return {name: {n.func.id for n in ast.walk(node) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in nodes} for name, node in nodes.items()}

def path_to(start, graph, targets):
    queue = collections.deque([[start]])
    while queue:
        path = queue.popleft()
        if path[-1] in targets:
            return path
        for child in sorted(graph[path[-1]] - set(path)):
            queue.append([*path, child])
    return None

ug, ag = edges(ou), edges(oa)
unit_roots = {name for name, node in ou.items() if any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "next" for n in ast.walk(node))}
affected_old = []
for name, node in ou.items():
    if not name.startswith("test_") or name == OLD_FAIL:
        continue
    path = [name, "_healthy"] if "_healthy" in ug[name] else path_to(name, ug, unit_roots)
    assert path is not None
    row = case_row(UNIT, name, node)
    row.update({"reason": "Executable original scenario reaches changed next admission/owned task fence directly or through genuine original healthy/waiting helper; source changes, not an unchanged-test shortcut.", "lexical_call_path": [*path, "_MarketChannel.next"], "original_definition_bytes_AST_held": True})
    affected_old.append(row)
for name, node in oa.items():
    if not name.startswith("test_"):
        continue
    path = path_to(name, ag, {"_assert_portal_market_updates"})
    if not path:
        continue
    row = case_row(ARCH, name, node)
    row.update({"reason": "Old positive or mutant test consumes actual fourth-channel next shape via original network/market context -> changed updates/owned-try predicate. No mere source string match.", "lexical_call_path": path, "body_bytes_held": ast.get_source_segment(old_arch, node) == ast.get_source_segment(new_arch, na[name]), "decorator_companion": "Only row22 BEFORE literal follows explicit nullable task guard; unsafe ifTrue AFTER and other30 payloads held." if name == legacy else "EXACT"})
    affected_old.append(row)
assert len(affected_old) == 24 and sum(row["cases"] for row in affected_old) == 118
assert sum(row["cases"] for row in affected_old if row["selector"].startswith(UNIT)) == 51
new_failed = [case_row(UNIT, NEW_FAIL, nu[NEW_FAIL])]
new_failed += [case_row(UNIT, name, nu[name]) for name in new_unit_tests]
new_failed += [case_row(ARCH, name, na[name]) for name in sorted(new_arch_names)]
assert len(new_failed) == 6 and sum(row["cases"] for row in new_failed) == 16
unit_census = [case_row(UNIT, n, node) for n, node in nu.items() if n.startswith("test_")]
assert len(unit_census) == 22 and sum(row["cases"] for row in unit_census) == 57

docs = load(A / "docs-companion-claim-v1/EDIT_PROOF.json")
doc_paths = ["AGENTS.md", "docs/spec/mistakes-ledger.md"]
for rel in doc_paths:
    before[rel] = (A / "docs-companion-claim-v1/before" / rel).read_bytes()
    after[rel] = (W / rel).read_bytes()
    assert sha(before[rel]) == docs["before"][rel] and sha(after[rel]) == docs["after"][rel]
assert after[doc_paths[0]].decode("utf-8").replace(docs["AGENTS_exact_insert"], "", 1).encode("utf-8") == before[doc_paths[0]]
assert before[doc_paths[1]] + docs["ledger_exact_append"].encode("utf-8") == after[doc_paths[1]]
assert load(A / "docs-companion-claim-v1/OWN_HF_CLAIM_COMMIT.json")["head"] == "ba15c72933f00f0bda2182d37b6b962c4a8708c9"

assert not F.exists()
F.mkdir()
patches = {}
for rel, raw in after.items():
    path = F / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    patch = "".join(difflib.unified_diff(before[rel].decode("utf-8").splitlines(keepends=True), raw.decode("utf-8").splitlines(keepends=True), fromfile="a/" + rel, tofile="b/" + rel)).encode("utf-8")
    assert apply_diff(before[rel], patch) == raw and apply_diff(raw, patch, reverse=True) == before[rel]
    target = F / "patches" / (rel + ".patch")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(patch)
    patches[rel] = {"before": sha(before[rel]), "after": sha(raw), "patch_sha256": sha(patch), "forward_reverse_byte_exact": True}

now = datetime.datetime.now(datetime.UTC).isoformat()
selectors_hash = save("SELECTORS_NEW_AND_FAILED.json", {"at": now, "functions": 6, "cases": 16, "rows": new_failed, "old_failed_alias": {"from": UNIT + "::" + OLD_FAIL, "to": UNIT + "::" + NEW_FAIL, "old_oracle": "UNQUALIFIED; actual FileNotFound before any read, original8243 retained"}, "runtime": "ALL16_UNRUN"})
affected_hash = save("EXACT_AFFECTED_OLD_CONTEXTS.json", {"at": now, "functions": 24, "cases": 118, "unit17fn51": True, "architecture7fn67": True, "rows": affected_old, "roots": {"unit_executable_next_consumers": sorted(unit_roots), "architecture_next_predicate": "_assert_portal_market_updates", "architecture_support": "_portal_market_owned_try optional task lifetime"}, "qualification": "Old nested scenario bodies are real callbacks to original hubrig.run_hub, and helper calls are executable AST expressions. This is lexical/callreach source qualification, not measured new runtime coverage. Actual broad original PG/import-graph affected set remains authority; no packet override.", "unaffected_typechecking1": "Original binding-only relocation test/inputs/imports/protected aliases/socket attribute shape held; keep original receipt/source, no replay without a concrete change. Do not relabel it as new-source runtime.", "old66_and53": "Original e91 actual66P1F and prior21ef53P67F remain source-specific; all relevant new next/predicate consumers named, no claim all66 unaffected or synthetic120GREEN.", "runtime": "UNRUN_ON_SOURCE3"})
census_hash = save("CENSUS.json", {"at": now, "unit_total_functions": 22, "unit_total_cases": 57, "unit_total_rows": unit_census, "new_failed_functions": 6, "new_failed_cases": 16, "old_affected_functions": 24, "old_affected_cases": 118, "union_functions": 30, "union_cases": 134, "all_literal_parametrize_names_no_request": True, "new10_ids_unique_exact": True, "runtime": "ALL_UNRUN_ON_SOURCE3"})
proof_hash = save("SOURCE_PROOF.json", {"at": now, "Root_beforeclaim_sha256": sha(root_path.read_bytes()), "author_beforeclaim_sha256": sha((A / "CLAIM.json").read_bytes()), "before_source9": own["before_source9"], "after_source9": after_hashes, "effective6": own["effective6"], "other6_Domain5_scopegrant_raw_exact": True, "Core_only_changed_definitions_including_enclosing_class": changed_core, "Core_whole_module_byte_AST_inverse": True, "Core_all_other_original_definitions_bytes_AST_exact": len(oc) - len(changed_core), "Core_semantics": "Trusted scope acquisition outside error-owned try; original exclusive admission check outside cleanup preserves existing read. Native currentness inside original try before actual task creation; nullable real-task local before try and nonNone/done finally. Original handlers/result/decode/counter/EOF/retained close body held. No endpoint/peer/source/UID/frame/5s/grant or retry change.", "unit_original_other17tests51_and_role_helpers_bytes_AST_exact": True, "unit_whole_module_AST_inverse": True, "unit_changed_old_case": {"old": OLD_FAIL, "new": NEW_FAIL, "old_oracle": "Unqualified under original current endpoint contract", "new": "Real Core close/unlink -> fixed typed native-currentness refusal + actual once owned retirement, no read/reconnect", "functional_wait": "Only this changed oldfailed case uses existing FUNCTIONAL_JOURNAL_WAIT_MS instead of old3s functional scheduling wait; product5s and old51 limits exact."}, "unit_new_defs": sorted(new_unit_names), "new_genuine_controls": ["Original observed EventSubscription close with listener/path current; actual empty-read task must complete successfully before EOF accepted, original delivered counter bounds/drains complete frames", "Idle actual pathname unlink BEFORE real server close to make currentness revocation precede EOF wakeup deterministically; true empty-read candidate plus FileNotFound task failure refuses", "Illegal concurrent next refuses without cancelling original healthy read; actual later genuine update and normal retirement", "Actual renamed native socket path triggers initial refusal; original writer.wait_closed delegates real close then raises secondary; mapped refusal/actual consumer primary+once held debt, exact source/path restoration and fresh original health"], "ARCH_changed_old_functions": changed_arch, "ARCH_all_other187_defs_bytes_AST_exact": True, "ARCH_whole_module_byte_AST_inverse": True, "ARCH_legacy31_literal_companion_only": row_changes, "ARCH_mutant_literal_preflight41": mutant_preflight, "no_predicate_scanner_or_runtime_execution": True, "docs2_before_claim": sha((A / "docs-companion-claim-v1/CLAIM.json").read_bytes()), "docs2_before_edit_claim_commit": "ba15c72933f00f0bda2182d37b6b962c4a8708c9", "docs2_exact_insert_append_inverse": True, "all_source9_docs2_full_byte_patch_inverses": patches, "runtime": "Author source proof only; independent review/actual tests remain OPEN, no self-C0."})
static_hash = save("STATIC.json", {"source3": static["source3_after"], "receipt_sha256": sha((A / "static-002/RESULT.json").read_bytes()), "checks": static["checks"], "source_before_after_exact": True, "AST_compile3": True, "runtime": "NO_PRODUCT_TEST_IMPORTS_OR_EXECUTION"})
history_hash = save("HISTORY.json", {"actual_old_failed67_66P1F_sha256": "8243bc59a65ad172db1a83e114dc3bfa54a994e79f3ef94bd257e6443670a032", "actual_original120_53P67F_sha256": "59943dc8e4c3b074274959c5f589d04a58da3a8edb1a3581ad11ff43d872e311", "diagnosis_sha256": "a07547b506bf47fee1f0a2d09e1cf38b6aa2985e9d62b65181494945562c8180", "static001_refusal_and_raw_snapshots": sha((A / "static-001/RESULT.json").read_bytes()), "static001_limits": "Only style/format15 refusals. No imports/tests or claim of runtime failure/cure.", "static002_PASS": sha((A / "static-002/RESULT.json").read_bytes()), "agent_dispatch_refusals_no_agent_started": sha((A / "UNIT_SUBLEASE_UNASSIGNED.json").read_bytes()), "docs2_beforeclaim_HF": sha((A / "docs-companion-claim-v1/OWN_HF_CLAIM_COMMIT.json").read_bytes()), "freeze001_preparation_refusal_sha256": sha((A / "FREEZE_001_PREPARATION_REFUSAL.json").read_bytes()), "old_passes": "Retained with original source; explicit actual changed dependency qualification118, no blind replay/retag/synthetic whole120GREEN"})
checkpoint = {"format": "p6.market-sse-admission-close-source3-checkpoint.v1", "at_utc": now, "owner": "/root/p6_disable_role_review source3+explicitdocs2+ownHF; Root custody after publication", "status": "SOURCE3_DOCS2_STATIC_PASS_REVIEW_RUNTIME_NATIVE_PHASE_OPEN", "root_claim_sha256": sha(root_path.read_bytes()), "own_claim_sha256": sha((A / "CLAIM.json").read_bytes()), "docs2_beforeclaim_commit": "ba15c72933f00f0bda2182d37b6b962c4a8708c9", "source9": after_hashes, "docs2": {rel: sha(after[rel]) for rel in doc_paths}, "before_source9": own["before_source9"], "effective6": own["effective6"], "sourceproof_sha256": proof_hash, "static_sha256": static_hash, "selectors_new_failed_sha256": selectors_hash, "exact_affected_old_sha256": affected_hash, "census_sha256": census_hash, "history_sha256": history_hash, "new_failed6fn16": True, "affected_old24fn118": True, "union30fn134": True, "all_runtime": "UNRUN_ON_SOURCE3; no imports/pytest/Docker/SSH/native/build", "publication": "Pending same source3+docs2+ownHF fixcommit; actual head/tree/remote in SOURCE_COMMIT companion after verified push", "next": "Root nonauthor integrated delta review, original currentPG/import graph source qualification, P5 coordinated window for exact134; no override of broad gate authority. Native/default/HTTP STREAM/fullpayload/wholegates/merge/release/full6 OPEN"}
save("CHECKPOINT.json", checkpoint)
for rel, expected in after_hashes.items():
    assert sha((W / rel).read_bytes()) == sha((F / rel).read_bytes()) == expected
for rel in doc_paths:
    assert (W / rel).read_bytes() == after[rel]
print(json.dumps({"path": str(F / "CHECKPOINT.json"), "checkpoint_sha256": sha((F / "CHECKPOINT.json").read_bytes()), "sourceproof": proof_hash, "static": static_hash, "new_failed": selectors_hash, "affected_old": affected_hash, "census": census_hash, "source3": static["source3_after"], "counts": {"new_failed": [6, 16], "old_affected": [24, 118], "union": [30, 134]}}, ensure_ascii=False, indent=2))
