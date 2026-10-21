"""New owned cache snapshot only; no source adoption or policy change."""
from pathlib import Path
import hashlib
import json
import shutil

here = Path(__file__).resolve().parent
old = here / "subkeys-v1"
new = here / "authenticated-payload-v1"
new.mkdir()
shutil.copytree(old / "source", new / "source")
pins = {p.relative_to(old / "source").as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted((old / "source").rglob("*")) if p.is_file()}
assert len(pins) == 28
(new / "base-pins.json").write_bytes((json.dumps(pins, indent=2) + "\n").encode())
for name in ["run_inner.py", "run_linux.py", "pytest.ini"]:
    text = (old / name).read_text(encoding="utf-8")
    if name == "run_inner.py":
        text = text.replace("'fileformat','subkeys']", "'fileformat','subkeys','envelope']")
        text = text.replace("test_subkeys.py", "test_authenticated_payload.py")
    if name == "run_linux.py":
        text = text.replace("si3-subkeys", "si3-authenticated-payload")
        text = text.replace("CACHE ONLY derive-only new subkeys test module; no earlier foundation test rerun or file crypto/storage/full SI3 acceptance", "CACHE ONLY opaque authenticated payload new module; no earlier foundation rerun, JSON/index/storage/runtime/full SI3 acceptance")
    (new / name).write_bytes(text.encode())
errors = new / "source/src/trader_safebox/vault/errors.py"
errors.write_bytes(errors.read_bytes() + b'''

class VaultKeyMissingError(VaultUnavailableError):
    """No supplied subkeys; no key input or foreign exception text is retained."""

    def __init__(self) -> None:
        super().__init__("KEY_MISSING")


class VaultKeyWrongError(VaultUnavailableError):
    """No supplied identifier matched untrusted metadata; this proves no cause."""

    def __init__(self) -> None:
        super().__init__("KEY_WRONG")
''')
print(new)
