import json, os, shutil, subprocess, sys
from pathlib import Path
results = []
for mutant in sorted(Path("/mutants").glob("*.py")):
    root = Path("/tmp/source")
    if root.exists():
        shutil.rmtree(root)
    shutil.copytree("/source", root)
    for p in [root, *root.rglob("*")]:
        p.chmod(0o755 if p.is_dir() else 0o644)
    shutil.copyfile(mutant, root / "src/trader_safebox/vault/filevault.py")
    for p in Path("/vault-test").iterdir():
        shutil.rmtree(p) if p.is_dir() and not p.is_symlink() else p.unlink()
    env = dict(os.environ, PYTHONPATH=str(root / "src"), PYTHONDONTWRITEBYTECODE="1")
    where = subprocess.run(["/opt/venv/bin/python", "-c", "import trader_safebox.vault.filevault as f; print(f.__file__)"],
                           cwd=root, env=env, capture_output=True).stdout.decode().strip()
    done = subprocess.run(["/opt/venv/bin/python", "-m", "pytest", "-p", "no:cacheprovider", "-x", "-q",
                           "--no-header", *sys.argv[1:]], cwd=root, env=env, capture_output=True, timeout=600)
    out = done.stdout.decode("utf-8", "replace").splitlines()
    first = next((l for l in out if l.startswith(("FAILED", "ERROR"))), "")
    results.append({"id": mutant.stem, "exit": done.returncode, "where": where,
                    "tail": [l for l in out if l.strip()][-1:], "first_failure": first[:300]})
    print("MUT " + json.dumps(results[-1]), flush=True)
