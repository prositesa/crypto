"""Copy exact mechanics/fixture definitions; development-only source preparation."""

import ast
import hashlib
import json
from pathlib import Path

A = Path(__file__).resolve().parent
B = A.parent / "v11-namespace-cost-current-geometry"
source = (B / "namespace_cost_diagnostic.py").read_text(encoding="utf-8")
assert hashlib.sha256((B / "namespace_cost_diagnostic.py").read_bytes()).hexdigest() == "9f93d6dec7119ad0adcaa6f00220e5bbec177a182406c8122c575b8afdcd2ba1"
retained = ["ns", "require", "build", "shape_report", "original_fast_bindings", "OwnedFastFDs", "read_remaining"]
tree = ast.parse(source)
definitions = {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
header = '''"""One unprofiled own-UID x86 comparison; no target, Root profile or subject retry."""

from __future__ import annotations

# ruff: noqa: INP001, T201, ANN401 -- Standalone original Linux mechanical diagnostic.
import ast
import fcntl
import hashlib
import importlib.util
import json
import os
import resource
import select
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from types import ModuleType

A = Path(__file__).resolve().parent
RESOURCE_NS = 30_000_000_000
NAMESPACE_NS = 2_000_000_000
FAST_SHA = "e45917551c4af0add33c95f7119ca77a529c262bfc3dace65191e298d8d162b5"
FAST_FILENAME = "<original-N1-fast-own-FD-adapter>"
FIXTURE_SHA = "3419b93441f837c37748a5c18d16edee1af8836e243ab5bedb5daaf5aabf08ae"
SYNTHETIC_PAYLOAD = b"x"
KIND_SYMLINK = 2
FAST_EDGE_COUNT = 6
SUBJECTS = (
    ("original91", "namespace_original.py", "91fe33760a78b36754f558f4b5f21259924eba0657d59a3ecdfb6ff004ebdd13"),
    ("candidate12", "namespace_candidate.py", "ac2c0111364ccbf6c8bd1e2a52ab8635caf89ff9edb56198a256aee0c9ae85ca"),
)

'''
body = "\n\n\n".join(ast.get_source_segment(source, definitions[name]) for name in retained)
footer = (A / "control_body.txt").read_text(encoding="utf-8")
(A / "unprofiled_comparison.py").write_text(header + body + "\n\n\n" + footer, encoding="utf-8", newline="\n")
for name in ("ANON-GEOMETRY.json", "ORIGINAL-FAST.json"):
    (A / name).write_bytes((B / name).read_bytes())
sources = {
    "namespace_original.py": A.parent / "v9-batched-namespace/namespace_mechanics.py",
    "namespace_candidate.py": A.parent / "v12-namespace-sync-before-rmdir/namespace_mechanics.py",
}
for name, path in sources.items():
    (A / name).write_bytes(path.read_bytes())
new = ast.parse((A / "unprofiled_comparison.py").read_text())
new_definitions = {n.name:n for n in new.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
assert all(ast.dump(definitions[name], include_attributes=False) == ast.dump(new_definitions[name], include_attributes=False) for name in retained)
(A / "RETAINED-DEFINITIONS.json").write_text(json.dumps({"original_control_sha256": hashlib.sha256((B / "namespace_cost_diagnostic.py").read_bytes()).hexdigest(), "definitions_AST_exact": retained, "no_profiler_or_call_counting": True, "runtime": "UNRUN"}, indent=2) + "\n")
print(json.dumps({"file": str(A / "unprofiled_comparison.py"), "retained_definitions_AST_exact": retained}))
