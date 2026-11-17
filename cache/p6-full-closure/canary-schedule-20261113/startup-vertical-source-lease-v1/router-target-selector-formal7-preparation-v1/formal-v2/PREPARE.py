"""Create inert metadata and a bounded derivative of the reviewed metrics reader."""
from pathlib import Path
import hashlib
import json

P = Path(__file__).parent
B = P.parents[1]
source = B / "router-target-selector-three-small-probe-plan-v1/repair-v4/REMOTE_METRICS.py"
raw = source.read_bytes()
text = raw.decode("utf-8")
old = 'prefixes = tuple("DIAG-P56-SMALL-858-" + name + "-A-" for name in ("TEST", "TEST2", "TEST3"))'
new = 'prefixes = ("FORMAL206-armA-", "FORMAL206-armB-")'
assert text.count(old) == 1
text = text.replace(old, new)
old = 'owned_runs[str(run) + "/A/work"] = (pgid, start)'
new = ('leg = "A" if run.name.startswith("FORMAL206-armA-") else "B"\n'
       '            owned_runs[str(run) + "/" + leg + "/work"] = (pgid, start)')
assert text.count(old) == 1
text = text.replace(old, new)
compile(text, str(P / "REMOTE_METRICS.py"), "exec")
destination = P / "REMOTE_METRICS.py"
if destination.exists():
    assert destination.read_bytes() == text.encode("utf-8")
else:
    destination.write_bytes(text.encode("utf-8"))
files = {}
for name in ("DISPATCHER.py", "REMOTE_METRICS.py", "PREPARE.py"):
    content = (P / name).read_bytes()
    compile(content, str(P / name), "exec")
    files[name] = {"sha256": hashlib.sha256(content).hexdigest(), "bytes": len(content)}
result = {
    "status": "PREPARED_ONLY_NO_DISPATCH",
    "files": files,
    "metrics_original_sha256": hashlib.sha256(raw).hexdigest(),
    "metrics_delta": "Only fixed formal labels and A/B work path; no cmdline/environ reader.",
    "original_e385_preserved": True,
    "original_fixed_tools_unchanged": True,
    "preparation_failures": [
        "Read-only guessed old summary path absent; no source or old artifact changed.",
        "Inline PowerShell/Python quoting SyntaxError before execution; replaced with this literal script.",
    ],
}
(P / "PREPARATION.json").write_bytes((json.dumps(result, indent=2) + "\n").encode("utf-8"))
print(json.dumps(files))
