"""Mutation driver of the MUT-MV fix round (findings MUT-MV-01..05 of the MV0/MV1 mutation review).

Multi-venue plan section 5.2: one mutation at a time; the named tests in leg B of the Linux runner
must go RED, then the file is restored and its hash verified. A file left mutated by an interrupted
run is restored first (the state file names it).

    C:/Python314/python.exe -I .cache/mv-impl/MUT-MV/mutate.py [mutation-id ...]

The mutant texts of B05, E09, E10, E22, G01, G02 and P02-P04 are the review's own
(.cache/review-MV/mut/tools/gen_batch.py); K01-K03 are new for the default-deny venue rule.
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
LABEL = "MV-MUTMV-mutation"

SCOPE_MV_T = "tests/unit/boundary/test_scope_mv_rule.py"
TRIPWIRES_T = "tests/architecture/test_tripwires.py"
STATIC_T = "tests/architecture/test_venue_static.py"
INPUTS_T = "tests/unit/risk/test_venue_inputs.py"
SEGMENTS_T = "tests/unit/domain/test_contract_segments.py"
SCOPE = "tests/architecture/rules/scope.py"
RESTMETER = "src/trader/marketdata/restmeter.py"
RI = "src/trader_domain/risk_inputs.py"
RV = "src/trader_domain/risk_verdict.py"
CF = "src/trader_domain/contract_family.py"

MUTATIONS: list[dict[str, object]] = [
    # --- MUT-MV-01: the venue rule denies by default ------------------------------------------
    {
        "id": "K01",
        "finding": "MUT-MV-01",
        "edit": "put the OKX write path trade/order on the OKX read list",
        "path": SCOPE,
        "old": '                "system/status", "account/balance", "account/positions", "account/config",\n',
        "new": '                "system/status", "account/balance", "account/positions", "account/config",\n'
        '                "trade/order",\n',
        "tests": [SCOPE_MV_T],
    },
    {
        "id": "K02",
        "finding": "MUT-MV-01",
        "edit": "drop the default-deny venue rule from the stream literal check",
        "path": SCOPE,
        "old": "        or venue_path_denied(text)\n",
        "new": "",
        "tests": [SCOPE_MV_T],
    },
    {
        "id": "K03",
        "finding": "MUT-MV-01",
        "edit": "planted: an OKX sub-account transfer path in a new file of trader.adapters.okx",
        "path": "src/trader/adapters/okx/transfer_mut.py",
        "create": (
            '"""Scratch file of the MUT-MV mutation K03 (deleted after the run)."""\n\n'
            'SUBACCOUNT_TRANSFER = "/api/v5/asset/subaccount/transfer"\n'
        ),
        "tests": [TRIPWIRES_T],
    },
    # --- MUT-MV-02: every spelling of a member is a member ------------------------------------
    {
        "id": "P02",
        "finding": "MUT-MV-02",
        "edit": "planted: an unguarded two-way branch by string compare in restmeter",
        "path": RESTMETER,
        "old": "class MeteredRest:\n",
        "new": 'def _host_by_value(venue: ContractVenue) -> str:\n    """Reviewer mutant P02."""\n'
        '    return HOST_FAPI if venue == "USD_M" else HOST_DAPI\n\n\nclass MeteredRest:\n',
        "tests": [STATIC_T],
    },
    {
        "id": "P03",
        "finding": "MUT-MV-02",
        "edit": "planted: an unguarded two-way branch through an alias of the enum",
        "path": RESTMETER,
        "old": "class MeteredRest:\n",
        "new": 'def _host_by_alias(venue: ContractVenue) -> str:\n    """Reviewer mutant P03."""\n'
        "    segment = ContractVenue\n"
        "    return HOST_FAPI if venue is segment.USD_M else HOST_DAPI\n\n\nclass MeteredRest:\n",
        "tests": [STATIC_T],
    },
    {
        "id": "P04",
        "finding": "MUT-MV-02",
        "edit": "planted: a match on a member's value",
        "path": RESTMETER,
        "old": "class MeteredRest:\n",
        "new": 'def _host_by_match(venue: ContractVenue) -> str:\n    """Reviewer mutant P04."""\n'
        '    match venue.value:\n        case "USD_M":\n            return HOST_FAPI\n'
        "        case _:\n            return HOST_DAPI\n\n\nclass MeteredRest:\n",
        "tests": [STATIC_T],
    },
    # --- MUT-MV-03: the venue identity of approvals and outcomes ------------------------------
    {
        "id": "G01",
        "finding": "MUT-MV-03",
        "edit": "ApprovedOrderIntent.venue_id is always BINANCE",
        "path": RV,
        "old": "        return venue_of(self.venue)\n",
        "new": "        return VenueId.BINANCE\n",
        "tests": [INPUTS_T],
    },
    {
        "id": "G02",
        "finding": "MUT-MV-03",
        "edit": "ApprovedOrderIntent.key names USD-M",
        "path": RV,
        "old": (
            '        """The instrument the approved entry trades: its listing segment and symbol."""\n'
            "        return InstrumentKey(self.venue, self.symbol)\n"
        ),
        "new": (
            '        """The instrument the approved entry trades: its listing segment and symbol."""\n'
            "        return InstrumentKey(ContractVenue.USD_M, self.symbol)\n"
        ),
        "tests": [INPUTS_T],
    },
    {
        "id": "E22",
        "finding": "MUT-MV-03",
        "edit": "TradeOutcome.key names USD-M for every trade",
        "path": RI,
        "old": '        """The instrument the trade was on."""\n'
        "        return InstrumentKey(self.venue, self.symbol)\n",
        "new": '        """The instrument the trade was on."""\n'
        "        return InstrumentKey(ContractVenue.USD_M, self.symbol)\n",
        "tests": [INPUTS_T],
    },
    # --- MUT-MV-04: the trade_ref filters of trade_segments -----------------------------------
    {
        "id": "E09",
        "finding": "MUT-MV-04",
        "edit": "trade_segments counts every reservation (any trade)",
        "path": RI,
        "old": "            item.venue for item in self.reservations if item.trade_ref == trade_ref\n",
        "new": "            item.venue for item in self.reservations\n",
        "tests": [INPUTS_T],
    },
    {
        "id": "E10",
        "finding": "MUT-MV-04",
        "edit": "trade_segments counts every position (any trade)",
        "path": RI,
        "old": "            found.update(item.venue for item in account.positions if item.trade_ref == trade_ref)\n",
        "new": "            found.update(item.venue for item in account.positions)\n",
        "tests": [INPUTS_T],
    },
    # --- MUT-MV-05: the exactness of the OKX notional -----------------------------------------
    {
        "id": "B05",
        "finding": "MUT-MV-05",
        "edit": "OKX notional product in the 2-number context (rounds 3x40 digits)",
        "path": CF,
        "old": "            return _TRIPLE_ARITHMETIC.multiply(coins, price)\n",
        "new": "            return _ARITHMETIC.multiply(coins, price)\n",
        "tests": [SEGMENTS_T],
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
    command = [PYTHON, "-I", str(GATE), "pytest", "--leg", "B", "--label", LABEL, "--", *tests]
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
        line = (
            f"{mutation['id']} | {mutation['finding']} | {mutation['edit']} | {verdict} | "
            f"exit {code} | " + "; ".join(failing)
        )
        print(line, flush=True)
        lines.append(line)
        (WORK / f"mutation-{mutation['id']}.log").write_text(output, encoding="utf-8")
    with (WORK / "mutations.log").open("a", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
