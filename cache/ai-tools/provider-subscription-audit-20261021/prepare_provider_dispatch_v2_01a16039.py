"""Preserve accepted v1 entirely; new cache epoch for only native mapping guard."""
from pathlib import Path
import hashlib
import json
import shutil

here = Path(__file__).resolve().parent
old = here / "provider-dispatch-v1"
new = here / "provider-dispatch-v2"
new.mkdir()
shutil.copytree(old / "source", new / "source")
for name in ["run_inner.py", "run_linux.py", "pytest.ini", "format_new_01a16039.py"]:
    shutil.copyfile(old / name, new / name)
pins = {p.relative_to(old / "source").as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in (old / "source").rglob("*") if p.is_file()}
(new / "v1-pins.json").write_bytes((json.dumps(pins, indent=2) + "\n").encode())
path = new / "run_linux.py"
text = path.read_bytes().decode()
text = text.replace("inner=(here/'run_inner.py').read_text()", "inner=(here/'run_inner.py').read_text()\nif sys.argv[1:]==['--guards-red']:\n    inner=inner.replace(\"'tests/test_provider_dispatch.py'],plugins=\",\"'tests/test_provider_dispatch.py','-k','foreign_type_hash'],plugins=\")")
text = text.replace("if sys.argv[1:]==['--pytest-only']:jobs=jobs[1:]", "if sys.argv[1:]==['--pytest-only']:jobs=jobs[1:]\nif sys.argv[1:]==['--guards-red']:jobs=jobs[1:2]")
path.write_bytes(text.encode())
print(new)
