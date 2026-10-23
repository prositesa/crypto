"""Reviewer (test strength) for SB-SI3-CONS: mutants of the held-auth-reader extraction in the
candidate's filevault.py (333ecd0c; the held part closed on runtime observation only, without any
mutation/causal evidence), judged by the union suite's three file-I/O modules on Linux x64.

One container (gate image b04f0459, --network none, read-only root, uid 1000, cap-drop ALL, the
parts' private /vault-test tmpfs) runs every mutant sequentially: copy /source to /tmp/source,
replace filevault.py with /mutants/<id>.py, run pytest -x on test_held_index_auth.py,
test_file_vault_read.py and test_atomic_file_replace.py. The candidate tree is never written.
Usage: python -I mutate_linux_filevault.py <out.json>
"""
import ast
import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
CAND = HERE.parents[1]
TREE = CAND / "tree"
import os
WORK = HERE / os.environ.get("MUT_WORK", "mut-linux")
IMAGE = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
WT = "C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f"
REL = "src/trader_safebox/vault/filevault.py"
TESTS = ["tests/safebox/vault/test_held_index_auth.py", "tests/safebox/vault/test_file_vault_read.py",
         "tests/safebox/vault/test_atomic_file_replace.py"]
FIRST, LAST = 160, 242  # _read_authenticated_fd, _open_authenticated_at, _perform

spec = importlib.util.spec_from_file_location("mw", HERE / "mutate_windows.py")
mw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mw)

HAND = [
    ("H1 _open_authenticated_at: drop 'primary = False' (post-open OSError mapped as primary)",
     "        primary = False\n        reason, answer = _read_authenticated_fd(",
     "        reason, answer = _read_authenticated_fd("),
    ("H2 OSError branch returns fd None", "return _fs_reason(error, primary=primary), None, fd",
     "return _fs_reason(error, primary=primary), None, None"),
    ("H3 Exception branch returns fd None", "        return \"STORAGE\", None, fd",
     "        return \"STORAGE\", None, None"),
    ("H4 Exception branch reason UNAVAILABLE", "        return \"STORAGE\", None, fd",
     "        return \"UNAVAILABLE\", None, fd"),
    ("H5 Exception branch widened to BaseException (swallows active controls)",
     "    except Exception:  # noqa: BLE001 -- Original fixed storage refusal, without foreign detail.",
     "    except BaseException:  # noqa: BLE001"),
    ("H6 open primary relative to cwd instead of the held parent (dir_fd=None)",
     "fd = _acquire(\"vault.tv1\", _FILE_FLAGS, fds, dir_fd=parent_fd)",
     "fd = _acquire(\"vault.tv1\", _FILE_FLAGS, fds, dir_fd=None)"),
    ("H7 snapshot comparison dropped", "    if size != before.st_size or _snapshot(before) != _snapshot(after):",
     "    if size != before.st_size:"),
    ("H8 size comparison dropped", "    if size != before.st_size or _snapshot(before) != _snapshot(after):",
     "    if _snapshot(before) != _snapshot(after):"),
    ("H9 read request without +1 (cannot see growth past the bound)",
     "        chunk = _read(fd, MAX_FILE_BYTES - size + 1)", "        chunk = _read(fd, MAX_FILE_BYTES - size)"),
    ("H10 _perform ignores the helper's reason", "    reason, answer, _ = _open_authenticated_at(parent, uid, keys, namespace, fds)\n    return reason, answer",
     "    reason, answer, _ = _open_authenticated_at(parent, uid, keys, namespace, fds)\n    return \"UNAVAILABLE\", answer"),
    ("H11 second fstat taken before the read loop (stale after-snapshot)",
     "    after = _fstat(fd)\n    if size != before.st_size", "    after = before\n    if size != before.st_size"),
]

INNER = r'''import json, os, shutil, subprocess, sys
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
'''


def main() -> int:
    out_path = Path(sys.argv[1])
    if WORK.exists():
        shutil.rmtree(WORK)
    (WORK / "mutants").mkdir(parents=True)
    src = WORK / "source"
    shutil.copytree(TREE, src)
    ini = subprocess.run(["git", "-C", WT, "show", "31925f6e:tests/safebox/pytest.ini"],
                         capture_output=True, check=True).stdout
    (src / "tests/safebox/pytest.ini").write_bytes(ini)
    original = (TREE / REL).read_text(encoding="utf-8")
    assert hashlib.sha256(original.encode()).hexdigest().startswith("333ecd0c")
    catalog: dict[str, str] = {}
    (WORK / "mutants" / "M000-BASELINE-original.py").write_text(original, encoding="utf-8")
    catalog["M000-BASELINE-original"] = "unmodified candidate bytes"
    for n, (desc, old, new) in enumerate(HAND if not os.environ.get("MUT_REGION") else [], 1):
        assert original.count(old) == 1, desc
        name = f"M{n:03d}-hand"
        (WORK / "mutants" / f"{name}.py").write_text(original.replace(old, new), encoding="utf-8")
        catalog[name] = desc
    tree = ast.parse(original)
    base_src = ast.unparse(tree)
    (WORK / "mutants" / "M100-BASELINE-unparsed.py").write_text(base_src + "\n", encoding="utf-8")
    catalog["M100-BASELINE-unparsed"] = "ast.unparse of the candidate (baseline for AST mutants)"
    seen: set[str] = set()
    k = 100
    for desc, idx, how in mw.sites(tree):
        line = int(desc.split()[0][1:])
        region = os.environ.get("MUT_REGION")
        if region:
            if not any(int(a) <= line <= int(b) for a, b in (r.split("-") for r in region.split(","))):
                continue
        elif not FIRST <= line <= LAST:
            continue
        mutated = ast.unparse(mw.apply(tree, idx, how))
        if mutated == base_src or mutated in seen:
            continue
        seen.add(mutated)
        compile(mutated, REL, "exec")
        k += 1
        name = f"M{k:03d}-ast"
        (WORK / "mutants" / f"{name}.py").write_text(mutated + "\n", encoding="utf-8")
        catalog[name] = desc
    (WORK / "inner.py").write_text(INNER, encoding="utf-8")
    command = [
        "docker", "run", "--rm", "--pull=never", "--name", "si3-review-mut-" + uuid.uuid4().hex[:10],
        "--platform", "linux/amd64", "--network", "none", "--read-only", "--user", "1000:1000",
        "--memory", "2g", "--cpus", "2", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "--tmpfs", "/tmp:rw,exec,mode=1777,size=536870912",
        "--tmpfs", "/vault-test:rw,noexec,mode=0700,uid=1000,gid=1000,size=16777216",
        "--mount", f"type=bind,source={src},target=/source,readonly",
        "--mount", f"type=bind,source={WORK / 'mutants'},target=/mutants,readonly",
        "--mount", f"type=bind,source={WORK},target=/control,readonly",
        "--workdir", "/tmp", "--env", "LC_ALL=C.UTF-8", "--env", "HOME=/tmp",
        "--entrypoint", "/opt/venv/bin/python", IMAGE, "-I", "-B", "/control/inner.py", *TESTS,
    ]
    done = subprocess.run(command, capture_output=True, check=False, timeout=3600)
    (WORK / "stdout.txt").write_bytes(done.stdout)
    (WORK / "stderr.txt").write_bytes(done.stderr)
    rows = []
    for line in done.stdout.decode("utf-8", "replace").splitlines():
        if line.startswith("MUT "):
            r = json.loads(line[4:])
            r["mutant"] = catalog.get(r["id"], "?")
            base = r["id"].startswith(("M000", "M100"))
            r["outcome"] = ("BASELINE_GREEN" if r["exit"] == 0 else "BASELINE_RED") if base else (
                "KILLED" if r["exit"] != 0 else "SURVIVED")
            rows.append(r)
            print(f"{r['outcome']:15s} {r['id']} {r['mutant'][:95]} :: {r['first_failure'][:110]}")
    counts: dict[str, int] = {}
    for r in rows:
        counts[r["outcome"]] = counts.get(r["outcome"], 0) + 1
    record = {"module": REL, "candidate_sha256": hashlib.sha256(original.encode()).hexdigest(),
              "image": IMAGE, "tests": TESTS, "container_exit": done.returncode,
              "counts": counts, "results": rows}
    out_path.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    print(counts, "container exit", done.returncode)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
