"""Prepare a byte-pinned static-only union; never touches source worktrees."""
from __future__ import annotations
import ast
import hashlib
import json
import subprocess
from pathlib import Path
R = Path("C:/Users/NSDAA/CRYPTO")
E = R / ".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1"
N = E / "initial-s9-source-v1/nonempty-recovery-v1/nonflat-recovery-v1"
P = E / "native-protection-v1"
U = N / "protection-union-v1"
BASE = "04e44aca2cf5d8800bfcb067523dabd0cea14058"
SHA = lambda value: hashlib.sha256(value).hexdigest()
def save(path: Path, value: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        assert path.read_bytes() == value, f"immutable mismatch: {path}"
    else:
        path.write_bytes(value)
def git_file(path: str) -> bytes:
    return subprocess.run(["git", "show", BASE+":"+path], cwd=R, capture_output=True, check=True).stdout
assert SHA((N/"claude-integration-v4/integration.patch").read_bytes()) == "f4a5b2726fac9e0909116dbe0c22e272317824b4f01fcdc411b4deef40dea6be"
assert SHA((P/"integration.patch").read_bytes()) == "21668fdabaa13d935bd5e1c535af38cd328e2fbabe6fa206f6a2546f3cf8cb0f"
meta = json.loads((P/"INTEGRATION_WIP.json").read_text(encoding="utf-8"))
rows = {}
for path, pin in meta["files"].items():
    assert path.startswith("src/") and ".." not in Path(path).parts
    base = git_file(path)
    supplier = (P/"integration-shadows"/path).read_bytes()
    assert SHA(base) == pin["base_sha256"]
    assert SHA(supplier) == pin["proposed_sha256"]
    save(U/"base"/path, base)
    save(U/"supplier"/path, supplier)
    own_path = N/"claude-integration-v4/candidate"/path
    if own_path.exists():
        own = own_path.read_bytes()
        save(U/"own"/path, own)
        result = subprocess.run(["git", "merge-file", "-p", str(U/"supplier"/path), str(U/"base"/path), str(U/"own"/path)], cwd=R, capture_output=True)
        save(U/"merge-raw"/path, result.stdout)
        save(U/"merge-logs"/(Path(path).name+".stderr"), result.stderr)
        rows[path] = {"base_sha256":SHA(base),"supplier_sha256":SHA(supplier),"own_sha256":SHA(own),"merge_exit":result.returncode,"merged_sha256":SHA(result.stdout)}
        if result.returncode:
            continue
        final=result.stdout
    else:
        final=supplier
        rows[path]={"base_sha256":SHA(base),"supplier_sha256":SHA(supplier),"merge_exit":0,"merged_sha256":SHA(final)}
    compile(final, path, "exec", dont_inherit=True)
    save(U/"candidate"/path, final)
save(U/"MERGE_PREPARATION.json", (json.dumps({"base":BASE,"own_source":"471a58ea99a94656cd22c52fc9463d6fe157b66c","own_patch":"f4a5b2726fac9e0909116dbe0c22e272317824b4f01fcdc411b4deef40dea6be","supplier_patch":"21668fdabaa13d935bd5e1c535af38cd328e2fbabe6fa206f6a2546f3cf8cb0f","supplier_commit":"PENDING","status":"PROPOSED_UNION_PREPARATION_ONLY","files":rows,"no_runtime":True},indent=2,sort_keys=True)+"\n").encode("utf-8"))
print(json.dumps(rows,indent=2))
raise SystemExit(any(row["merge_exit"] for row in rows.values()))
