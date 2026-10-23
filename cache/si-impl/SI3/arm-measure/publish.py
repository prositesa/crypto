"""SB-ARM: copy the finished measurement into the owned cache folder and hash every file.

Source: this scratch folder (scripts, pins, raw run outputs, analysis, report).
Target: C:/Users/NSDAA/CRYPTO/.cache/si-impl/SI3/arm-measure/ (cache only; git-ignored), with the
same layout as the scratch folder, so analyze.py and make_report.py re-run there unchanged.
The trees themselves are not copied (they are reproducible: three are git commits, red981 is the
closed runtime-source, work is pinned file by file in pins-work.json).
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
TARGET = Path("C:/Users/NSDAA/CRYPTO/.cache/si-impl/SI3/arm-measure")
SCRIPTS = (
    "build_trees.py",
    "inner_x64.py",
    "inner_x64_v2.py",
    "run_x64.py",
    "run_x64_v2.py",
    "analyze.py",
    "ratio_from_red_evidence.py",
    "make_report.py",
    "publish.py",
    "currency_check.py",
    "compare_work_head.py",
    "currency_addendum.py",
)
FILES = (
    "ratio-from-red-evidence.json",
    "run-01.head.txt",
    "run-01.console.txt",
    "run-02.head.txt",
    "run-02.console.txt",
    "analysis-run-01.json",
    "analysis-run-02.json",
    "official-cross-check.json",
    "official.console.txt",
    "official.head.txt",
    "official.status-count.txt",
    "decision.json",
    "report.json",
    "currency-check.json",
    "compare-work-head.json",
    "live-windows.head.txt",
    "live-windows.pins.txt",
    "live-windows.console.txt",
    "official2.head.txt",
    "official2.status-count.txt",
    "official2.docker-before.txt",
    "official2.console.txt",
    "currency-addendum.json",
)
RUN_DIRS = ("smoke-01", "run-01", "run-02", "official-run", "official2-run")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    TARGET.mkdir(parents=True, exist_ok=True)
    for name in (*SCRIPTS, *FILES):
        source = HERE / name
        if source.is_file():
            shutil.copyfile(source, TARGET / name)
    (TARGET / "trees").mkdir(exist_ok=True)
    for pins in sorted((HERE / "trees").glob("*.json")):
        shutil.copyfile(pins, TARGET / "trees" / pins.name)
    for run in RUN_DIRS:
        if (HERE / run).is_dir():
            if (TARGET / run).exists():
                shutil.rmtree(TARGET / run)
            shutil.copytree(HERE / run, TARGET / run)
    manifest = {
        path.relative_to(TARGET).as_posix(): sha(path)
        for path in sorted(TARGET.rglob("*"))
        if path.is_file() and path.name != "MANIFEST.sha256.json"
    }
    for relative, digest in manifest.items():
        if (HERE / relative).is_file():
            assert sha(HERE / relative) == digest, relative
    (TARGET / "MANIFEST.sha256.json").write_text(
        json.dumps(manifest, indent=1) + "\n", encoding="utf-8"
    )
    print(f"{len(manifest)} files; MANIFEST {sha(TARGET / 'MANIFEST.sha256.json')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
