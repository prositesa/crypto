"""Prepare one-digest CACHE tool proposal from the actual current ee47 tool."""

import subprocess
import sys
from pathlib import Path

OUT = Path(__file__).parent
PRIOR = OUT.parent / "lock-parent-contract-cc65" / "measured-parent-only" / "tool-preparation"
TARGET = OUT / "tool-preparation"
TARGET.mkdir(exist_ok=True)
text = (PRIOR / "prepare_policy.py").read_text(encoding="utf-8")
text = text.replace('EXPECTED = "43acd2a3a42f065b7f58a4a67131df703f1803f7ab1e8a388523cd448d292247"', 'EXPECTED = "ee47b284a7eea863125a82a07b21bf0ea04906a6fbf62d41b52a5e0a14d665ed"')
text = text.replace('OLD = "72f14ef8d78515c004adccf66977c97ca4754ee09f553a6261d841564e9def5b"', 'OLD = "4d6860330ff4eb56da5117f3a04ffe1422fe1102d419ba2052478646e6f34e41"')
text = text.replace('NEW = "4d6860330ff4eb56da5117f3a04ffe1422fe1102d419ba2052478646e6f34e41"', 'NEW = "314032b2d0664a188e83effa53edf184a1a943ef3909fa13629b7167ad4cf157"')
text = text.replace("check_historical_pin_tool_v3.py", "check_historical_pin_tool_v4.py")
text = text.replace("assert len(calls) == 11", "assert len(calls) == 12")
text = text.replace("FINITE_CONSUMER_4D686", "FINITE_CONSUMER_314032")
text = text.replace("existing_C11", "existing_C12")
text = text.replace("old_cc65", "old_E367")
text = text.replace("Actual adopted4D686 source", "Actual adoptedDCD source")
anchor = '(OUT / "PROOF.json").write_text'
details = '''report_path = ROOT / ".cache/integration/p6-cli-disposition-adoption-01a20b61/historical-pin-tool-v4-measured-parent/ACTUAL-TOOL-CONTROLS.json"
report_raw = report_path.read_bytes()
report = json.loads(report_raw)
assert report["tool_sha256"] == EXPECTED and report["consumer_sha256"] == OLD
assert len(report["cases"]) == 12 and all(row["status"] == "PASS" for row in report["cases"])
proof["existing_C12_result_path"] = str(report_path)
proof["existing_C12_result_sha256"] = hashlib.sha256(report_raw).hexdigest()
proof["existing_C12_result_scope"] = "Previous ee47/4d686 only; not a result for this candidate"
proof["proposed_actual_source_head"] = "dcd66fa6561e22b641e307cc4d10576fff30549a"
proof["old_E367_source_head"] = "e36773bbba3a79642f21e4544bee3b059f586bd0"
proof["source_review_state"] = "PENDING_SAME_PRIVILEGED_ACTUAL_SOURCE_CLOSED0"
'''
assert text.count(anchor) == 1
text = text.replace(anchor, details + anchor)
(TARGET / "prepare_policy.py").write_text(text, encoding="utf-8")
subprocess.run([sys.executable, "-I", str(TARGET / "prepare_policy.py")], check=True)
