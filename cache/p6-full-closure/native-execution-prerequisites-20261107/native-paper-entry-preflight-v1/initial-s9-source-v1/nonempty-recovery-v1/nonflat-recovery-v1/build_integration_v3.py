"""Source-only same-branch ABI follow-up; shared author files are never edited."""

from __future__ import annotations

import ast
import difflib
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
N = Path(__file__).resolve().parent
OLD = N / "claude-integration-v2"
OUT = N / "claude-integration-v3"
BASE = "04e44aca2cf5d8800bfcb067523dabd0cea14058"
PATHS = ("src/trader/store/repos/paper.py", "src/trader/sys/service/paper_financial_source.py")
SUPPLIER = ROOT / ".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/native-protection-v1/integration-shadows/src/trader/store/repos/paper.py"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def once(text: str, before: str, after: str) -> str:
    assert text.count(before) == 1, before
    return text.replace(before, after, 1)


def method(text: str, owner: str, name: str, change: object) -> str:
    tree = ast.parse(text)
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == owner)
    matches = [node for node in cls.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name]
    assert len(matches) == 1
    node = matches[0]
    lines = text.splitlines(keepends=True)
    before = "".join(lines[node.lineno - 1 : node.end_lineno])
    after = change(before)
    delta.append((owner, name, before, after))
    result = "".join(lines[: node.lineno - 1]) + after + "".join(lines[node.end_lineno :])
    compile(result, name, "exec")
    return result


def write_exact(path: Path, raw: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        assert path.read_bytes() == raw, f"Preserve mismatched existing artifact: {path}"
    else:
        with path.open("xb") as stream:
            stream.write(raw)


assert sha((OLD / "integration.patch").read_bytes()) == "a6fcbe0ecf6913481e416eedc1cf30ac391439776a652b917755d990648cdc6f"
supplier_raw = SUPPLIER.read_bytes()
supplier_text = supplier_raw.decode("utf-8")
supplier_class = next(node for node in ast.parse(supplier_text).body if isinstance(node, ast.ClassDef) and node.name == "PaperRepository")
abi = {}
for name in ("_read_native_protection_census", "_recheck_native_protection_census"):
    node = next(node for node in supplier_class.body if isinstance(node, ast.FunctionDef) and node.name == name)
    assert [arg.arg for arg in node.args.args] == ["self", "writer"]
    assert [arg.arg for arg in node.args.kwonlyargs] == ["deadline_ns"]
    assert node.args.kw_defaults == [None]
    assert ast.unparse(node.args.kwonlyargs[0].annotation) == "int"
    assert ast.unparse(node.returns) == "object"
    segment = ast.get_source_segment(supplier_text, node)
    assert segment is not None
    abi[name] = {"args_ast": ast.dump(node.args, include_attributes=False), "returns": "object", "source_sha256": sha(segment.encode("utf-8"))}


def store_read(body: str) -> str:
    body = once(body, "        repository: NativePaperRiskRepository,\n", "        repository: NativePaperRiskRepository,\n        *,\n        deadline_ns: int,\n")
    body = once(body, "        protection = self._read_native_protection_census(writer)\n", "        protection = cast(\n            \"NativePaperProtectionCensus\",\n            self._read_native_protection_census(writer, deadline_ns=deadline_ns),\n        )\n")
    return once(body, "            writer, history, repository, machine, effects, result, protection\n", "            writer, history, repository, machine, effects, result, protection,\n            deadline_ns=deadline_ns,\n")


def store_check(body: str) -> str:
    body = once(body, "        expected_protection: NativePaperProtectionCensus | None = None,\n", "        expected_protection: NativePaperProtectionCensus | None = None,\n        *,\n        deadline_ns: int,\n")
    return once(body, "        protection = self._recheck_native_protection_census(writer)\n", "        protection = self._recheck_native_protection_census(writer, deadline_ns=deadline_ns)\n")


def startup_read(body: str) -> str:
    body = once(body, "            tuple[DispatchKey, ...],\n", "            tuple[DispatchKey, ...],\n            NativePaperProtectionCensus,\n")
    body = once(body, '                "tuple[DispatchKey, ...]]",\n', '                "tuple[DispatchKey, ...], NativePaperProtectionCensus]",\n')
    body = once(body, "                    paper, writer, history, repository\n", "                    paper, writer, history, repository, deadline_ns=pending.deadline_ns\n")
    return once(body, "        machine, effects, unresolved = await paper.owner.run(read)\n", "        machine, effects, unresolved, _protection = await paper.owner.run(read)\n")


def operating_read(body: str) -> str:
    return once(body, "            )(paper, writer, history, repository)\n", "            )(paper, writer, history, repository, deadline_ns=pending.deadline_ns)\n")


def operating_check(body: str) -> str:
    return once(body, "            captured.observation.protection,\n", "            captured.observation.protection,\n            deadline_ns=captured.deadline_ns,\n")


def assert_budget_calls(text: str, specs: dict[str, tuple[str, str]]) -> None:
    tree = ast.parse(text)
    for owner_method, (callee, expected) in specs.items():
        cls_name, method_name = owner_method.split(".")
        cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == cls_name)
        method_node = next(node for node in cls.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == method_name)
        hits = []
        for node in ast.walk(method_node):
            if not isinstance(node, ast.Call):
                continue
            target = node.func
            direct = isinstance(target, ast.Attribute) and target.attr == callee
            issued = isinstance(target, ast.Call) and isinstance(target.func, ast.Name) and target.func.id == "_economic_store_method" and len(target.args) == 2 and isinstance(target.args[1], ast.Constant) and target.args[1].value == callee
            if direct or issued:
                hits.append(node)
        assert len(hits) == 1, (owner_method, callee)
        keywords = [kw for kw in hits[0].keywords if kw.arg == "deadline_ns"]
        assert len(keywords) == 1 and ast.unparse(keywords[0].value) == expected


parts = []
proof = {}
for path in PATHS:
    original = subprocess.run(["git", "show", BASE + ":" + path], cwd=ROOT, check=True, capture_output=True).stdout
    assert (OLD / "original" / path).read_bytes() == original
    prior = (OLD / "candidate" / path).read_bytes()
    text = prior.decode("utf-8")
    delta = []
    if path.endswith("/paper.py"):
        text = method(text, "PaperRepository", "_read_native_operating_recovery", store_read)
        text = method(text, "PaperRepository", "_check_native_operating_recovery", store_check)
        assert_budget_calls(text, {
            "PaperRepository._read_native_operating_recovery": ("_read_native_protection_census", "deadline_ns"),
            "PaperRepository._check_native_operating_recovery": ("_recheck_native_protection_census", "deadline_ns"),
        })
        assert_budget_calls(text, {"PaperRepository._read_native_operating_recovery": ("_check_native_operating_recovery", "deadline_ns")})
    else:
        text = method(text, "NativePaperFinancialSource", "_read_startup_mode", startup_read)
        text = method(text, "NativePaperFinancialSource", "_read_operating_recovery", operating_read)
        text = method(text, "NativePaperFinancialSource", "operating_state_unit", operating_check)
        assert_budget_calls(text, {
            "NativePaperFinancialSource._read_startup_mode": ("_read_native_operating_recovery", "pending.deadline_ns"),
            "NativePaperFinancialSource._read_operating_recovery": ("_read_native_operating_recovery", "pending.deadline_ns"),
            "NativePaperFinancialSource.operating_state_unit": ("_check_native_operating_recovery", "captured.deadline_ns"),
        })
        cls = next(node for node in ast.parse(text).body if isinstance(node, ast.ClassDef) and node.name == "NativePaperFinancialSource")
        selector = next(node for node in cls.body if isinstance(node, ast.AsyncFunctionDef) and node.name == "_read_startup_mode")
        reader = next(node for node in selector.body if isinstance(node, ast.FunctionDef) and node.name == "read")
        assert isinstance(reader.returns, ast.Subscript) and isinstance(reader.returns.slice, ast.Tuple) and len(reader.returns.slice.elts) == 4
        unpacks = [node for node in selector.body if isinstance(node, ast.Assign) and isinstance(node.value, ast.Await) and ast.unparse(node.value) == "await paper.owner.run(read)"]
        assert len(unpacks) == 1
        unpack = unpacks[0]
        assert isinstance(unpack.targets[0], ast.Tuple) and len(unpack.targets[0].elts) == 4
    inverse = text
    for owner, name, before, after in reversed(delta):
        assert inverse.count(after) == 1
        inverse = inverse.replace(after, before, 1)
    assert inverse.encode("utf-8") == prior
    candidate = text.encode("utf-8")
    compile(text, path, "exec")
    write_exact(OUT / "original" / path, original)
    write_exact(OUT / "candidate" / path, candidate)
    proof[path] = {"base_sha256": sha(original), "prior_v2_sha256": sha(prior), "candidate_sha256": sha(candidate), "inverse_to_v2_exact": True, "changed_methods": [owner + "." + name for owner, name, _, _ in delta]}
    parts.extend(difflib.unified_diff(original.decode("utf-8").splitlines(keepends=True), text.splitlines(keepends=True), fromfile="a/" + path, tofile="b/" + path))
patch = "".join(parts).encode("utf-8")
write_exact(OUT / "integration.patch", patch)
record = {
    "status": "SOURCE_PROPOSAL_UNAPPLIED_UNRUN; exact supplier bodies still WIP",
    "base": BASE,
    "claim": "5487f0ba2da4cef1e2475aa4e3a097f30d32506a",
    "prior_patch_sha256": "a6fcbe0ecf6913481e416eedc1cf30ac391439776a652b917755d990648cdc6f",
    "patch_sha256": sha(patch),
    "files": proof,
    "supplier_abi": abi,
    "supplier_observed_wip_paper_sha256": sha(supplier_raw),
    "supplier_status": "Actual headers and object return read from WIP source; NOT a supplier freeze or runtime qualification. Final exact source/hash still required.",
    "deadline_flow_static_assertions": "2 committed Source reads use pending.deadline_ns; pre-FULL uses captured.deadline_ns; Store forwards unchanged keyword to both original protection wrappers and own recheck. No Clock read, fresh arithmetic, callback or authority flag added.",
    "selector_shape_static_assertions": "Nested committed reader annotation and actual startup-selector unpack both contain four fields; original INITIAL/OPERATING predicate held. Fourth DATA is not an acknowledgement and the chosen operating restore recaptures it.",
    "unchanged": ["source471 recovery.py", "all seven original recovery functions", "four protection census DATA fields", "filled reservation/financial/current-day/midnight semantics", "old operating/cancellation tests", "shared Claude originals"],
    "not_run": ["product imports", "tests", "Docker", "native", "SSH", "deploy"],
}
write_exact(OUT / "PROOF.json", (json.dumps(record, sort_keys=True, indent=2) + "\n").encode("utf-8"))
print(json.dumps({"patch_sha256": sha(patch), "PROOF_sha256": sha((OUT / "PROOF.json").read_bytes()), "status": record["status"]}, sort_keys=True))
