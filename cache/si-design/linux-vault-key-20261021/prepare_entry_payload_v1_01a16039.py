"""Build only the authorized two-file entry primitive cache snapshot."""
from pathlib import Path
import hashlib
import json
import shutil

here = Path(__file__).resolve().parent
scope = here / "entry-payload-root-scope-01a16039.json"
assert hashlib.sha256(scope.read_bytes()).hexdigest() == "39feba467aa4c38e7b1e684e892b023ce1b133b0de84c1463b72be80537f3b25"
old = here / "authenticated-payload-v1/nonce-callback-v2"
new = here / "entry-payload-v1"
new.mkdir()
shutil.copytree(old / "source", new / "source")
pins = {p.relative_to(old / "source").as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted((old / "source").rglob("*")) if p.is_file()}
assert len(pins) == 30
(new / "base-pins.json").write_bytes((json.dumps(pins, indent=2) + "\n").encode())
for name in ["run_inner.py", "run_linux.py", "pytest.ini"]:
    text = (old / name).read_text(encoding="utf-8")
    if name == "run_inner.py":
        text = text.replace("'subkeys','envelope']", "'subkeys','envelope','entry_payload']")
        text = text.replace("test_authenticated_payload.py", "test_entry_payload.py")
    if name == "run_linux.py":
        text = text.replace("si3-authenticated-payload", "si3-entry-payload")
        text = text.replace("CACHE ONLY opaque authenticated payload new module; no earlier foundation rerun, JSON/index/storage/runtime/full SI3 acceptance", "CACHE ONLY entry Secret/AAD primitive new module; no earlier foundation rerun, JSON/index/storage/runtime/full SI3 acceptance")
    (new / name).write_bytes(text.encode())
text = (old / "format_new_01a16039.py").read_text(encoding="utf-8")
text = text.replace("src/trader_safebox/vault/envelope.py", "src/trader_safebox/vault/entry_payload.py").replace("tests/safebox/vault/test_authenticated_payload.py", "tests/safebox/vault/test_entry_payload.py")
text = text.replace("inherited27 + prior errors AST", "inherited30")
(new / "format_new_01a16039.py").write_bytes(text.encode())
print(new)
