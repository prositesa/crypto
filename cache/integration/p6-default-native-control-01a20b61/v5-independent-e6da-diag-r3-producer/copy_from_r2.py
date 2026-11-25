"""Preserve tested R2 and repair only actual canonical producer paths/capture."""

from pathlib import Path

A = Path(__file__).resolve().parent
R2 = A.parent / "v5-independent-e6da-diag-r2-observer"
for name in ("native_courier.py", "native_bindings.py", "component_ready.py", "run_current_diagnostic.py", "native_timing_projection.py", "ROOT-BINDING.md", "check_static.py", "publish_manifest.py", "selfcheck.py"):
    raw = (R2 / name).read_bytes()
    if name == "native_courier.py":
        raw = raw.replace(b'/v5-independent-e6da-diag-r2-observer"', b'/v5-independent-e6da-diag-r3-producer"')
    (A / name).write_bytes(raw)
