"""Copy exact static-GREEN native DATA controls, keeping all product trees held."""
import hashlib
import json
import subprocess
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
O = C / ".cache/integration/p6-default-portal-ca-01a20b61"
W = C / ".claude/worktrees/p6-default-portal-ca-01a20b61"
HEAD = "b9b2a0ff74fefb442def8bc0fc5379be82e6f605"
PATH = "tests/unit/dash/test_server_inherited_tls.py"
proof = json.loads((O / "static-v4/result.json").read_bytes())
raw = (O / "candidate" / PATH).read_bytes()
if proof["results"] != {"ruff": 0, "format": 0, "mypy": 0} or hashlib.sha256(raw).hexdigest() != proof["files"][PATH]:
    raise RuntimeError("actual cache static/input changed")
head = subprocess.run(["git", "-C", str(W), "rev-parse", "HEAD"], check=True, capture_output=True).stdout.decode().strip()
if head != HEAD or (W / PATH).exists():
    raise RuntimeError("preserve exact original source and new test path")
(W / PATH).write_bytes(raw)
hf = W / "docs/HANDOFF.md"
text = hf.read_text(encoding="utf-8")
anchor = "# HANDOFF: current work\n\n"
row = (
    "- **P6-DEFAULT-PORTAL-FIRST-RED2-AND-FD-BASELINE-20261124:** cleanb9b LinuxDIAG RED2/PASS1/"
    "2.5s proves actualbounddefault missingissuer and sameCSR responseRATE; originalleafprofilepositive "
    "held. Archived8e22d47655ee4fcc31ff5de99f2d448a2e9b45f6b7d61fd897904f2ef6469a2b byteCRC6/"
    "frozenremoved, not3failedtests (thirdfinding=step). This successor adds only4 actualLinux1002/"
    "RootFD7/SSL causalcontrols with declared syntheticTLS, producttreesstillheld; actualdefault "
    "newFDloader absent, LinuxbaselineUNRUN. No nativeRouter/default/phase/releasecredit; source16 "
    "repair remainsowned.\n\n"
)
if text.count(anchor) != 1:
    raise RuntimeError("HANDOFF anchor moved")
hf.write_text(text.replace(anchor, anchor + row, 1), encoding="utf-8", newline="\n")
print("test-only native FD baseline prepared; source held")
