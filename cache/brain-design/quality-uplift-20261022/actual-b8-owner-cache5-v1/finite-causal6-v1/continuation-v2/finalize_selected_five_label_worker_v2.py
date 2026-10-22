"""Correct a receipt-key label before final freeze; preserve the prepared preimage."""

import ast
import difflib
import hashlib
import json
from pathlib import Path


OUT = Path(__file__).resolve().parent
HERE = OUT.parent
sha = lambda raw: hashlib.sha256(raw).hexdigest()
read = lambda path: json.loads(path.read_bytes())
write = lambda path, value: path.write_bytes((json.dumps(value, indent=2, ensure_ascii=True) + "\n").encode("ascii"))
host_path = HERE / "run_causal5_continuation_host_worker_v2.py"
history = OUT / "history-pre-final-selected-label"
history.mkdir()
for path in [host_path, *[OUT / name for name in (
    "host-whole-inverse-proof-v2.json", "host-v1-to-continuation-v2.diff",
    "runtime-release-template-v2.json", "evidence-pins-v2.json", "preparation-packet-v2.json")]]:
    (history / path.name).write_bytes(path.read_bytes())
before = host_path.read_bytes()
assert sha(before) == "9dcdb93f47cc6704abe7c3c30e89db5ff9db5ba33c0416f3e52b0b64898478c6"
old = b'"source30_and_all_six_before_after_exact"'
new = b'"source30_and_selected_five_before_after_exact"'
assert before.count(old) == 1
after = before.replace(old, new, 1)
ast.parse(after)
host_path.write_bytes(after)
proof = read(OUT / "host-whole-inverse-proof-v2.json")
proof["transforms"].append({"label": "accurate selected-five receipt key only", "count": 1,
    "before": old.decode(), "after": new.decode()})
proof["new_host"]["sha256"], proof["new_host"]["bytes"] = sha(after), len(after)
inverse = after
for change in reversed(proof["transforms"]):
    changed, original = change["after"].encode(), change["before"].encode()
    assert inverse.count(changed) == change["count"]
    inverse = inverse.replace(changed, original)
original_host = (HERE / "run_causal6_host_r11_v1.py").read_bytes()
assert inverse == original_host
assert ast.dump(ast.parse(inverse), include_attributes=True) == ast.dump(ast.parse(original_host), include_attributes=True)
proof["pre_final_label_history"] = "continuation-v2/history-pre-final-selected-label"
proof["finalizer_sha256"] = sha(Path(__file__).read_bytes())
write(OUT / "host-whole-inverse-proof-v2.json", proof)
(OUT / "host-v1-to-continuation-v2.diff").write_bytes("".join(difflib.unified_diff(
    original_host.decode().splitlines(keepends=True), after.decode().splitlines(keepends=True),
    fromfile="original-causal6-host", tofile="five-unstarted-continuation-v2-host")).encode())
template = read(OUT / "runtime-release-template-v2.json")
template["host_sha256"] = sha(after)
write(OUT / "runtime-release-template-v2.json", template)
packet = read(OUT / "preparation-packet-v2.json")
packet["host"]["sha256"], packet["host"]["bytes"] = sha(after), len(after)
raw_proof = (OUT / "host-whole-inverse-proof-v2.json").read_bytes()
packet["whole_inverse_proof"]["sha256"] = sha(raw_proof)
packet["whole_inverse_proof"]["bytes"] = len(raw_proof)
packet["pre_final_metadata_epoch_preserved"] = {
    "path": "continuation-v2/history-pre-final-selected-label",
    "old_host_sha256": sha(before), "old_packet_sha256": sha((history / "preparation-packet-v2.json").read_bytes()),
    "delta": "Only inherited receipt key renamed from all_six to selected_five. It now describes check_private's actual selected5 snapshot checks; no source, test, fixture or control flow change.",
}
files = [p for p in sorted(OUT.rglob("*")) if p.is_file()
         and p not in (OUT / "preparation-packet-v2.json", OUT / "evidence-pins-v2.json")]
files.extend([host_path, HERE / "run_causal5_continuation_inner_worker_v2.py", HERE / "runtime-continuation-plan-v2.json"])
evidence = {p.relative_to(HERE).as_posix(): {"sha256": sha(p.read_bytes()), "bytes": p.stat().st_size} for p in files}
write(OUT / "evidence-pins-v2.json", evidence)
packet["evidence_manifest"]["sha256"] = sha((OUT / "evidence-pins-v2.json").read_bytes())
packet["evidence_manifest"]["bytes"] = (OUT / "evidence-pins-v2.json").stat().st_size
packet["evidence_count"] = len(evidence)
packet["finalizer_sha256"] = sha(Path(__file__).read_bytes())
write(OUT / "preparation-packet-v2.json", packet)
print(json.dumps({"packet_sha256": sha((OUT / "preparation-packet-v2.json").read_bytes()),
    "host_sha256": sha(after), "plan_sha256": sha((HERE / "runtime-continuation-plan-v2.json").read_bytes()),
    "evidence_count": len(evidence)}))
