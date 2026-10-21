"""Source-only static validation; shadow files avoid a copied project tree."""

import argparse
import ast
import hashlib
import json
from pathlib import Path
import subprocess


ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = Path(__file__).resolve().parent
NAMES = (
    "src/trader/risk/paper_config.py",
    "src/trader/risk/memory_store.py",
    "src/trader/admin/ctl/virtual_account.py",
)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="static-v3")
    args = parser.parse_args()
    if Path(args.out).name != args.out:
        raise ValueError("one new cache-only output folder required")
    OUT = HERE / args.out
    if OUT.exists():
        raise ValueError("preserve each static invocation")
    OUT.mkdir()
    originals = {name: sha((ROOT / name).read_bytes()) for name in NAMES}
    rows = []
    for index, name in enumerate(NAMES):
        candidate = HERE / "candidates-v3" / name
        for step, options in (
            ("imports", ["check", "--fix", "--select", "I001"]),
            ("format", ["format"]),
            ("check", ["check", "--no-cache", "--output-format", "json"]),
            ("format-check", ["format", "--check"]),
        ):
            command = [str(ROOT / ".venv/Scripts/ruff.exe"), *options,
                       "--config", str(ROOT / "pyproject.toml"),
                       "--stdin-filename", str(ROOT / name), "-"]
            done = subprocess.run(command, input=candidate.read_bytes(), cwd=ROOT,
                                  capture_output=True, check=False)
            (OUT / f"{index}-{step}.stdout").write_bytes(done.stdout)
            (OUT / f"{index}-{step}.stderr").write_bytes(done.stderr)
            if step in {"imports", "format"}:
                if done.returncode != 0 or not done.stdout:
                    raise RuntimeError(done.stderr.decode())
                candidate.write_bytes(done.stdout)
            rows.append({"file": name, "step": step, "exit": done.returncode,
                         "stdout_sha256": sha(done.stdout), "stderr_sha256": sha(done.stderr),
                         "diagnostics": json.loads(done.stdout) if step == "check" else None})
        ast.parse(candidate.read_bytes())
    command = [str(ROOT / ".venv/Scripts/python.exe"), "-I", "-B", "-m", "mypy",
               "--strict", "--follow-imports=silent", "--cache-dir=" + str(OUT / "mypy-cache")]
    for name in NAMES:
        command.extend(["--shadow-file", str(ROOT / name), str(HERE / "candidates-v3" / name)])
    command.extend(str(ROOT / name) for name in NAMES)
    done = subprocess.run(command, cwd=ROOT, capture_output=True, check=False, timeout=600)
    (OUT / "mypy.stdout").write_bytes(done.stdout)
    (OUT / "mypy.stderr").write_bytes(done.stderr)
    rows.append({"step": "strict-mypy-three-shadow-files", "exit": done.returncode, "command": command,
                 "stdout": done.stdout.decode(), "stderr": done.stderr.decode()})
    after = {name: sha((ROOT / name).read_bytes()) for name in NAMES}
    assert originals == after
    result = {"status": "CACHE ONLY UNADOPTED SOURCE STATICS", "product_imports": False,
              "tests_or_runtime": False, "tracked_writes": False, "actual_three_unchanged": originals == after,
              "actual_preimages": originals,
              "candidates": {name: sha((HERE / "candidates-v3" / name).read_bytes()) for name in NAMES},
              "checks": rows, "all_final_statics_pass": all(row["exit"] == 0 for row in rows)}
    (OUT / "receipt.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result))


if __name__ == "__main__":
    main()

