"""Run one probe on the original source and on one mutant overlay; print both outcomes."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mutants  # noqa: E402

WT = Path(r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_727bfb2f-74e-3")
PY = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe"
SRC = WT / "src" / "trader_domain"
ROOT = Path(os.environ["TEMP"]) / "m5r" / "probe"


def run(pythonpath: str, probe: str) -> str:
    env = dict(os.environ, PYTHONPATH=pythonpath, PYTHONDONTWRITEBYTECODE="1")
    done = subprocess.run([PY, str(HERE / "probes.py"), probe], cwd=WT, env=env,
                          capture_output=True, text=True)
    err = done.stderr.strip().splitlines()
    return (done.stdout.strip() or (err[-1] if err else "<no output>"))[:600]


def main() -> None:
    mid, probe = sys.argv[1], sys.argv[2]
    m = next(x for x in mutants.NAMED + mutants.OWN + mutants.ROUND2 if x["id"] == mid)
    text = (SRC / m["file"]).read_text(encoding="utf-8")
    assert text.count(m["old"]) == 1
    overlay = ROOT / "ov"
    if overlay.exists():
        shutil.rmtree(overlay)
    shutil.copytree(SRC, overlay / "trader_domain", ignore=shutil.ignore_patterns("__pycache__"))
    (overlay / "trader_domain" / m["file"]).write_text(
        text.replace(m["old"], m["new"], 1), encoding="utf-8", newline="\n"
    )
    print("ORIGINAL", run(str(WT / "src"), probe))
    print("MUTANT  ", run(f"{overlay};{WT / 'src'}", probe))
    shutil.rmtree(overlay, ignore_errors=True)


if __name__ == "__main__":
    main()
