"""Attribute the findings in a batch log to each plant: python analyze.py <batch-file> <log>."""

import importlib.util
import re
import sys
from pathlib import Path

batch_file, log_file = sys.argv[1], sys.argv[2]
spec = importlib.util.spec_from_file_location("planted", batch_file)
assert spec and spec.loader
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
text = Path(log_file).read_text(encoding="utf-8", errors="replace")
sections = re.split(r"\n==== (?=[A-Z])", text)
pytest_out = next(s for s in sections if s.startswith("FULL PYTEST"))
lint_out = next((s for s in sections if s.startswith("LINT")), "")
ruff_out = next((s for s in sections if s.startswith("RUFF")), "")
fails = [line for line in pytest_out.splitlines() if line.startswith("FAILED ")]

INCIDENTAL = (
    "test_every_module_names_its_owner_document_and_its_phase",
    "test_every_public_class_and_function_has_a_docstring",
)

for plant_id, rel, _src in module.PLANTS:
    stem = Path(rel).stem
    items = re.findall(rf"{re.escape(stem)}\.py:\d+ \[([A-Z0-9-]+)\] ([^'\"]{{0,70}})", pytest_out)
    uniq = sorted({f"{tag} {detail.strip()}" for tag, detail in items})
    names = sorted(
        {
            re.sub(r"^FAILED [^:]+::", "", f).split(" - ")[0]
            for f in fails
            if f"[{stem}" in f or f"[{stem}.py]" in f
        }
    )
    names = [n for n in names if not n.startswith(INCIDENTAL)]
    other = sorted(
        {
            re.sub(r"^FAILED [^:]+::", "", f).split(" - ")[0][:60]
            for f in fails
            if stem in f and f"[{stem}" not in f
        }
    )
    module_name = ".".join(Path(rel).with_suffix("").parts[1:])
    lint_lines = [line.strip()[:110] for line in lint_out.splitlines() if module_name in line]
    broken = sorted({line.strip() for line in lint_out.splitlines() if line.strip().endswith("BROKEN")})
    ruff_names = sorted(
        {m for line in ruff_out.splitlines() if stem in line for m in re.findall(r": ([a-z0-9-]+):", line)}
    )
    verdict = "CAUGHT" if (uniq or names or other or lint_lines) else "MISSED"
    print(f"[{verdict}] {plant_id}")
    if uniq:
        print("     scope:", "; ".join(uniq)[:300])
    if names:
        print("     tests:", "; ".join(names)[:300])
    if other:
        print("     other tests:", "; ".join(other)[:300])
    if lint_lines:
        print("     lint:", lint_lines[0])
    if ruff_names:
        print("     ruff:", ", ".join(ruff_names)[:200])
print()
print("lint-imports BROKEN:", sorted({line.strip() for line in lint_out.splitlines() if line.strip().endswith("BROKEN")}))
