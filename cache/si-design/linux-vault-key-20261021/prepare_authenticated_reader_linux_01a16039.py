"""Select only raw required accepted source dependencies; no runtime imports."""
from pathlib import Path
import ast
import hashlib
import json
import shutil

here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(here / "authenticated-reader-root-cache-scope.json") == "2e837dd41fb1f9308a8a42b89457bfe82fdbac4e1e09dd7ed3ed29c36b632a67"
parent = here / "composition-v1/source"
out = here / "authenticated-reader-v1"
out.mkdir()
source = out / "source"
source.mkdir()
pending = ["trader_safebox.vault.composition"]
chosen = set()
while pending:
    module = pending.pop()
    relative = Path("src") / Path(*module.split("."))
    relative = relative.with_suffix(".py") if (parent / relative.with_suffix(".py")).is_file() else relative / "__init__.py"
    if relative in chosen:
        continue
    chosen.add(relative)
    for n in ast.walk(ast.parse((parent / relative).read_bytes())):
        if isinstance(n, ast.ImportFrom) and n.module and n.module.startswith("trader_safebox"):
            pending.append(n.module)
            for alias in n.names:
                candidate = Path("src") / Path(*n.module.split(".")) / (alias.name + ".py")
                if (parent / candidate).is_file():
                    pending.append(n.module + "." + alias.name)
        elif isinstance(n, ast.Import):
            pending.extend(a.name for a in n.names if a.name.startswith("trader_safebox"))
for relative in ["pyproject.toml", "src/trader_safebox/__init__.py", "src/trader_safebox/vault/__init__.py", "tests/__init__.py", "tests/safebox/__init__.py", "tests/safebox/vault/__init__.py"]:
    chosen.add(Path(relative))
base = {}
for relative in sorted(chosen):
    target = source / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(parent / relative, target)
    base[relative.as_posix()] = sha(target)
(out / "base-pins.json").write_bytes((json.dumps(base, indent=2) + "\n").encode())
for name in ["run_linux.py", "run_inner.py", "pytest.ini", "format_new_01a16039.py"]:
    text = (here / "composition-v1" / name).read_bytes().decode()
    text = text.replace("test_composition.py", "test_file_vault_read.py").replace("composition.py", "filevault.py")
    text = text.replace("si3-composition", "si3-authenticated-reader")
    if name == "run_linux.py":
        text = text.replace("'--tmpfs','/tmp:rw,exec,mode=1777,size=268435456',", "'--tmpfs','/tmp:rw,exec,mode=1777,size=268435456',\n          '--tmpfs','/vault-test:rw,noexec,mode=0700,uid=1000,gid=1000,size=16777216',")
        text = text.replace("CACHE ONLY bytes-only vault composition new module; no earlier foundation rerun, storage/runtime/full SI3 acceptance", "CACHE ONLY authenticated reader new module; no old foundation rerun or full SI3/durability/runtime acceptance")
    if name == "run_inner.py":
        start = text.index("for name in [")
        end = text.index(":\n    module=", start)
        modules = sorted(p.stem for p in chosen if p.as_posix().startswith("src/trader_safebox/vault/") and p.name != "__init__.py") + ["filevault"]
        text = text[:start] + "for name in " + repr(modules) + text[end:]
    if name == "format_new_01a16039.py":
        text = text.replace("test_file_vault_read.py", "test_file_vault_read.py")
    (out / name).write_bytes(text.encode())
print(out, len(base))
