"""Expose exact existing held-directory transaction; inverse AST proves no repair."""
import ast
import hashlib
import json
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-default-portal-causal-01a20b61"
P = W / "deploy/router/portal_tls.py"
O = C / ".cache/integration/p6-default-portal-ca-01a20b61/final-causal-v1"
before = P.read_text(encoding="utf-8")
start = before.index('        pending = pointer(base.read("pending.json", META_LIMIT))\n')
end = before.index('        directory = _directory(kernel, ROOT / generation)\n', start)
block = before[start:end]
helper = 'def _pending_generation(base: kernel_types.SafeDirectory, budget: Budget) -> str:\n'
helper += "\n".join(line[4:] for line in block.splitlines()) + "\n    return generation\n\n\n"
after = before[:start] + "        generation = _pending_generation(base, budget)\n" + before[end:]
point = "def worker(kernel: NativeKernel, budget: Budget) -> PairInfo:"
if after.count(point) != 1 or "def _pending_generation(" in before:
    raise RuntimeError("exact original transaction required")
after = after.replace(point, helper + point, 1)
original = ast.parse(before)
inverse = ast.parse(after)
extracted = next(node for node in inverse.body if isinstance(node, ast.FunctionDef) and node.name == "_pending_generation")
inverse.body.remove(extracted)
worker = next(node for node in inverse.body if isinstance(node, ast.FunctionDef) and node.name == "worker")
lifetime = next(node for node in worker.body if isinstance(node, ast.Try))
positions = [index for index, node in enumerate(lifetime.body) if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name) and node.value.func.id == "_pending_generation"]
if len(positions) != 1:
    raise RuntimeError("exact one worker call required")
at = positions[0]
lifetime.body[at:at + 1] = extracted.body[:-1]
if ast.dump(original, include_attributes=False) != ast.dump(inverse, include_attributes=False):
    raise RuntimeError("inverse extraction must restore complete original module AST")
O.mkdir(exist_ok=True)
(O / "extraction-inverse-proof.json").write_text(json.dumps({"original_sha256": hashlib.sha256(before.encode()).hexdigest(), "candidate_sha256": hashlib.sha256(after.encode()).hexdigest(), "complete_inverse_AST_exact": True, "Root_worker_guard_unchanged": True, "source_repair": False, "native_default": "OPEN"}, indent=2) + "\n", encoding="utf-8")
P.write_text(after, encoding="utf-8", newline="")
print("exact original held-directory transaction extracted; full inverse AST GREEN")
