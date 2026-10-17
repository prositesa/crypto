"""MV0 mutation driver (multi-venue plan section 5.2): one mutation at a time, the named tests in
leg B of the Linux runner must go RED, then the file is restored and its hash verified. A file left
mutated by an interrupted run is restored first (the state file names it).

    C:/Python314/python.exe -I .cache/mv-impl/MV0/mutate.py [mutation-id ...]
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

GUARDS = "tests/unit/venues/test_segment_guards.py"
STATIC = "tests/architecture/test_venue_static.py"
VENUES_T = "tests/unit/domain/test_venues.py"
SEGMENTS_T = "tests/unit/domain/test_contract_segments.py"
SCOPE_MV_T = "tests/unit/boundary/test_scope_mv_rule.py"
CONTRACTS_T = "tests/architecture/test_import_contracts.py"
CONTRACTS_MV_T = "tests/architecture/test_import_contracts_mv.py"

MUTATIONS: list[dict[str, object]] = [
    {
        "id": "M0-1",
        "edit": "drop the guard at market_endpoints.py _host_of (K1 line 253)",
        "path": "src/trader/adapters/binance/market_endpoints.py",
        "old": "    require_binance_segment(venue)  # a Bybit or OKX segment never reaches the COIN-M arm\n",
        "new": "",
        "tests": [GUARDS, STATIC],
    },
    {
        "id": "M0-2",
        "edit": "venue_of(OKX_SWAP) = BINANCE",
        "path": "src/trader_domain/venues.py",
        "old": "        ContractVenue.OKX_SWAP: VenueId.OKX,\n",
        "new": "        ContractVenue.OKX_SWAP: VenueId.BINANCE,\n",
        "tests": [VENUES_T, STATIC],
    },
    {
        "id": "M0-3",
        "edit": "the notional ignores contract_value (OKX priced like a base quantity)",
        "path": "src/trader_domain/contract_family.py",
        "old": (
            "            coins = _ARITHMETIC.multiply(qty, self.contract_value)\n"
            "            return _TRIPLE_ARITHMETIC.multiply(coins, price)\n"
        ),
        "new": "            return _ARITHMETIC.multiply(price, qty)\n",
        "tests": [SEGMENTS_T],
    },
    {
        "id": "M0-4",
        "edit": "USD_M accepts a contract_value",
        "path": "src/trader_domain/contract_family.py",
        "old": '        ("contract value", sizes.contract_value, record.contract_value),\n',
        "new": (
            '        ("contract value", sizes.contract_value,\n'
            "         None if record.venue is ContractVenue.USD_M else record.contract_value),\n"
        ),
        "tests": [SEGMENTS_T],
    },
    {
        "id": "M0-5",
        "edit": "drop bybit from _PROVIDER_HOST",
        "path": "tests/architecture/rules/scope.py",
        "old": '    r"|bybit|bytick|okx)',
        "new": '    r"|bytick|okx)',
        "tests": [SCOPE_MV_T],
    },
    {
        "id": "M0-6",
        "edit": "drop the OKX trade/order path from the write regex",
        "path": "tests/architecture/rules/scope.py",
        "old": '    r"|\\bapi/v5/(?:trade/(?:order|batch-orders|',
        "new": '    r"|\\bapi/v5/(?:trade/(?:batch-orders|',
        "tests": [SCOPE_MV_T],
    },
    {
        "id": "M0-7",
        "edit": "delete the contract AR-MV-INDEP from pyproject.toml",
        "path": "pyproject.toml",
        # the whole block, from its header to the end marker (kept)
        "between": (
            '[[tool.importlinter.contracts]]\nid = "AR-MV-INDEP"\n',
            "# END IMPORT-LINTER CONTRACTS",
        ),
        "new": "",
        "tests": [CONTRACTS_T, CONTRACTS_MV_T],
    },
    {
        "id": "M0-8",
        "edit": "an unguarded new binary branch in a scratch file of src",
        "path": "src/trader/marketdata/scratch_mv0.py",
        "create": (
            '"""Scratch file of the MV0 mutation M0-8 (deleted after the run)."""\n\n'
            "from trader_domain.contract_family import ContractVenue\n\n\n"
            "def host(venue: ContractVenue) -> str:\n"
            '    """A new two-way branch without the guard."""\n'
            '    return "fapi" if venue is ContractVenue.USD_M else "dapi"\n'
        ),
        "tests": [STATIC],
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
    command = [PYTHON, "-I", str(GATE), "pytest", "--leg", "B", "--label", "MV-MV0-mutation",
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
