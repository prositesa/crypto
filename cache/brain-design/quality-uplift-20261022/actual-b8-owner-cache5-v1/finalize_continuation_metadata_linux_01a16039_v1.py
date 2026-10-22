"""Clarify prospective terminal label and pin metadata; no runner execution."""

import ast
import difflib
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
sha = lambda raw: hashlib.sha256(raw).hexdigest()
read = lambda path: json.loads(path.read_bytes())
write = lambda path, value: path.write_bytes((json.dumps(value, indent=2) + "\n").encode())
names = ["run_b8_owner_continuation_host_linux_01a16039_v2.py", "runtime-continuation-harness-preparation-v2.json",
    "runtime-release-field-template-v2.json", "host-v1-to-continuation-v2.diff", "continuation-harness-diff-proof-v2.json"]
history = HERE / "continuation-harness-history/pre-final-label-v2"
assert not history.exists()
history.mkdir(parents=True)
for name in names:
    (history / name).write_bytes((HERE / name).read_bytes())
host = HERE / names[0]
before = host.read_bytes()
assert sha(before) == "4fb9ffe2e90ed4c1835177c6755a72b847de1126657a5307eb25d7768f3d85e8"
old = b'"ALL_FOUR_NEW_MODULES_GREEN"'
new = b'"ALL_FOUR_CONTINUATION_COHORTS_GREEN_AMD_A_CROSS_EPOCH_UNION66"'
assert before.count(old) == 1
after = before.replace(old, new)
assert after.replace(new, old) == before
ast.parse(after, filename=host.name)
host.write_bytes(after)
oldhost = (HERE / "run_b8_owner_host_linux_01a16039_v1.py").read_text(encoding="utf-8")
diff = "".join(difflib.unified_diff(oldhost.splitlines(keepends=True), after.decode().splitlines(keepends=True), fromfile="original", tofile="continuation")).encode()
(HERE / "host-v1-to-continuation-v2.diff").write_bytes(diff)
proof = read(HERE / "continuation-harness-diff-proof-v2.json")
proof["diffs"]["host-v1-to-continuation-v2.diff"] = sha(diff)
proof["terminal_label_only_clarification"] = {"old": old.decode(), "new": new.decode(),
    "previous_preparation_preserved_not_executed": str(history.relative_to(HERE)),
    "before_host_sha256": sha(before), "after_host_sha256": sha(after),
    "only_terminal_label_constant_changed_exact_reverse_bytes": True}
write(HERE / "continuation-harness-diff-proof-v2.json", proof)
template = read(HERE / "runtime-release-field-template-v2.json")
template["host_sha256"] = sha(after)
write(HERE / "runtime-release-field-template-v2.json", template)
prep = read(HERE / "runtime-continuation-harness-preparation-v2.json")
prep["host_sha256"] = sha(after)
prep["diffs"] = proof["diffs"]
prep["diff_proof_sha256"] = sha((HERE / "continuation-harness-diff-proof-v2.json").read_bytes())
prep["source29_v2_pins_path"] = "source-pins-final-v2.json"
prep["source29_v2_pins_sha256"] = sha((HERE / "source-pins-final-v2.json").read_bytes())
prep["previous_metadata_not_executed"] = {"path": str(history.relative_to(HERE)),
    "preparation_sha256": sha((history / "runtime-continuation-harness-preparation-v2.json").read_bytes()),
    "host_sha256": sha(before)}
prep["finalizer_sha256"] = sha(Path(__file__).read_bytes())
write(HERE / "runtime-continuation-harness-preparation-v2.json", prep)
evidence_names = ["prepare_continuation_harness_v2_linux_01a16039_v1.py", Path(__file__).name,
    "run_b8_owner_continuation_host_linux_01a16039_v2.py", "run_b8_owner_continuation_inner_linux_01a16039_v2.py",
    "runtime-plan-v2.json", "runtime-input-pins-v2.json", "runtime-release-field-template-v2.json",
    "runtime-continuation-harness-preparation-v2.json", "continuation-harness-diff-proof-v2.json",
    "host-v1-to-continuation-v2.diff", "inner-v1-to-continuation-v2.diff", "test-v1-to-repair-v2.diff",
    "source-pins-final-v2.json", "test-expectation-repair-source-static-packet-linux-01a16039-v1.json",
    "test-repair-source-static-completed-root-review-v1.json", "test-repair-source-static-independent-peer-r11-v1.json"]
for directory in ("runtime-source-v2", "continuation-harness-history"):
    evidence_names.extend(path.relative_to(HERE).as_posix() for path in (HERE / directory).rglob("*") if path.is_file())
evidence = {name: sha((HERE / name).read_bytes()) for name in sorted(evidence_names)}
write(HERE / "continuation-harness-evidence-pins-v2.json", evidence)
print(json.dumps({"preparation_sha256": sha((HERE / "runtime-continuation-harness-preparation-v2.json").read_bytes()),
    "host_sha256": sha(after), "inner_sha256": prep["inner_sha256"], "plan_sha256": prep["plan_sha256"],
    "runtime30_pins_sha256": prep["runtime_input_pins_sha256"], "evidence_files": len(evidence),
    "evidence_pins_sha256": sha((HERE / "continuation-harness-evidence-pins-v2.json").read_bytes()), "execution": 0}))
