"""Preserve immutable R1 and prepare a sibling observer-lifetime repair."""

from pathlib import Path

A = Path(__file__).resolve().parent
R1 = A.parent / "v5-independent-e6da-diag"
for name in ("native_courier.py", "native_bindings.py", "component_ready.py", "run_current_diagnostic.py", "native_timing_projection.py", "ROOT-BINDING.md", "check_static.py", "publish_manifest.py"):
    raw = (R1 / name).read_bytes()
    if name == "native_courier.py":
        raw = raw.replace(b'/v5-independent-e6da-diag"', b'/v5-independent-e6da-diag-r2-observer"')
    (A / name).write_bytes(raw)
