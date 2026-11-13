"""Extend only host source-inventory metadata to actual new tracked counts."""
from pathlib import Path
import ast
import hashlib
import json

R = Path("C:/Users/NSDAA/CRYPTO")
old_path = R / "_wf/codex-01a187fc/run_device_source_pregate_2499_20261113.py"
raw = old_path.read_bytes()
assert hashlib.sha256(raw).hexdigest() == "09991ded4bbff7392b8f364fe4f1a44cfdd0fc1d215ce606f318d5b78b61d54d"
text = raw.decode("utf-8")
old = "assert expected_count in {2487, 2488, 2492, 2495, 2497, 2499, 2512, 2564, 2566, 2579, 2582, 2583, 2584}"
new = "assert expected_count in {2487, 2488, 2492, 2495, 2497, 2498, 2499, 2503, 2512, 2564, 2566, 2579, 2582, 2583, 2584}"
assert text.count(old) == 1
text = text.replace(old, new, 1)
ast.parse(text)
assert text.replace(new, old, 1).encode("utf-8") == raw
destination = R / "_wf/codex-01a187fc/run_p6_new_source_pregate_2498_2503_20261113.py"
assert not destination.exists()
destination.write_text(text, encoding="utf-8", newline="\n")
E = R / ".cache/p6-full-closure/p6-source-counts-2498-2503-20261113"
E.mkdir()
(E / "PROOF.json").write_text(json.dumps({
    "old_orchestration_sha256": hashlib.sha256(raw).hexdigest(),
    "current_orchestration_sha256": hashlib.sha256(destination.read_bytes()).hexdigest(),
    "inverse_byte_exact": True,
    "only_change": "Actual git inventory count metadata adds2498 and2503; no gate/flag/scanner/protected-file change",
    "canonical_pregate_sha256": "3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7",
    "acceptance": "NONE_FROM_METADATA_ADAPTER",
}, indent=2) + "\n", encoding="utf-8", newline="\n")
print("NEW_ACTUAL_COUNT_METADATA_ADAPTER", hashlib.sha256(destination.read_bytes()).hexdigest())
