import json, os, shutil, subprocess, sys
from pathlib import Path
cases = json.loads(Path("/control/cases.json").read_text())
for case in cases:
    root = Path("/tmp/source")
    if root.exists():
        shutil.rmtree(root)
    shutil.copytree("/source", root)
    for p in [root, *root.rglob("*")]:
        p.chmod(0o755 if p.is_dir() else 0o644)
    if case["file"]:
        shutil.copyfile("/variants/" + case["variant"] + ".py", root / case["file"])
    for p in Path("/vault-test").iterdir():
        shutil.rmtree(p) if p.is_dir() and not p.is_symlink() else p.unlink()
    env = dict(os.environ, PYTHONPATH=str(root / "src"), PYTHONDONTWRITEBYTECODE="1")
    shutil.rmtree("/tmp/basetemp", ignore_errors=True)
    done = subprocess.run(["/opt/venv/bin/python", "-m", "pytest", "-p", "no:cacheprovider", "-q", "--no-header",
                           "--basetemp=/tmp/basetemp", *case["args"]], cwd=root, env=env, capture_output=True,
                          timeout=900)
    out = done.stdout.decode("utf-8", "replace").splitlines()
    print("RES " + json.dumps({"id": case["id"], "exit": done.returncode,
          "failed": [l[:200] for l in out if l.startswith(("FAILED", "ERROR"))][:6],
          "tail": [l for l in out if l.strip()][-1:]}), flush=True)
