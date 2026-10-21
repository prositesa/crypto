"""Stop only this session's stalled Windows development pytest process."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = Path("C:/Users/NSDAA/CRYPTO")
source = (HERE / "stop-own-hung-windows-dev.ps1").read_bytes()
assert sha256(source).hexdigest() == "8a0102d76d1d5c48b1dad3e6799c7883f888303fd5be9b460ef27866bab09d45"
result = subprocess.run(
    ["powershell.exe", "-NoProfile", "-Command", source.decode()],
    cwd=ROOT, capture_output=True, timeout=30, check=False,
)
receipt = {
    "exit": result.returncode,
    "stdout": result.stdout.decode(errors="replace"),
    "stderr": result.stderr.decode(errors="replace"),
    "scope": "One exact own venv pytest command; no execution-policy setting change",
}
target = HERE / "own-windows-stop-escalated-result.json"
with target.open("x", encoding="utf-8") as stream:
    json.dump(receipt, stream, indent=2)
    stream.write("\n")
print(json.dumps(receipt))
raise SystemExit(result.returncode)
