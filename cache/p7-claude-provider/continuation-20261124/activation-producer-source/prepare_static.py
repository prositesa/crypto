"""Static source preparation only; no product imports or product execution."""

import ast
import hashlib
import json
import re
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = Path(__file__).parent
SOURCE = OUT / "source"
RUFF = ROOT / ".venv/Scripts/ruff.exe"
BASE = "81dd5fdb01092ad4d593bc51253680e5f6a1044a"
rows = []
for relative in [
    "src/trader_safebox/attestd/export_owner.py",
    "tests/safebox/attestd/test_export_owner.py",
]:
    path = SOURCE / relative
    data = path.read_bytes().replace(b'match="^', b'match=r"^')
    checked = subprocess.run(
        [str(RUFF), "check", "--stdin-filename", relative, "--fix", "-"],
        cwd=ROOT, input=data, capture_output=True,
    )
    assert checked.returncode in {0, 1}, checked.stderr
    path.write_bytes(checked.stdout)
    formatted = subprocess.run(
        [str(RUFF), "format", "--stdin-filename", relative, "-"],
        cwd=ROOT, input=path.read_bytes(), capture_output=True, check=True,
    )
    path.write_bytes(formatted.stdout)
    final = subprocess.run(
        [str(RUFF), "check", "--stdin-filename", relative, "--output-format", "concise", "-"],
        cwd=ROOT, input=path.read_bytes(), capture_output=True,
    )
    ast.parse(path.read_bytes())
    rows.append({"path": relative, "exit": final.returncode, "stdout": final.stdout.decode(), "stderr": final.stderr.decode()})

ledger_path = "src/trader_safebox/ledger.py"
ledger = subprocess.run(["git", "show", BASE + ":" + ledger_path], cwd=ROOT, check=True, capture_output=True).stdout
needle = b'    SBOX_INIT = "SBOX_INIT"\n'
assert ledger.count(needle) == 1
candidate = ledger.replace(needle, needle + b'    SBOX_EXPORT_RESERVED = "SBOX_EXPORT_RESERVED"\n')
(SOURCE / ledger_path).parent.mkdir(parents=True, exist_ok=True)
(SOURCE / ledger_path).write_bytes(candidate)

manifest_path = "src/trader_safebox/data/MANIFEST.toml"
manifest = subprocess.run(["git", "show", BASE + ":" + manifest_path], cwd=ROOT, check=True, capture_output=True).stdout.decode()
digest = lambda data: hashlib.sha256(data).hexdigest()
old = digest(ledger)
assert manifest.count('path = "' + ledger_path + '"\nkind = "FILE"\nsha256 = "' + old + '"') == 1
manifest = manifest.replace('path = "' + ledger_path + '"\nkind = "FILE"\nsha256 = "' + old + '"', 'path = "' + ledger_path + '"\nkind = "FILE"\nsha256 = "' + digest(candidate) + '"')
for relative in ["src/trader_safebox/attestd/export_owner.py", "tests/safebox/attestd/test_export_owner.py"]:
    manifest += '\n[[file]]\npath = "' + relative + '"\nkind = "FILE"\nsha256 = "' + digest((SOURCE / relative).read_bytes()) + '"\n'
(SOURCE / manifest_path).parent.mkdir(parents=True, exist_ok=True)
(SOURCE / manifest_path).write_text(manifest, encoding="utf-8", newline="\n")
(OUT / "static-result.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
print(json.dumps(rows, indent=2))
