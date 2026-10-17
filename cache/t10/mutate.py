"""Scratch mutation runner for task T10 (not part of the product; lives under .cache).

For each mutation: back up the file, apply ONE textual replacement (it must occur exactly once), run
the tests, record the failing test ids, restore the file from the backup bytes in a finally block.
At the end every touched file is compared byte for byte with its original.
"""

import hashlib
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
PYTHON = str(ROOT / ".venv" / "Scripts" / "python.exe")
MD = "src/trader/marketdata"
HUB_TESTS = ["tests/unit/marketdata"]


@dataclass
class Mutation:
    key: str
    description: str
    file: str
    old: str | list[str]
    new: str | list[str]
    tests: list[str]


def load(path: str) -> list[Mutation]:
    namespace: dict[str, object] = {"Mutation": Mutation, "MD": MD, "HUB_TESTS": HUB_TESTS}
    exec(Path(path).read_text(encoding="utf-8"), namespace)  # noqa: S102 - scratch tool
    mutations = namespace["MUTATIONS"]
    assert isinstance(mutations, list)
    return mutations


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_one(mutation: Mutation) -> tuple[str, list[str]]:
    path = ROOT / mutation.file
    original = path.read_bytes()
    text = original.decode("utf-8")
    olds = [mutation.old] if isinstance(mutation.old, str) else list(mutation.old)
    news = [mutation.new] if isinstance(mutation.new, str) else list(mutation.new)
    for old in olds:
        count = text.count(old)
        if count != 1:
            return f"SKIPPED (old text occurs {count} times)", []
    mutated = text
    for old, new in zip(olds, news, strict=True):
        mutated = mutated.replace(old, new)
    environment = {key: value for key, value in os.environ.items() if key != "PYTHONUTF8"}
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    try:
        path.write_bytes(mutated.encode("utf-8"))
        process = subprocess.run(
            [PYTHON, "-m", "pytest", *mutation.tests, "-q", "-p", "no:cacheprovider", "--no-header",
             "-rf", "--maxfail=3"],
            cwd=ROOT,
            env=environment,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return "KILLED", ["(the tests hung and were stopped after 120 s)"]
    finally:
        path.write_bytes(original)
    failed = [
        line[len("FAILED ") :].split(" - ")[0].strip()
        for line in process.stdout.splitlines()
        if line.startswith("FAILED ")
    ]
    errors = [
        line[len("ERROR ") :].split(" - ")[0].strip()
        for line in process.stdout.splitlines()
        if line.startswith("ERROR ")
    ]
    if failed or errors:
        return "KILLED", failed + errors
    return "SURVIVED", []


def main(spec: str, only: str | None) -> int:
    mutations = load(spec)
    files = sorted({mutation.file for mutation in mutations})
    before = {name: digest(ROOT / name) for name in files}
    survivors = 0
    try:
        for mutation in mutations:
            if only and only not in mutation.key:
                continue
            status, failing = run_one(mutation)
            if status != "KILLED":
                survivors += 1
            shown = failing[0] if failing else ""
            print(f"{mutation.key} | {status} | {mutation.description} | {shown}", flush=True)
            for extra in failing[1:3]:
                print(f"      also: {extra}", flush=True)
    finally:
        after = {name: digest(ROOT / name) for name in files}
        restored = before == after
        if restored:
            print("all touched files are byte-identical to their originals")
        else:
            print("!!! FILES NOT RESTORED:", [name for name in files if before[name] != after[name]])
    if not restored:
        return 2
    return 1 if survivors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None))
