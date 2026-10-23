"""Prove the proposed filevault additions (appended, additive, to a COPY of
test_atomic_file_replace.py) on Linux x64 in the gate image: the three file-I/O modules PASS on
the candidate bytes, each addition FAILS on the surviving mutant it targets, and the unchanged
modules do NOT kill that mutant. Mutant bodies are the AST mutants of mut-linux-rest/mutants.
Usage: python -I prove_filevault_additions.py <out.json> M161 M227 ..."""
import hashlib
import json
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
CAND = HERE.parents[1]
WORK = HERE / "prove-filevault"
MUTS = HERE / "mut-linux-rest" / "mutants"
IMAGE = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
WT = "C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f"
REL = "src/trader_safebox/vault/filevault.py"
ATOMIC = "tests/safebox/vault/test_atomic_file_replace.py"
FILEIO = [ATOMIC, "tests/safebox/vault/test_file_vault_read.py",
          "tests/safebox/vault/test_held_index_auth.py"]
ADDITION = (HERE / "proposed" / "atomic_file_replace_addition.py.txt").read_text(encoding="utf-8")
FILTER = ("shape_checks_accept or close_failure_after or swapped_before_the_previous_link"
          " or first_replace_without or link_os_error or failed_fd_registration"
          " or old_primary_size_bounds or short_positive_writes")
IMPORT_AFTER = "from trader_safebox.vault.composition import open_index_file, seal_index_file\n"
IMPORT_LINE = "from trader_safebox.vault.fileformat import MAX_FILE_BYTES\n"
INNER = r'''import json, os, shutil, subprocess, sys
from pathlib import Path
cases = json.loads(Path("/control/cases.json").read_text())
for case in cases:
    root = Path("/tmp/source")
    if root.exists():
        shutil.rmtree(root)
    shutil.copytree("/source", root)
    for p in [root, *root.rglob("*")]:
        p.chmod(0o755 if p.is_dir() else 0o644)
    if case["variant"]:
        shutil.copyfile("/variants/" + case["variant"] + ".py", root / "src/trader_safebox/vault/filevault.py")
    if case["unchanged_tests"]:
        shutil.copyfile("/control/original_atomic.py", root / "tests/safebox/vault/test_atomic_file_replace.py")
    for p in Path("/vault-test").iterdir():
        shutil.rmtree(p) if p.is_dir() and not p.is_symlink() else p.unlink()
    shutil.rmtree("/tmp/basetemp", ignore_errors=True)
    env = dict(os.environ, PYTHONPATH=str(root / "src"), PYTHONDONTWRITEBYTECODE="1")
    done = subprocess.run(["/opt/venv/bin/python", "-m", "pytest", "-p", "no:cacheprovider", "-q", "--no-header",
                           "--basetemp=/tmp/basetemp", *case["args"]], cwd=root, env=env, capture_output=True,
                          timeout=900)
    out = done.stdout.decode("utf-8", "replace").splitlines()
    print("RES " + json.dumps({"id": case["id"], "exit": done.returncode,
          "failed": [l[:200] for l in out if l.startswith(("FAILED", "ERROR"))][:6],
          "tail": [l for l in out if l.strip()][-1:]}), flush=True)
'''


def main() -> int:
    out_path, wanted = Path(sys.argv[1]), sys.argv[2:]
    if WORK.exists():
        shutil.rmtree(WORK)
    src = WORK / "source"
    shutil.copytree(CAND / "tree", src, ignore=shutil.ignore_patterns("__pycache__"))
    ini = subprocess.run(["git", "-C", WT, "show", "31925f6e:tests/safebox/pytest.ini"],
                         capture_output=True, check=True).stdout
    (src / "tests/safebox/pytest.ini").write_bytes(ini)
    original_atomic = (src / ATOMIC).read_bytes()
    (WORK / "original_atomic.py").write_bytes(original_atomic)
    text = original_atomic.decode("utf-8")
    assert text.count(IMPORT_AFTER) == 1
    text = text.replace(IMPORT_AFTER, IMPORT_AFTER + IMPORT_LINE) + ADDITION
    (src / ATOMIC).write_bytes(text.encode("utf-8"))
    (WORK / "proposed_test_atomic_file_replace.py").write_bytes(text.encode("utf-8"))
    (WORK / "variants").mkdir()
    cases = [{"id": "candidate-fileio-with-addition", "variant": None, "unchanged_tests": False,
              "mutant": "none", "args": FILEIO}]
    for ident in wanted:
        source = MUTS / f"{ident}-ast.py"
        shutil.copyfile(source, WORK / "variants" / f"{ident}.py")
        diff = [line for line in __import__("difflib").unified_diff(
            (MUTS / "M100-BASELINE-unparsed.py").read_text(encoding="utf-8").splitlines(),
            source.read_text(encoding="utf-8").splitlines(), lineterm="", n=0)
            if line[:1] in "+-" and not line.startswith(("+++", "---"))]
        cases.append({"id": ident, "variant": ident, "unchanged_tests": False, "mutant": " | ".join(diff),
                      "args": [ATOMIC, "-k", FILTER]})
        cases.append({"id": ident + "-unchanged", "variant": ident, "unchanged_tests": True,
                      "mutant": " | ".join(diff) + " (unchanged file-I/O modules)", "args": FILEIO})
    (WORK / "cases.json").write_text(json.dumps(cases), encoding="utf-8")
    (WORK / "inner.py").write_text(INNER, encoding="utf-8")
    command = [
        "docker", "run", "--rm", "--pull=never", "--name", "si3-review-fv-" + uuid.uuid4().hex[:10],
        "--platform", "linux/amd64", "--network", "none", "--read-only", "--user", "1000:1000",
        "--memory", "2g", "--cpus", "2", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "--tmpfs", "/tmp:rw,exec,mode=1777,size=536870912",
        "--tmpfs", "/vault-test:rw,noexec,mode=0700,uid=1000,gid=1000,size=16777216",
        "--mount", f"type=bind,source={src},target=/source,readonly",
        "--mount", f"type=bind,source={WORK / 'variants'},target=/variants,readonly",
        "--mount", f"type=bind,source={WORK},target=/control,readonly",
        "--workdir", "/tmp", "--env", "LC_ALL=C.UTF-8", "--env", "HOME=/tmp",
        "--entrypoint", "/opt/venv/bin/python", IMAGE, "-I", "-B", "/control/inner.py",
    ]
    done = subprocess.run(command, capture_output=True, check=False, timeout=3600)
    rows = [json.loads(x[4:]) for x in done.stdout.decode("utf-8", "replace").splitlines()
            if x.startswith("RES ")]
    meta = {c["id"]: c["mutant"] for c in cases}
    for r in rows:
        r["mutant"] = meta.get(r["id"], "?")
        if r["id"].startswith("candidate"):
            r["outcome"] = "BASELINE_GREEN" if r["exit"] == 0 else "BASELINE_RED"
        elif r["id"].endswith("-unchanged"):
            r["outcome"] = "SURVIVES_UNCHANGED" if r["exit"] == 0 else "KILLED_BY_UNCHANGED"
        else:
            r["outcome"] = "KILLED_BY_PROPOSED_TEST" if r["exit"] != 0 else "NOT_KILLED"
    record = {"addition_sha256": hashlib.sha256(ADDITION.encode("utf-8")).hexdigest(),
              "proposed_file_sha256": hashlib.sha256((WORK / "proposed_test_atomic_file_replace.py").read_bytes()).hexdigest(),
              "candidate_filevault_sha256": hashlib.sha256((CAND / "tree" / REL).read_bytes()).hexdigest(),
              "image": IMAGE, "container_exit": done.returncode, "results": rows,
              "stderr_tail": done.stderr.decode("utf-8", "replace")[-800:]}
    out_path.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    for r in rows:
        print(f"{r['outcome']:24s} {r['id']:14s} {r['mutant'][:90]:90s} {r['tail']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
