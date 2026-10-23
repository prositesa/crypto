"""Prove the proposed held test on Linux x64: PASS on candidate filevault.py 333ecd0c, FAIL on
mutant H3 (ordinary after-open failure returns fd None). The test is appended (additive) to a
COPY of test_held_index_auth.py; the candidate tree is never written.
Usage: python -I prove_held_linux.py <out.json>"""
import hashlib
import json
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
CAND = HERE.parents[1]
WORK = HERE / "prove-held"
IMAGE = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
WT = "C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f"
ADDITION = '''

def test_after_open_ordinary_failure_is_storage_and_returns_the_owned_fd(
    held: Held, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Reviewer addition: the ordinary (non-OSError) branch after open keeps the fd contract."""

    def fail(_fd: int, _count: int) -> bytes:
        raise RuntimeError("public synthetic ordinary read failure")

    monkeypatch.setattr(reader, "_read", fail)
    actual, opened, fd = held.open()
    assert actual == "STORAGE"
    assert opened is None
    assert fd is not None
    assert held.owned == [fd]
    assert_open(fd)
'''
OLD = '        return "STORAGE", None, fd'
NEW = '        return "STORAGE", None, None'
INNER = r'''import json, os, shutil, subprocess, sys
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
'''


def main() -> int:
    if WORK.exists():
        shutil.rmtree(WORK)
    src = WORK / "source"
    shutil.copytree(CAND / "tree", src)
    ini = subprocess.run(["git", "-C", WT, "show", "31925f6e:tests/safebox/pytest.ini"],
                         capture_output=True, check=True).stdout
    (src / "tests/safebox/pytest.ini").write_bytes(ini)
    test = src / "tests/safebox/vault/test_held_index_auth.py"
    test.write_text(test.read_text(encoding="utf-8") + ADDITION, encoding="utf-8")
    original = (CAND / "tree/src/trader_safebox/vault/filevault.py").read_text(encoding="utf-8")
    assert original.count(OLD) == 1
    (WORK / "variants").mkdir()
    (WORK / "variants/candidate.py").write_text(original, encoding="utf-8")
    (WORK / "variants/mutant-H3.py").write_text(original.replace(OLD, NEW), encoding="utf-8")
    (WORK / "inner.py").write_text(INNER, encoding="utf-8")
    command = [
        "docker", "run", "--rm", "--pull=never", "--name", "si3-review-held-" + uuid.uuid4().hex[:10],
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
    done = subprocess.run(command, capture_output=True, check=False, timeout=1200)
    rows = [json.loads(x[4:]) for x in done.stdout.decode("utf-8", "replace").splitlines() if x.startswith("RES ")]
    record = {"addition_sha256": hashlib.sha256(ADDITION.encode()).hexdigest(), "image": IMAGE,
              "container_exit": done.returncode, "results": rows,
              "stderr_tail": done.stderr.decode("utf-8", "replace")[-500:]}
    Path(sys.argv[1]).write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(record, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
