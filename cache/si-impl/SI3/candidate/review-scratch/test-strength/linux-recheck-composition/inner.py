import json, os, shutil, subprocess, sys
from pathlib import Path
rel = sys.argv[1]
for mutant in sorted(Path("/mutants").glob("*.py")):
    root = Path("/tmp/source")
    if root.exists():
        shutil.rmtree(root)
    shutil.copytree("/source", root)
    for p in [root, *root.rglob("*")]:
        p.chmod(0o755 if p.is_dir() else 0o644)
    shutil.copyfile(mutant, root / rel)
    for p in Path("/vault-test").iterdir():
        shutil.rmtree(p) if p.is_dir() and not p.is_symlink() else p.unlink()
    env = dict(os.environ, PYTHONPATH=str(root / "src"), PYTHONDONTWRITEBYTECODE="1")
    done = subprocess.run(["/opt/venv/bin/python", "-m", "pytest", "-p", "no:cacheprovider", "-x", "-q",
                           "--no-header", *sys.argv[2:]], cwd=root, env=env, capture_output=True, timeout=900)
    out = done.stdout.decode("utf-8", "replace").splitlines()
    first = next((l for l in out if l.startswith(("FAILED", "ERROR"))), "")
    print("MUT " + json.dumps({"id": mutant.stem, "exit": done.returncode,
          "tail": [l for l in out if l.strip()][-1:], "first_failure": first[:300]}), flush=True)
