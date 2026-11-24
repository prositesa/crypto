"""Three approved never-merge semantic mutants; original source is untouched."""
import argparse
import ast
import copy
import hashlib
import importlib.util
import json
import subprocess
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
ACTIVE = C / ".claude/worktrees/p6-default-portal-ca-01a20b61"
O = C / ".cache/integration/p6-default-portal-ca-01a20b61/mutants-701-v1"
BASE = "7012e6137ef057a649a981dd97112153398c6283"
MODULE = "deploy/router/portal_tls.py"
TEST = "tests/unit/deploy/test_portal_tls.py"
PREFIX = TEST + "::"
CASES = {
    "primary": ["test_native_directory_close_preserves_the_active_observation_primary", "test_real_public_ca_and_portal_response_bind_the_retained_local_p256_csr", "test_root_write_close_uncertainty_preserves_primary_and_attempts_temporary_retirement"],
    "birth": ["test_refresh_consuming_the_job_budget_or_observing_stop_prevents_native_birth", "test_fresh_job_budget_and_cancel_hold_before_actual_native_pipe_or_fork", "test_original_native_job_group_reaps_actual_ordinary_child_with_no_root_claim"],
    "intent": ["test_interrupted_owned_generation_is_recovered_from_durable_pending_intent", "test_durable_pending_intent_resumes_before_the_candidate_directory_birth", "test_unlisted_foreign_generation_stays_held_and_unchanged"],
}


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True).stdout


def checked_module():
    spec = importlib.util.spec_from_file_location("_owned_checked_commit", C / "_wf/codex-01a20b61/checked_commit.py")
    if spec is None or spec.loader is None:
        raise RuntimeError("checked commit helper absent")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def original_held():
    if git(ACTIVE, "status", "--porcelain"):
        raise RuntimeError("original candidate must stay clean")
    guard = json.loads((C / ".cache/integration/p6-default-portal-ca-01a20b61/final-repair-v1/source-guard.json").read_bytes())
    for path, digest in guard["source"].items():
        if hashlib.sha256((ACTIVE / path).read_bytes()).hexdigest() != digest:
            raise RuntimeError("original Source17 changed: " + path)
    return guard


def transform(raw, kind):
    text = raw.decode()
    original = ast.parse(text)
    expected = copy.deepcopy(original)
    lines = text.splitlines(keepends=True)
    if kind == "primary":
        directory = next(node for node in expected.body if isinstance(node, ast.FunctionDef) and node.name == "_directory")
        lifetime = next(node for node in directory.body if isinstance(node, ast.Try))
        call = lifetime.handlers[0].body[0]
        assert isinstance(call, ast.Expr)
        call.value = ast.parse("directory.close()", mode="eval").body
        if text.count("        _close_actions((directory.close,))\n") != 1:
            raise RuntimeError("exact directory cleanup mutation point required")
        after = text.replace("        _close_actions((directory.close,))\n", "        directory.close()\n", 1)
    elif kind == "birth":
        owner = next(node for node in expected.body if isinstance(node, ast.ClassDef) and node.name == "Owner")
        tick = next(node for node in owner.body if isinstance(node, ast.FunctionDef) and node.name == "tick")
        lifetime = next(node for node in tick.body if isinstance(node, ast.Try) and any(isinstance(row, ast.Expr) and isinstance(row.value, ast.Call) and isinstance(row.value.func, ast.Attribute) and isinstance(row.value.func.value, ast.Call) and isinstance(row.value.func.value.func, ast.Name) and row.value.func.value.func.id == "Budget" for row in node.body))
        check = next(row for row in lifetime.body if isinstance(row, ast.Expr) and isinstance(row.value, ast.Call) and isinstance(row.value.func, ast.Attribute) and isinstance(row.value.func.value, ast.Call) and isinstance(row.value.func.value.func, ast.Name) and row.value.func.value.func.id == "Budget")
        lifetime.body.remove(check)
        after = "".join(lines[:check.lineno - 1] + lines[check.end_lineno:])
    elif kind == "intent":
        helper = next(node for node in expected.body if isinstance(node, ast.FunctionDef) and node.name == "_pending_generation")
        candidate = next(node for node in helper.body if isinstance(node, ast.If) and isinstance(node.test, ast.Compare) and isinstance(node.test.left, ast.Name) and node.test.left.id == "pending")
        publication = next(node for node in candidate.body if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name) and node.value.func.id == "_publish")
        index = candidate.body.index(publication)
        inserted = "os.mkdir(generation, 0o700, dir_fd=base.fd)\nos.fsync(base.fd)\nbudget.remaining()\n"
        candidate.body[index:index] = ast.parse(inserted).body
        insertion = "".join("        " + line for line in inserted.splitlines(keepends=True))
        after = "".join(lines[:publication.lineno - 1]) + insertion + "".join(lines[publication.lineno - 1:])
    else:
        raise RuntimeError("only three fixed approved semantic mutations")
    if ast.dump(expected, include_attributes=False) != ast.dump(ast.parse(after), include_attributes=False):
        raise RuntimeError("exact one semantic transform/all other source AST required")
    return after.encode()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("claim", "source"))
    args = parser.parse_args()
    guard = original_held()
    checked = checked_module()
    if args.mode == "claim":
        if O.exists():
            raise RuntimeError("preserve previous mutant setup")
        O.mkdir()
        entries = {}
        for kind, selectors in CASES.items():
            work = C / (".claude/worktrees/p6-portal-mu-" + kind + "-01a20b61")
            branch = "codex/mut-p6-portal-" + kind + "-701-01a20b61-never-merge"
            git(C, "worktree", "add", "-b", branch, str(work), BASE)
            handoff = work / "docs/HANDOFF.md"
            raw = handoff.read_text(encoding="utf-8")
            line = f"- **P6-PORTAL-NEVER-MERGE-{kind.upper()}-CLAIM-20261124:** Codex p6_activation_pipeline/session01a20b61/win-naji owns only one semantic mutation in deploy/router/portal_tls.py and HF on isolated {branch} from7012; tests/caller ABI/UID guards/all other Source17 AST stay held. Root approved exactly three mutants, one ordinary Docker job in series; baseline32/a992 reused. This branch MUST NEVER MERGE or deploy. No native/Root/default/phase credit. Claim commit+normal sync precede mutation source.\n\n"
            handoff.write_text(raw.replace("# HANDOFF: current work\n\n", "# HANDOFF: current work\n\n" + line, 1), encoding="utf-8", newline="")
            checked.pipeline(work, "docs: claim never-merge Portal " + kind + " semantic control", ["docs/HANDOFF.md"], "HEAD:refs/heads/" + branch, expected_head=BASE)
            area = O / kind
            area.mkdir()
            entries[kind] = {"kind": kind, "worktree": str(work), "branch": branch, "claim": git(work, "rev-parse", "HEAD").decode().strip(), "area": str(area), "selectors": [PREFIX + name for name in selectors], "label": "DIAG-P6-PORTAL-MU-" + kind.upper() + "-701-B"}
        (O / "claims.json").write_text(json.dumps(entries, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"status": "CLAIMS_PUSHED_NORMAL_SYNC_REQUIRED_BEFORE_SOURCE", "claims": {kind: entry["claim"] for kind, entry in entries.items()}}))
        return
    entries = json.loads((O / "claims.json").read_bytes())
    for kind, entry in entries.items():
        work, area = Path(entry["worktree"]), Path(entry["area"])
        if git(work, "rev-parse", "HEAD").decode().strip() != entry["claim"] or git(work, "status", "--porcelain"):
            raise RuntimeError("exact clean claimed mutant branch required")
        before = git(work, "show", BASE + ":" + MODULE)
        after = transform(before, kind)
        (work / MODULE).write_bytes(after)
        handoff = work / "docs/HANDOFF.md"
        text = handoff.read_text(encoding="utf-8")
        text = text.replace("# HANDOFF: current work\n\n", "# HANDOFF: current work\n\n" + f"- **P6-PORTAL-NEVER-MERGE-{kind.upper()}-SOURCE-20261124:** fixed one semantic mutation applied; full-module expected-transform AST proof/all other Source17 and test bytes held. Static1 preflight required, selected Linux mutation UNRUN. Baseline32/a992 reused; this defective source is NEVER MERGE/deploy/native/default/phase evidence.\n\n", 1)
        handoff.write_text(text, encoding="utf-8", newline="")
        (area / "source-guard.json").write_text(json.dumps({"before_head": entry["claim"], "kind": kind,
            "source": {**guard["source"], MODULE: hashlib.sha256(after).hexdigest()},
            "held_uncommitted_wip": {}, "all_other_Source17_and_tests_byte_held": True,
            "exact_expected_semantic_transform_AST": True, "caller_API_UID_Root_guards_held": True,
            "selectors": entry["selectors"], "baseline32_archive_sha256": "a992d26153d7209238afd93aefe5bd7c63b10621d9e051ede27e503af53a3bab",
            "NEVER_MERGE": True, "runtime": "UNRUN", "native_jobs": 0}, indent=2) + "\n", encoding="utf-8")
        (area / "mutant.full-index.patch").write_bytes(git(work, "diff", "--full-index", "--binary", "HEAD", "--", MODULE))
        checked.pipeline(work, "test: never-merge Portal " + kind + " semantic mutant", [MODULE, "docs/HANDOFF.md"], "HEAD:refs/heads/" + entry["branch"], expected_head=entry["claim"], preflight=C / "_wf/codex-01a20b61/prove_portal_mutant.py")
        entry["head"] = git(work, "rev-parse", "HEAD").decode().strip()
        (O / "source-heads.json").write_text(json.dumps(entries, indent=2) + "\n", encoding="utf-8")
        original_held()
        print(json.dumps({"kind": kind, "head": entry["head"], "status": "CLEAN_PUSHED_NEVER_MERGE_STATIC1_GREEN"}), flush=True)


if __name__ == "__main__":
    main()
