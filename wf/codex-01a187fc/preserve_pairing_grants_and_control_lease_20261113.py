"""Freeze exact local-network grants and claim two causal lifecycle controls."""
from pathlib import Path
import ast
import datetime
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-portal-pairing"
E = R / ".cache/p6-full-closure/early-portal-20261113/pairing-architecture-preflight-v1"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
names = ["tests/architecture/rules/scope_portal.py", "tests/architecture/test_tripwires.py"]
original = {name: subprocess.check_output(["git", "show", "55596c6d63f497acac0e83afba924d6f8bd43c4e:" + name], cwd=W) for name in names}
current = {name: (W / name).read_bytes() for name in names}
old_test = original[names[1]].decode("utf-8")
new_test = current[names[1]].decode("utf-8")
prefix = new_test.split("\n\ndef _assert_portal_pairing_network_context(", 1)[0]
prefix = prefix.replace("    EARLY_PORTAL_GRANTS,\n", "", 1)
new_wiring = """# Phase 6 Linux L12 / brain B11: exact local operator pairing networking only.
BEFORE_EARLY_PORTAL_PACKAGES = CODE_PACKAGES
BEFORE_EARLY_PORTAL_GRANTS = ALL_GRANTS
CODE_PACKAGES |= EARLY_PORTAL_PACKAGES
ALL_GRANTS += EARLY_PORTAL_GRANTS"""
old_wiring = """# Phase 6 Linux L12 / brain B11: the early portal package, with no scope grants.
BEFORE_EARLY_PORTAL_PACKAGES = CODE_PACKAGES
CODE_PACKAGES |= EARLY_PORTAL_PACKAGES"""
assert prefix.count(new_wiring) == 1
prefix = prefix.replace(new_wiring, old_wiring, 1)
assert prefix.rstrip("\n") == old_test.rstrip("\n")
old_tree, new_tree = ast.parse(old_test), ast.parse(new_test)
old_functions = {node.name: ast.dump(node, include_attributes=False) for node in old_tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
new_functions = {node.name: ast.dump(node, include_attributes=False) for node in new_tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
assert all(new_functions[name] == value for name, value in old_functions.items())
assert set(new_functions) - set(old_functions) == {
    "_assert_portal_pairing_network_context",
    "test_early_portal_pairing_network_grants_are_exact_live_and_bounded",
    "test_early_portal_pairing_grant_does_not_admit_another_transport",
}
helper = next(node for node in new_tree.body if isinstance(node, ast.FunctionDef) and node.name == "_assert_portal_pairing_network_context")
namespace = {"ast": ast}
exec(compile(ast.Module(body=[helper], type_ignores=[]), "<host-AST-context-only>", "exec"), namespace)
product = (W / "src/trader_dash/pairing.py").read_text(encoding="utf-8")
namespace[helper.name](product)
mutant_function = next(node for node in new_tree.body if isinstance(node, ast.FunctionDef) and node.name == "test_early_portal_pairing_grant_does_not_admit_another_transport")
replacement_node = next(node for node in mutant_function.body if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name) and node.targets[0].id == "replacements")
replacements = ast.literal_eval(replacement_node.value)
mutants = [product.replace(before, after, 1) for before, after in replacements.values()]
mutants.append(product + "\nforeign = socket.socket(socket.AF_INET, socket.SOCK_STREAM)\n")
assert len(mutants) == 8
for source in mutants:
    assert source != product
    try:
        namespace[helper.name](source)
    except AssertionError:
        continue
    raise AssertionError("Foreign transport/authority context escaped the static invariant")
packet = json.loads((R / ".cache/p6-full-closure/early-portal-20261113/pairing-author-v1/checkpoint-002/CHECKPOINT.json").read_bytes())
assert all(sha((W / name).read_bytes()) == row["sha256"] for name, row in packet["files"].items())
assert all(sha((W / name).read_bytes()) == pin for name, pin in packet["base_original_device5_byte_exact"].items())
review = R / ".cache/p6-full-closure/early-portal-20261113/pairing-review-v1/INDEPENDENT_SOURCE_REVIEW.json"
assert sha(review.read_bytes()) == "d0753a4884b86f7a1033531f9b475290757e27ac25d008d9fda61dc8c6f9ee01"
proof = {
    "status": "ROOT_ARCHITECTURE_SOURCE_ONLY_ALL9_RUNTIME_UNRUN",
    "source": {name: sha(raw) for name, raw in current.items()},
    "old_named_function_count": len(old_functions),
    "all_old_named_function_AST_exact": True,
    "whole_old_module_prefix_recovered_after_only_new_import_wiring_suffix_removed": True,
    "original_product4_and_device5_byte_exact": True,
    "host_static_current_context_pass_and_eight_mutants_refused": True,
    "qualification": "Host AST predicates only, no product imports, pytest/native or positive UID admission",
    "no_scanner_or_restricted_grant_change": True,
    "prior_refusals": "first-static PT018 and context-review-refusal wrong _frame receive ownership retained; corrected original _exact1/_frame1 map",
}
(E / "ROOT_SOURCE_PROOF.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8", newline="\n")
proof_sha = sha((E / "ROOT_SOURCE_PROOF.json").read_bytes())
utc = datetime.datetime.now(datetime.timezone.utc).isoformat()
now = (
    f"ANSWER {utc} TO ROOT / CODEX-P5: PR187 Pair55596 integratedsource d075 OPEN2, unmeasured cancelled-beforeentry acceptedFD cleanup andunknownlistenercleanup primarynotification. "
    "Root RELEASES samePairauthor TESTS-ONLY new2actualSocket/Taskmechanicscontrols in existingtest_pairing.py; original51AST/production4/base5 held, no fake1002/1003/admissionpass. HTTP4 currentcoherent9c2 saved before ownerprioritizesboundedPairrepair; no requiredscopefreeze. "
    f"Root exactnetwork2 sourceproof{proof_sha}: four namedSCOPE-NET grants forfiveactualfindings(importsocket1/recv2/accept1/sendall1), oldfunctionsAST/wholeoldmoduleprefix recovered. "
    "Only actualfixedAF_UNIX1002server/1003peer/path/kerneloption context and9newinvariantcases; hostcurrentAST+8mutantsqualifiedNOTnative. "
    "InitialRootPT0182assertions/context_io map refusal preserved; exactoldnative _exact1/_frame1 ownership corrected beforeanytest; no product/scanner/restrictedgrants changed. "
    "Root currentPG and firsthealthycodec/endpoint+actualnew2baseline next; independentRoot2permissiondelta review pending. Pair51+Root9+new2 runtimeUNRUN. "
    "AUTO02originalformal4 TERMINAL7634PASS/CLEAN/all2495 actual46ec364dfcd7b49b131118a0e30f63036d941e3a8eb4f09efd218a18b360e619; source2dd/repaired1PASS5617/IR661, original9b73RED retained. "
    "Coreformal5PASS7699/7c948, Deviceformal6PASS3162/db5e; nativeverdict8source735e/static3840/39UNRUN awaitsRootpreservation. "
    "No nativeUID/default/SSE/readerrelease/finaltrain/merge/deploy/full6 acceptance."
)
for root, branch in [(W, "codex/p6-portal-pairing"), (R, "main")]:
    assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=root).strip()
    assert not subprocess.check_output(["git", "status", "--porcelain", "--", "docs/HANDOFF.md"], cwd=root).strip()
    docs = ["docs/HANDOFF.md"]
    before = {name: (root / name).read_bytes() for name in docs}
    texts = {name: raw.decode("utf-8").replace("\r\n", "\n") for name, raw in before.items()}
    marker = "## Now (current entries only)\n"
    arabic = "## ملخص للمستخدم (Arabic summary for the user)\n"
    assert texts[docs[0]].count(marker) == texts[docs[0]].count(arabic) == 1
    lines = texts[docs[0]].replace(marker, marker + "\n" + now + "\n", 1).splitlines()
    for i, line in enumerate(lines):
        if line.startswith("| P6 portal operator pairing Unix transport |"):
            cells = line.split("|")
            cells[2] = " Codex01a1d35d-6f16 / Pairauthor controls / Coreauthor IR / Rootgrants / win-naji; DRAFT PR187 "
            cells[3] = f" Pair4IRd075OPEN2 sourceonly; TESTS-ONLY2mechanics RELEASED/original51+product4fixed. Rootnetwork2proof{proof_sha[:8]}/oldASTheld/9newcasesUNRUN; currentPG+healthy/baselineNEXT. NativeUID1002/1003/SSH/IMAGE/HTTP/default/full6OPEN. "
            lines[i] = "|".join(cells)
        elif line.startswith("| P6 automatic post-signin canary producer |"):
            cells = line.split("|")
            cells[3] = " Current2dd originalformalFULL4 actualaffected7634PASS/CLEAN/all2495held46ec; repaired1PASS5617/IR661. Original9b73RED preserved. Durableverdict/backoff/startupSTATUS/native/default/finaltrain/full6OPEN. "
            lines[i] = "|".join(cells)
    texts[docs[0]] = ("\n".join(lines) + "\n").replace(arabic, arabic + "\n- نجح فحص الاستئناف الكامل في٧٦٣٤ اختبارًا. مراجعة قناة الاقتران حددت حالتي إنهاء موارد تُعالج بضوابط سببية قبل الإصلاح؛ نطاقها محفوظ، وبقية متطلبات٦ مستمرة. الفحوص الأصلية والنشر والقبول الكامل باقية.\n", 1)
    if root == W:
        for name in ["AGENTS.md", "docs/spec/mistakes-ledger.md"]:
            docs.append(name)
            before[name] = (root / name).read_bytes()
            texts[name] = before[name].decode("utf-8").replace("\r\n", "\n")
        stop = "## 5. Before you stop (or when a usage limit is near)"
        rule = "- Local network grants name each actual static finding and pin its real method ownership, endpoint, address family and kernel identity source. Check the positive AST predicate against current source before native tests, then reject altered authority/transport contexts; preserve all previous tests and original scanner/restricted grants.\n\n"
        assert texts["AGENTS.md"].count(stop) == 1 and rule not in texts["AGENTS.md"]
        texts["AGENTS.md"] = texts["AGENTS.md"].replace(stop, rule + stop, 1)
        texts["docs/spec/mistakes-ledger.md"] += (
            "\n\n### 2026-11-13 Root / Phase6: exact portal network findings and positive context preflight\n\n"
            "Unchanged scanner found importsocket1/recv2/accept1/sendall1 on frozen Pair4. Four exact local SCOPE-NET rows and nine source-context controls add no restricted grant or scanner exception. Root first-static PT018 and incorrect expected receive ownership were caught and preserved before runtime; actual original _exact1/_frame1 map corrected, positive host AST passes and eight altered authority/transport contexts refuse. All original module functions and prefix are recovered exactly after only added import/wiring/new suffix. Host conftest path-only adapter is not a Linux gate or positive UID proof. Pair integrated d075 has two separate source lifecycle findings; production4 remains held and two genuine resource DATA controls are released before a bounded repair. All51+9 runtime UNRUN here.\n"
        )
    for name in docs:
        path = root / name
        temporary = path.with_name("." + path.name + ".pair-grants.tmp")
        assert not temporary.exists()
        temporary.write_text(texts[name], encoding="utf-8", newline="\n")
        assert path.read_bytes() == before[name]
        os.replace(temporary, path)
    staged = [*names, *docs] if root == W else docs
    subprocess.run(["git", "add", "--", *staged], cwd=root, check=True)
    subprocess.run(["git", "commit", "-m", "Bound portal pairing grants to native local transport and claim lifecycle controls"], cwd=root, check=True)
    subprocess.run(["git", "push", "origin", branch], cwd=root, check=True)
    if root == W:
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
        tree = subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], cwd=root, text=True).strip()
        (E / "ROOT_ARCHITECTURE_FREEZE.json").write_text(json.dumps({"head": head, "tree": tree, "count": 2503, "files": proof["source"], "proof_sha256": proof_sha, "runtime": "UNRUN"}, indent=2) + "\n", encoding="utf-8", newline="\n")
        print("PAIRING_ARCHITECTURE_FREEZE", head, tree, proof_sha, flush=True)
print("PAIRING_GRANTS_AND_MECHANICS_CONTROL_LEASE_PUBLISHED")
