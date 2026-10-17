"""MV1 mutation driver (multi-venue plan section 5.2, task MV1 mutations M1-1..M1-5): one mutation
at a time, the named tests in leg B of the Linux runner must go RED, then the file is restored and
its hash verified. A file left mutated by an interrupted run is restored first (the state file
names it). Adapted from .cache/mv-impl/MV0/mutate.py.

    C:/Python314/python.exe -I .cache/mv-impl/MV1/mutate.py [mutation-id ...]
"""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
WORK = Path(__file__).resolve().parent
STATE = WORK / "mutate-state.json"
BACKUPS = WORK / "backups"
GATE = ROOT / "scripts" / "linux_gate.py"
PYTHON = "C:/Python314/python.exe"

VENUE_T = "tests/unit/risk/test_venue_inputs.py"
INTENT_T = "tests/unit/risk/test_intent_schema.py"
STATIC_T = "tests/architecture/test_risk_static.py"
INPUTS = "src/trader_domain/risk_inputs.py"
INTENT = "src/trader_domain/risk_intent.py"
NL = chr(10)

MUTATIONS: list[dict[str, object]] = [
    {
        "id": "M1-1",
        "edit": "_distinct of the instruments by the bare symbol",
        "path": INPUTS,
        "old": '        _distinct((spec.key for spec in self.instruments), "an instrument")' + NL,
        "new": '        _distinct((spec.symbol for spec in self.instruments), "an instrument")' + NL,
        "tests": [VENUE_T, STATIC_T],
    },
    {
        "id": "M1-2",
        "edit": "covers() asked with the venue symbol",
        "path": INTENT,
        "old": "        return scope is not None and scope.covers(self.reference_symbol, family, side)"
        + NL,
        "new": "        return scope is not None and scope.covers(self.symbol, family, side)" + NL,
        "tests": [INTENT_T],
    },
    {
        "id": "M1-3",
        "edit": "the segment dropped from the intent id",
        "path": INTENT,
        "old": '        "venue": key.venue.value,' + NL,
        "new": "",
        "tests": [INTENT_T],
    },
    {
        "id": "M1-4",
        "edit": "a missing segment row raises KeyError instead of a refusal",
        "path": INPUTS,
        "old": (
            "        rule = _SEGMENT_RULES.get(self.venue)" + NL
            + "        if rule is None:" + NL
            + '            return ["the listing segment has no instrument rule"]' + NL
        ),
        "new": "        rule = _SEGMENT_RULES[self.venue]" + NL,
        "tests": [VENUE_T],
    },
    {
        "id": "M1-5",
        "edit": "accounts not distinct by venue",
        "path": INPUTS,
        "old": '        _distinct((account.venue_id for account in self.accounts), "an account venue")'
        + NL,
        "new": "",
        "tests": [VENUE_T],
    },
]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def recover() -> None:
    """Restore a file a previous run left mutated, or delete a file it created."""
    if not STATE.is_file():
        return
    state = json.loads(STATE.read_text(encoding="utf-8"))
    target = ROOT / state["path"]
    if state.get("created"):
        target.unlink(missing_ok=True)
    else:
        original = Path(state["backup"]).read_bytes()
        if sha256(original) != state["sha256"]:
            raise SystemExit("the backup does not match its recorded hash; restore by hand")
        target.write_bytes(original)
    STATE.unlink()
    print(f"recovered {state['path']}", flush=True)


def apply(mutation: dict[str, object]) -> tuple[Path, bytes | None]:
    path = str(mutation["path"])
    target = ROOT / path
    if "create" in mutation:
        if target.exists():
            raise SystemExit(f"{path} exists already")
        STATE.write_text(json.dumps({"path": path, "created": True}), encoding="utf-8")
        target.write_bytes(str(mutation["create"]).encode("utf-8"))
        return target, None
    original = target.read_bytes()
    if "between" in mutation:
        start, end = (str(part).encode("utf-8") for part in mutation["between"])  # type: ignore[attr-defined]
        first = original.index(start)
        mutation = {**mutation, "old": original[first : original.index(end, first)].decode("utf-8")}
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


def restore(target: Path, original: bytes | None) -> None:
    if original is None:
        target.unlink()
    else:
        target.write_bytes(original)
        if sha256(target.read_bytes()) != sha256(original):
            raise SystemExit(f"{target} could not be restored; the state file stays")
    STATE.unlink()


def run_tests(tests: list[str]) -> tuple[int, list[str], str]:
    command = [PYTHON, "-I", str(GATE), "pytest", "--leg", "B", "--label", "MV-MV1-mutation",
               "--", *tests]  # fmt: skip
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
    wanted = set(argv)
    lines: list[str] = []
    for mutation in MUTATIONS:
        if wanted and mutation["id"] not in wanted:
            continue
        target, original = apply(mutation)
        try:
            code, failing, output = run_tests([str(test) for test in mutation["tests"]])  # type: ignore[attr-defined]
        finally:
            restore(target, original)
        verdict = "KILLED" if code == 1 and failing else ("SURVIVED" if code == 0 else "INFRA")
        line = f"{mutation['id']} | {mutation['edit']} | {verdict} | exit {code} | " + "; ".join(
            failing
        )
        print(line, flush=True)
        lines.append(line)
        (WORK / f"mutation-{mutation['id']}.log").write_text(output, encoding="utf-8")
    with (WORK / "mutations.log").open("a", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
