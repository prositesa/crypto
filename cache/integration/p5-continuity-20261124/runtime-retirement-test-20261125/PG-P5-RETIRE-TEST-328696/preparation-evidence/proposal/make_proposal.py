"""CACHE-only bounded retirement fix; never changes tracked source."""
import ast
import difflib
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if ROOT != Path.cwd().resolve():
    raise RuntimeError("Retirement proposal cwd differs")
HEAD = "6cb462357fd8ccfd64699b21a01981f53e34b404"
PATH = "src/trader/sys/service/paper_runtime.py"
base = subprocess.check_output(["git", "show", HEAD + ":" + PATH], cwd=ROOT)
old = """                # The callback is already terminal. Reap before propagating an
                # original process interrupt on its original observing Task.
                await asyncio.shield(self._begin_retirement())
"""
new = """                # This callback is terminal: join its exact publisher pool before
                # delivering the original error on its original observing Task.
                # Full retirement also joins Protection children. A failed child
                # must first receive this error and return through its own finally.
                await self._job.reap()
"""
text = base.decode("utf-8")
if text.count(old) != 1:
    raise RuntimeError("Expected one original terminal-outcome retirement boundary")
candidate = text.replace(old, new, 1)
(HERE / "base_paper_runtime.py").write_bytes(base)
(HERE / "paper_runtime.py").write_text(candidate, encoding="utf-8", newline="\n")
for name, path in (
    ("retained_job.py", "src/trader/sys/service/retained_job.py"),
    ("paper_protection.py", "src/trader/sys/service/paper_protection.py"),
    ("base_test_native_paper_protection.py", "tests/unit/service/test_native_paper_protection.py"),
):
    (HERE / name).write_bytes(subprocess.check_output(["git", "show", HEAD + ":" + path], cwd=ROOT))
before, after = ast.parse(text), ast.parse(candidate)
def methods(tree):
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "NativePaperRuntime")
    return {node.name: node for node in cls.body if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)}
old_methods, new_methods = methods(before), methods(after)
held = {name: ast.dump(node, include_attributes=False) == ast.dump(new_methods[name], include_attributes=False) for name, node in old_methods.items() if name != "_observe"}
if not all(held.values()):
    raise RuntimeError("An adjacent Runtime method changed")
patch = "".join(difflib.unified_diff(text.splitlines(keepends=True), candidate.splitlines(keepends=True), fromfile="a/" + PATH, tofile="b/" + PATH))
(HERE / "product.patch").write_text(patch, encoding="utf-8", newline="\n")
proof = {
    "status": "CACHE_ONLY_NO_SOURCE_ACK_NO_RUNTIME",
    "base": HEAD,
    "candidate_sha256": hashlib.sha256(candidate.encode()).hexdigest(),
    "product_patch_sha256": hashlib.sha256(patch.encode()).hexdigest(),
    "only_changed_product_method": "NativePaperRuntime._observe terminal outcome.error branch",
    "all_other_runtime_methods_ast_held": held,
    "physical_owner": "Existing RetainedJob.reap/_reaping only; no new Runtime task, flag, registry or executor",
    "full_lifetime": "Original outer except starts _begin_retirement; unchanged _retire still joins Protection.close/Source and accounted work before _retired",
    "protection_source_changes": "NONE_REQUIRED",
    "original_error_custody": "Same outcome.error stored in _failure and raised on original observing Task, after actual publisher pool reap",
    "original_horizons": "UNCHANGED5s6s; no polling, new Clock or timeout",
    "actual_before": "x86 prelude984f terminal INFRA after owned180s; native publisher absent, _retire awaiting Protection.close awaiting its own observing child",
}
(HERE / "product-proof.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps(proof))
