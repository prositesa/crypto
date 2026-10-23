"""Re-run the Windows sweep's SURVIVED mutants of one module on Linux x64 against the union
suite's Linux-only modules too (FIFO intake, file I/O), in one container (gate image b04f0459,
no network, uid 1000, the parts' /vault-test tmpfs). A Windows survivor counts as a survivor of
the union only if it also survives here.
Usage: python -I recheck_survivors_linux.py <module-key> <out.json>"""
import ast
import os
import importlib.util
import json
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
CAND = HERE.parents[1]
IMAGE = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
WT = "C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f"
spec = importlib.util.spec_from_file_location("mw", HERE / "mutate_windows.py")
mw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mw)
UNION = ["tests/safebox/vault", "tests/safebox/test_duration.py"]

INNER = r'''import json, os, shutil, subprocess, sys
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
'''


def main() -> int:
    key, out_path = sys.argv[1], Path(sys.argv[2])
    rel = mw.TARGETS[key][0]
    survivors = [r["mutant"] for r in json.loads((HERE / f"mut-{key}.json").read_bytes())["mutants"]
                 if r["outcome"] == "SURVIVED"]
    work = HERE / (f"linux-recheck-{key}" + ("-only" if os.environ.get("RECHECK_ONLY") else ""))
    if work.exists():
        shutil.rmtree(work)
    (work / "mutants").mkdir(parents=True)
    src = work / "source"
    shutil.copytree(CAND / "tree", src)
    ini = subprocess.run(["git", "-C", WT, "show", "31925f6e:tests/safebox/pytest.ini"],
                         capture_output=True, check=True).stdout
    (src / "tests/safebox/pytest.ini").write_bytes(ini)
    original = (CAND / "tree" / rel).read_text(encoding="utf-8")
    tree = ast.parse(original)
    (work / "mutants" / "M000-BASELINE-unparsed.py").write_text(ast.unparse(tree) + "\n", encoding="utf-8")
    catalog = {"M000-BASELINE-unparsed": "baseline"}
    n = 0
    only = os.environ.get("RECHECK_ONLY")
    for desc, idx, how in mw.sites(tree):
        if only and desc != only:
            continue
        if desc in survivors and (only or desc not in catalog.values()):
            n += 1
            name = f"M{n:03d}"
            (work / "mutants" / f"{name}.py").write_text(ast.unparse(mw.apply(tree, idx, how)) + "\n", encoding="utf-8")
            catalog[name] = desc
    (work / "inner.py").write_text(INNER, encoding="utf-8")
    command = [
        "docker", "run", "--rm", "--pull=never", "--name", "si3-review-recheck-" + uuid.uuid4().hex[:10],
        "--platform", "linux/amd64", "--network", "none", "--read-only", "--user", "1000:1000",
        "--memory", "2g", "--cpus", "2", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "--tmpfs", "/tmp:rw,exec,mode=1777,size=536870912",
        "--tmpfs", "/vault-test:rw,noexec,mode=0700,uid=1000,gid=1000,size=16777216",
        "--mount", f"type=bind,source={src},target=/source,readonly",
        "--mount", f"type=bind,source={work / 'mutants'},target=/mutants,readonly",
        "--mount", f"type=bind,source={work},target=/control,readonly",
        "--workdir", "/tmp", "--env", "LC_ALL=C.UTF-8", "--env", "HOME=/tmp",
        "--entrypoint", "/opt/venv/bin/python", IMAGE, "-I", "-B", "/control/inner.py", rel, *UNION,
    ]
    done = subprocess.run(command, capture_output=True, check=False, timeout=3600)
    rows = []
    for line in done.stdout.decode("utf-8", "replace").splitlines():
        if line.startswith("MUT "):
            r = json.loads(line[4:])
            r["mutant"] = catalog[r["id"]]
            r["outcome"] = ("BASELINE_GREEN" if r["exit"] == 0 else "BASELINE_RED") if r["id"].startswith("M000") \
                else ("KILLED_ON_LINUX" if r["exit"] != 0 else "SURVIVED_ON_LINUX")
            rows.append(r)
            print(f"{r['outcome']:18s} {r['mutant'][:70]:70s} {r['first_failure'][:120]}")
    out_path.write_text(json.dumps({"module": rel, "image": IMAGE, "tests": UNION,
                                    "container_exit": done.returncode, "results": rows,
                                    "stderr_tail": done.stderr.decode("utf-8", "replace")[-400:]},
                                   indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
