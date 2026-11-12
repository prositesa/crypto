"""Preserve v3; repair only new proof-pair ABI, imports and formatting in proposals."""

from __future__ import annotations

import ast
import copy
import difflib
import hashlib
import json
import subprocess
from pathlib import Path

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p5-paper-nonflat-recovery"
N = Path(__file__).resolve().parent
OLD = N / "claude-integration-v3"
OUT = N / "claude-integration-v4"
BASE = "04e44aca2cf5d8800bfcb067523dabd0cea14058"
PATHS = ("src/trader/store/repos/paper.py", "src/trader/sys/service/paper_financial_source.py")


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def once(text: str, before: str, after: str) -> str:
    assert text.count(before) == 1, before
    return text.replace(before, after, 1)


def method(text: str, owner: str, name: str, change: object) -> str:
    cls = next(node for node in ast.parse(text).body if isinstance(node, ast.ClassDef) and node.name == owner)
    matches = [node for node in cls.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name]
    assert len(matches) == 1
    node = matches[0]
    lines = text.splitlines(keepends=True)
    before = "".join(lines[node.lineno - 1 : node.end_lineno])
    after = change(before)
    return "".join(lines[: node.lineno - 1]) + after + "".join(lines[node.end_lineno :])


def write_new(path: Path, raw: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    assert not path.exists(), str(path)
    path.write_bytes(raw)


assert sha((OLD / "integration.patch").read_bytes()) == "31bac98299dee35cc816b2bda1cffea1cda05abadff22e967daf84049e0a1056"
previous = {path: (OLD / "candidate" / path).read_bytes() for path in PATHS}
for path, raw in previous.items():
    text = raw.decode("utf-8")
    if path.endswith("/paper.py"):
        text = method(text, "PaperRepository", "_read_native_operating_recovery", lambda body: once(body,
            "            writer, history, repository, machine, effects, result, protection,\n            deadline_ns=deadline_ns,\n",
            "            writer, history, repository, machine, effects, result,\n            protection=(protection, deadline_ns),\n"))
        def check(body: str) -> str:
            body = once(body,
                "        expected_protection: NativePaperProtectionCensus | None = None,\n        *,\n        deadline_ns: int,\n",
                "        *,\n        protection: tuple[NativePaperProtectionCensus | None, int],\n")
            body = once(body,
                "        protection = self._recheck_native_protection_census(writer, deadline_ns=deadline_ns)\n        if expected_protection is not None and protection != expected_protection:\n",
                "        if (\n            type(protection) is not tuple\n            or len(protection) != len((\"census\", \"deadline_ns\"))\n            or type(protection[1]) is not int\n        ):\n            raise RepositoryConflictError(\"PAPER_RECOVERY_PROTECTION_CENSUS_CHANGED\")\n        expected_protection, deadline_ns = protection\n        current_protection = self._recheck_native_protection_census(\n            writer, deadline_ns=deadline_ns\n        )\n        if expected_protection is not None and (\n            type(expected_protection) is not type(current_protection)\n            or current_protection != expected_protection\n        ):\n")
            return body
        text = method(text, "PaperRepository", "_check_native_operating_recovery", check)
    else:
        text = method(text, "NativePaperFinancialSource", "operating_state_unit", lambda body: once(body,
            "            captured.observation.protection,\n            deadline_ns=captured.deadline_ns,\n",
            "            protection=(captured.observation.protection, captured.deadline_ns),\n"))
    compile(text, path, "exec")
    write_new(OUT / "candidate" / path, text.encode("utf-8"))

# Real package markers from the same immutable Git source qualify Ruff's cache context.
# No generated stub or replacement package definition is introduced.
marker_pins = {}
for path in ("src/trader/__init__.py", "src/trader/store/__init__.py", "src/trader/store/repos/__init__.py", "src/trader/sys/__init__.py", "src/trader/sys/service/__init__.py"):
    raw = subprocess.run(["git", "show", BASE + ":" + path], cwd=R, check=True, capture_output=True).stdout
    write_new(OUT / "candidate" / path, raw)
    marker_pins[path] = sha(raw)

files = [str(OUT / "candidate" / path) for path in PATHS]
static = {}
for label, args in (("IMPORTS", ["check", "--select", "I", "--fix"]), ("FORMAT", ["format"]), ("RUFF_FINAL", ["check"]), ("FORMAT_FINAL", ["format", "--check"])):
    command = [str(R / ".venv/Scripts/python.exe"), "-m", "ruff", *args, "--config", str(W / "pyproject.toml"), *files]
    run = subprocess.run(command, cwd=W, capture_output=True)
    write_new(OUT / (label + ".stdout.log"), run.stdout)
    write_new(OUT / (label + ".stderr.log"), run.stderr)
    static[label] = {"command": command, "exit": run.returncode, "stdout_sha256": sha(run.stdout), "stderr_sha256": sha(run.stderr)}
    if run.returncode:
        write_new(OUT / "STATIC_REFUSAL.json", (json.dumps(static, sort_keys=True, indent=2) + "\n").encode())
        raise SystemExit(f"Static refusal: {label}")

def nodes(text: str) -> tuple[ast.Module, dict[tuple[str, str], ast.AST]]:
    tree = ast.parse(text)
    methods = {(cls.name, node.name): node for cls in tree.body if isinstance(cls, ast.ClassDef) for node in cls.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
    return tree, methods


parts = []
proof = {}
for path in PATHS:
    candidate = (OUT / "candidate" / path).read_bytes()
    prior_tree, prior_methods = nodes(previous[path].decode())
    current_tree, current_methods = nodes(candidate.decode())
    changed = [("PaperRepository", "_read_native_operating_recovery"), ("PaperRepository", "_check_native_operating_recovery")] if path.endswith("/paper.py") else [("NativePaperFinancialSource", "operating_state_unit")]
    inverse = copy.deepcopy(current_tree)
    for cls in inverse.body:
        if isinstance(cls, ast.ClassDef):
            cls.body = [copy.deepcopy(prior_methods[(cls.name, node.name)]) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and (cls.name, node.name) in changed else node for node in cls.body]
    # Only the previously misplaced new TYPE_CHECKING import was sorted.
    prior_import = next(node for node in prior_tree.body if isinstance(node, ast.If) and isinstance(node.test, ast.Name) and node.test.id == "TYPE_CHECKING")
    current_import = next(node for node in inverse.body if isinstance(node, ast.If) and isinstance(node.test, ast.Name) and node.test.id == "TYPE_CHECKING")
    assert sorted(ast.dump(node, include_attributes=False) for node in prior_import.body) == sorted(ast.dump(node, include_attributes=False) for node in current_import.body)
    inverse.body[inverse.body.index(current_import)] = copy.deepcopy(prior_import)
    assert ast.dump(inverse, include_attributes=False) == ast.dump(prior_tree, include_attributes=False)
    if path.endswith("/paper.py"):
        before = prior_methods[("PaperRepository", "_check_native_operating_recovery")]
        after = current_methods[("PaperRepository", "_check_native_operating_recovery")]
        assert ast.dump(ast.arguments(posonlyargs=before.args.posonlyargs, args=before.args.args[:7], kwonlyargs=[], kw_defaults=[], defaults=[]), include_attributes=False) == ast.dump(ast.arguments(posonlyargs=after.args.posonlyargs, args=after.args.args, kwonlyargs=[], kw_defaults=[], defaults=[]), include_attributes=False)
        assert [arg.arg for arg in after.args.kwonlyargs] == ["protection"]
        assert after.args.kw_defaults == [None]
    original = (OLD / "original" / path).read_bytes()
    write_new(OUT / "original" / path, original)
    compile(candidate, path, "exec")
    proof[path] = {"base_sha256": sha(original), "prior_v3_sha256": sha(previous[path]), "candidate_sha256": sha(candidate), "inverse_ast_to_v3_exact_except_declared_new_pair": True, "changed_methods": [".".join(item) for item in changed]}
    parts.extend(difflib.unified_diff(original.decode().splitlines(keepends=True), candidate.decode().splitlines(keepends=True), fromfile="a/" + path, tofile="b/" + path))
patch = "".join(parts).encode()
write_new(OUT / "integration.patch", patch)
record = {"status": "OWN_PROPOSAL_STATIC_GREEN; SUPPLIER_BODY_WIP; UNAPPLIED_UNRUN", "base": BASE, "claim": "5487f0ba2da4cef1e2475aa4e3a097f30d32506a", "patch_sha256": sha(patch), "files": proof, "prior_patch_sha256": "31bac98299dee35cc816b2bda1cffea1cda05abadff22e967daf84049e0a1056", "original_a6fc_preserved": True, "source471_recovery_unchanged": True, "six_original_recheck_parameters_and_self_ast_held": True, "protection_pair": "Required keyword-only tuple[original census or None, original captured deadline_ns]; tuple/arity/int refused before use, census class matched to authentic recheck result before equality. No new authority or Clock reading.", "static": static, "original_package_marker_pins": marker_pins, "supplier_abi_proof": "claude-integration-v3/PROOF.json; same exact wrappers, no supplier freeze claim", "remaining": "Actual supplier freeze, exact in-memory union with supplier and integration Mypy, authentic receiver/nonflat positive/reopen and Root current gates", "not_run": ["product imports", "tests", "Docker", "native", "SSH", "deploy"]}
write_new(OUT / "PROOF.json", (json.dumps(record, sort_keys=True, indent=2) + "\n").encode())
print(json.dumps({"patch_sha256": sha(patch), "PROOF_sha256": sha((OUT / "PROOF.json").read_bytes()), "status": record["status"]}, sort_keys=True))
