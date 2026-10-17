"""Phase 4 mutation driver (plan section 3): back up, replace exact text, run the named tests in
leg B of the Linux runner, restore and verify the hash. A file left mutated by a power cut is
restored at the start of every run (the state file names it).

    C:/Python314/python.exe -I .cache/p4-impl/mutate.py <task> [mutation-id ...]

The mutation tables live in .cache/p4-impl/<task>/mutations.json:
    [{"id": "...", "edit": "...", "path": "...", "old": "...", "new": "...", "tests": ["..."]}]
"""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / ".cache" / "p4-impl"
STATE = WORK / "mutate-state.json"
BACKUPS = WORK / "backups"
GATE = ROOT / "scripts" / "linux_gate.py"
PYTHON = "C:/Python314/python.exe"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def recover() -> None:
    """Restore a file a previous run left mutated."""
    if not STATE.is_file():
        return
    state = json.loads(STATE.read_text(encoding="utf-8"))
    target = ROOT / state["path"]
    backup = Path(state["backup"])
    original = backup.read_bytes()
    if sha256(original) != state["sha256"]:
        raise SystemExit(f"backup {backup} does not match its recorded hash; restore by hand")
    if state.get("created"):
        target.unlink(missing_ok=True)
    else:
        target.write_bytes(original)
        if sha256(target.read_bytes()) != state["sha256"]:
            raise SystemExit(f"{target} could not be restored")
    STATE.unlink()
    print(f"recovered {state['path']} from an interrupted run", flush=True)


def apply(mutation: dict[str, object]) -> tuple[Path, bytes]:
    path = str(mutation["path"])
    target = ROOT / path
    original = target.read_bytes()
    old = str(mutation["old"]).encode("utf-8")
    new = str(mutation["new"]).encode("utf-8")
    if original.count(old) != 1:
        raise SystemExit(f"{mutation['id']}: the old text occurs {original.count(old)} times")
    BACKUPS.mkdir(parents=True, exist_ok=True)
    backup = BACKUPS / f"{mutation['id']}.bak"
    backup.write_bytes(original)
    STATE.write_text(
        json.dumps({"path": path, "backup": str(backup), "sha256": sha256(original)}),
        encoding="utf-8",
    )
    target.write_bytes(original.replace(old, new))
    return target, original


def restore(target: Path, original: bytes) -> None:
    target.write_bytes(original)
    if sha256(target.read_bytes()) != sha256(original):
        raise SystemExit(f"{target} could not be restored; the state file stays")
    STATE.unlink()


def run_tests(label: str, tests: list[str]) -> tuple[int, list[str], str]:
    command = [PYTHON, "-I", str(GATE), "pytest", "--leg", "B", "--label", label, "--", *tests]
    done = subprocess.run(
        command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=False
    )
    output = done.stdout + done.stderr
    failing = [
        line.strip()[2:]
        for line in output.splitlines()
        if line.strip().startswith(("- failed: ", "- error: ", "- collect: "))
    ]
    return done.returncode, failing, output


def main(argv: list[str]) -> int:
    recover()
    task = argv[0]
    wanted = set(argv[1:])
    table = json.loads((WORK / task / "mutations.json").read_text(encoding="utf-8"))
    log_lines: list[str] = []
    for mutation in table:
        if wanted and mutation["id"] not in wanted:
            continue
        target, original = apply(mutation)
        try:
            code, failing, output = run_tests(f"P4-{task}-mutation", list(mutation["tests"]))
        finally:
            restore(target, original)
        verdict = "KILLED" if code == 1 and failing else ("SURVIVED" if code == 0 else "INFRA")
        line = f"{mutation['id']} | {mutation['edit']} | {verdict} | exit {code} | " + "; ".join(
            failing
        )
        print(line, flush=True)
        log_lines.append(line)
        (WORK / task / f"mutation-{mutation['id']}.log").write_text(output, encoding="utf-8")
    with (WORK / task / "mutations.log").open("a", encoding="utf-8") as handle:
        handle.write("\n".join(log_lines) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
