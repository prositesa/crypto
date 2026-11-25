"""Read immutable Python imports as DATA and claim one never-merge mutation."""

import ast
import hashlib
import json
from pathlib import Path
import subprocess

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/mut-p6-r8-primary-01a20b61-never-merge"
A = Path(__file__).resolve().parent
HEAD = "a7300bcf79398162ae9bd8bac1044736d1ebcb3c"
BASELINE = "193083527afabd016c82dc9f4e275241c1a0029e"
SUBJECT = "tests/unit/deploy/brain_process_controls.py"
ORACLE = "tests/unit/deploy/test_brain_process_control_errors.py"


def git(*args):
    return subprocess.check_output(["git", "-C", str(W), *args])


def tree(head):
    rows = {}
    for record in git("ls-tree", "-r", "-z", head).split(b"\0"):
        if record:
            meta, path = record.split(b"\t", 1)
            mode, kind, oid = meta.decode().split()
            rows[path.decode()] = (mode, kind, oid)
    return rows


def modules_of(path):
    p = path.removeprefix("src/").removesuffix(".py").replace("/", ".")
    return p.removesuffix(".__init__")


assert git("rev-parse", "HEAD").decode().strip() == HEAD
assert not git("status", "--porcelain")
now, old = tree(HEAD), tree(BASELINE)
module_paths = {modules_of(p): p for p in now if p.endswith(".py") and p.startswith(("src/", "tests/", "deploy/"))}
payloads = {}
external = set()
skipped_typing = 0


def payload(path):
    if path not in payloads:
        payloads[path] = git("cat-file", "blob", now[path][2])
    return payloads[path]


def imports(node):
    global skipped_typing
    if isinstance(node, ast.If) and isinstance(node.test, ast.Name) and node.test.id == "TYPE_CHECKING":
        skipped_typing += 1
        for item in node.orelse:
            yield from imports(item)
        return
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        yield node
    for child in ast.iter_child_nodes(node):
        yield from imports(child)


def module_files(module):
    result = []
    segments = module.split(".")
    for end in range(1, len(segments) + 1):
        candidate = module_paths.get(".".join(segments[:end]))
        if candidate is not None:
            result.append(candidate)
    return result


roots = [SUBJECT, ORACLE]
for name in ("conftest.py", "tests/conftest.py", "tests/unit/conftest.py", "tests/unit/deploy/conftest.py"):
    if name in now:
        roots.append(name)
pending = list(roots)
seen = set()
while pending:
    path = pending.pop()
    if path in seen:
        continue
    seen.add(path)
    current_module = modules_of(path)
    package = current_module if path.endswith("/__init__.py") else current_module.rpartition(".")[0]
    for item in imports(ast.parse(payload(path), filename=path)):
        if isinstance(item, ast.Import):
            names = [alias.name for alias in item.names]
        else:
            prefix = package.split(".")
            if item.level:
                prefix = prefix[: len(prefix) - item.level + 1]
                base = ".".join([*prefix, *([item.module] if item.module else [])])
            else:
                base = item.module or ""
            names = [base, *(base + "." + alias.name for alias in item.names if alias.name != "*")]
        for name in names:
            targets = module_files(name)
            if targets:
                pending.extend(targets)
            else:
                external.add(name.split(".")[0])
config = [name for name in now if name.startswith("deps/locks/")]
config.append("pyproject.toml")
checked = sorted(seen | set(config))
changes = {name: {"old": old.get(name), "current": now[name]} for name in checked if old.get(name) != now[name]}
subject_hash = hashlib.sha256(payload(SUBJECT)).hexdigest()
oracle_hash = hashlib.sha256(payload(ORACLE)).hexdigest()
assert subject_hash == "65680aadedf68762d1d36eab67cb7eb10984ae02b16fff1012041239a0ed1795"
assert oracle_hash == "a76126eb4a5edf67b8a61eb4dbb1de84153cbcf25ad68f56c74f321bbb811d7c"
proof = {"status": "ACTUAL_RUNTIME_IMPORT_CLOSURE_AND_TEST_LOCK_INPUTS_EXACT" if not changes else "CONCRETE_DEPENDENCY_CHANGES_REQUIRE_RECONCILIATION", "current_head": HEAD, "healthy_head": BASELINE, "healthy11_archive": "ae6cc07734278fdbbf2cf37cb310820f6c83838e78f4b92f0c61f86478f70a6c", "official99_archive": "c7f695e7ab12f38d63572182d2fa9b3cdc0f1852fb7790765af421dd6c7d9910", "subject_sha256": subject_hash, "unchanged_oracle_sha256": oracle_hash, "runtime_python_files": len(seen), "config_and_lock_files": len(config), "unchanged_paths": {name: now[name] for name in checked if name not in changes}, "changed_reachable_paths": changes, "stdlib_and_external_import_names_from_exact_source": sorted(external), "TYPE_CHECKING_blocks_excluded_from_runtime_graph": skipped_typing, "unrelated_domain3_not_assumed_relevant": [n for n in ("src/trader_domain/exec_plan.py", "src/trader_domain/venue_core.py", "src/trader_domain/venue_models.py") if n not in seen], "healthy_baseline_will_not_be_replayed_if_inputs_exact": not changes, "product_import_or_execution": False}
(A / "BASELINE-REUSE-PROOF.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
(A / "before.py").write_bytes(payload(SUBJECT))
(A / "oracle.py").write_bytes(payload(ORACLE))
audit = {"original_cache_and_delivery": "p6-r8-primary-error-repair-01a20b61/actual-delivery-v1/SOURCE-DELIVERY.json contains actual6FAIL5PASS/11PASS and boundedPG0, no mutation receipt", "run_log_search": ["DIAG-P6-R8-PRIMARY-BEFORE-20261125.zip", "DIAG-P6-R8-PRIMARY-AFTER-20261125.zip", "P6-R8-PRIMARY-CBB-B-20261125.zip"], "other_primary_mutant": "codex/mut-p6-portal-primary-701-01a20b61-never-merge is Source17, not this P2 subject", "decision_found_that_unfixed_original_is_the_required_mutant": False, "disposition": "Existing before/after remains causal evidence; one actual intentionally introduced semantic mutant is still required by the shared baseline", "planned_only_delta": "In RootProcessObservation._kill_group, reverse failures passed to the existing aggregator, restoring later-owner-error overwrite", "native_UID1101_temp_post_reap_debt": "OPEN", "initial_read_query_refusal": "PowerShell rg strings do not have .Line; corrected bounded search was actually performed, no failed-read absence inference"}
(A / "REUSE-AUDIT.json").write_text(json.dumps(audit, indent=2) + "\n", encoding="utf-8")
hf = W / "docs/HANDOFF.md"
row = ("- **P6 P2 PRIMARY-ERROR SEMANTIC MUTANT CLAIM / NEVER MERGE, 2026-11-25 / Codex p6_native_courier session01a20b61 win-naji:** Exclusive bounded writer ONLY tests/unit/deploy/brain_process_controls.py in NEW codex/mut-p6-r8-primary-01a20b61-never-merge from actual a730. Original P2 delivery has causal before6FAIL5PASS9f918/after11PASSae6c plus official99c7f6; no completed P2 mutation or explicit waiver found. Prepare ONE _kill_group semantic reversal of existing aggregation order; unchanged oraclea761/real owned descriptor callbacks, no Root constructor/UID fiction or counterfeit subject. Runtime import/config exactness is measured in p6-r8-primary-mutation-01a20b61/v1/BASELINE-REUSE-PROOF.json before reuse. Commit/push/terminal normal sync BEFORE source; actual static then ONE original Linux x86 DIAG of the existing oracle. All other modules/tests/Gate/native/PAPER/source11/production branch held; nativeUID1101 temp/post-reap and whole phase remain OPEN.\n\n").encode()
hf.write_bytes(row + hf.read_bytes())
print(json.dumps({"proof_status": proof["status"], "runtime_python_files": len(seen), "changed_reachable_paths": list(changes), "subject_sha256": subject_hash, "oracle_sha256": oracle_hash}))
