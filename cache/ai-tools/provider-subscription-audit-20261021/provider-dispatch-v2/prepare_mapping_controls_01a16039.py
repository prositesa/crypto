"""Reuse own isolated runner; all4 causal controls restore exact historical b39 source."""
from pathlib import Path

here = Path(__file__).resolve().parent
text = (here.parent / "provider-dispatch-v1/run_mutations_01a16039.py").read_bytes().decode()
text = text.replace('folder = here / "mutation-run0002"', 'folder = here / "mutation-run0001"')
start = text.index("mutants = [")
end = text.index("baseline = ", start)
controls = []
for placement in ("states", "chains", "bindings", "requests"):
    controls.append({"id": "MAPPING-" + placement,
        "before": "return type(value) is dict or type(value) is MappingProxyType",
        "after": "return type(value) in {dict, MappingProxyType}",
        "tests": ["test_foreign_type_hash_never_runs_before_native_rejection[" + placement + "]"]})
text = text[:start] + "mutants = " + repr(controls) + "\n" + text[end:]
text = text.replace('(folder / "run_mutations_inner.py").write_bytes(inner.encode())',
    'inner = inner.replace("else:assert source_hash!=pins[\'src/trader_harness/providers/dispatch.py\']", "else:assert source_hash==\'b39e84aad01f3c54fb277daaee1e84f7b7ea72291206b2f8e3cbd778ba613503\'")\n(folder / "run_mutations_inner.py").write_bytes(inner.encode())')
(here / "run_mapping_controls_01a16039.py").write_bytes(text.encode())
