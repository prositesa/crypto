import json, os, shutil, subprocess, sys
from pathlib import Path
for variant in ("candidate", "mutant-H3"):
    root = Path("/tmp/source")
    if root.exists():
        shutil.rmtree(root)
    shutil.copytree("/source", root)
    for p in [root, *root.rglob("*")]:
        p.chmod(0o755 if p.is_dir() else 0o644)
    shutil.copyfile(f"/variants/{variant}.py", root / "src/trader_safebox/vault/filevault.py")
    env = dict(os.environ, PYTHONPATH=str(root / "src"), PYTHONDONTWRITEBYTECODE="1")
    done = subprocess.run(["/opt/venv/bin/python", "-m", "pytest", "-p", "no:cacheprovider", "-q",
                           "--no-header", "tests/safebox/vault/test_held_index_auth.py"],
                          cwd=root, env=env, capture_output=True, timeout=600)
    out = done.stdout.decode("utf-8", "replace").splitlines()
    print("RES " + json.dumps({"variant": variant, "exit": done.returncode,
          "failed": [l for l in out if l.startswith("FAILED")], "tail": [l for l in out if l.strip()][-1:]}), flush=True)
