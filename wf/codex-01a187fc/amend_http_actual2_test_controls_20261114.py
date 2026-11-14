"""Record measured three-file repair scope before any supporting test edit."""
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-portal-http-runtime"
E = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1/actual2-repair-claim-v1"
path = W / "tests/unit/dash/test_app.py"
before = hashlib.sha256(path.read_bytes()).hexdigest()
assert before == "db879adf93f320508abbb5629e40dae2c04aaefe7c893bc53b9a5266f29d8760"
out = E / "MEASURED_TEST_APP_AMENDMENT_BEFORE_EDIT.json"
assert not out.exists()
out.write_text(json.dumps({
    "at": datetime.now(UTC).isoformat(), "initial_claim_sha256": "2806f1edde77951a328d6eb6d2d86f4a515060aa2b81d8853d07d3278f8f3331",
    "effective_source": "SAME HTTP7 existing195 actual2 correction; init/app +test_app only",
    "measurement": "APP2 factory guard compares original three complete factory bodies. Genuine initialization may occur in original _HTTP/_Runtime constructors BEFORE fields/native effects, preserving the original3 factory bodies and existing APP2 controls exactly.",
    "allowed_supporting_file": "tests/unit/dash/test_app.py", "before_sha256": before,
    "allowed_append": "Two genuine control functions/three literal cases only: replaced header-policy origin before actual create_app must refuse with zero foreign/native effects then restored factory works; original header-return observation mutates current response headers/body during initialization and actual owner must HOLD before native effects without resealing.",
    "must_preserve": ["all original test_app definitions/bodies/decorators/payloads/assertions", "old52 business and safeoperand2 controls", "security/architecture files and factory3 bodies", "original immutable retained response bytes and original function/code/global capsule", "no import-time call disguised as assignment /no native authority flag/no late request recapture"],
    "before_source_edit_requirement": "Author records exact new function names/before hash/current Now row summary in own existing HF amendment commit, pushes it BEFORE source/test changes; Root owns main only.",
    "runtime_authorized": False, "native_authorized": False, "source_release": "three named files only after own before-edit amendment commit",
}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"path": str(out), "sha256": hashlib.sha256(out.read_bytes()).hexdigest()}))
