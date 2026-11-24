"""Prove whether the producer's real selected scope covers the identical schema prerequisite."""

import hashlib
import json
from pathlib import Path
import subprocess


CANON = Path("C:/Users/NSDAA/CRYPTO")
schema = json.loads((CANON / ".cache/integration/p6-schema-export-01a20b61/pregate-cbc-scope-v1/process.json").read_text(encoding="utf-8"))
producer = json.loads((CANON / ".cache/integration/p6-trade-market-01a20b61/official-pregate-enum.json").read_text(encoding="utf-8"))
BASE = "6b09955d0baa8c5b7ca8f21f6a10afcd3f44bc5b"
SCHEMA = "cbc015c4f7696af22d1f382f0e68a3956cf8d83a"
PRODUCER = "f1302c750eadb61314fa07a046165ceaac1642cb"


def git(*args):
    return subprocess.run(["git", "-C", str(CANON), *args], check=True, capture_output=True).stdout


names = [name for name in git("diff", "--name-only", BASE, SCHEMA).decode().splitlines() if name.endswith(".py")]
rows = {}
for name in names:
    left = git("show", SCHEMA + ":" + name)
    right = git("show", PRODUCER + ":" + name)
    rows[name] = {"schema_sha256": hashlib.sha256(left).hexdigest(), "producer_sha256": hashlib.sha256(right).hexdigest(), "exact": left == right}


def uncovered(required, covering):
    return [item for item in required if not any(item == parent or item.startswith(parent.rstrip("/") + "/") for parent in covering)]


missing = {"B": uncovered(schema["selections"]["PREGATE-AFFECTED"], producer["tool_selected_B"]), "A": uncovered(schema["selections"]["PREGATE-LEG-A"], producer["tool_selected_A"])}
proof = {"schema_head": SCHEMA, "producer_head": PRODUCER, "base": BASE, "all_schema_python_inputs_byte_exact": all(row["exact"] for row in rows.values()), "schema_input_rows": rows, "uncovered_schema_selected_paths": missing, "producer_B_paths": len(producer["tool_selected_B"]), "producer_A_paths": len(producer["tool_selected_A"]), "known_router_marker_test_selected": "tests/unit/scaffold/test_linux_gate.py" in producer["tool_selected_B"], "runtime_acceptance": "UNRUN: selection/byte reuse only; never union separate passes into GREEN or claim actual default/UID/native/P5/phase acceptance."}
out = CANON / ".cache/integration/p6-schema-export-01a20b61/producer-joined-scope-reuse.json"
if out.exists():
    raise RuntimeError("Preserve earlier scope proof")
out.write_bytes((json.dumps(proof, indent=2) + "\n").encode())
print(json.dumps({key: proof[key] for key in ("all_schema_python_inputs_byte_exact", "uncovered_schema_selected_paths", "producer_B_paths", "producer_A_paths", "known_router_marker_test_selected")}))
print("proof_sha256=" + hashlib.sha256(out.read_bytes()).hexdigest())
