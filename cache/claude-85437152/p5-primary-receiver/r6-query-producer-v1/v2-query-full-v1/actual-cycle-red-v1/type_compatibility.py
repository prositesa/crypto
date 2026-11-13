"""Mypy-only structural compatibility proof; never imported or executed."""
from pathlib import Path
import hashlib
import json
import subprocess

evidence = Path(__file__).parent
context = evidence / "CYCLE_MYPY1_context"
probe = context / "scripts" / "_native_economic_venue_type_only.py"
assert not probe.exists()
text = '''from trader.adapters.paper.venue import PaperVenue
from trader.store.repos.paper import PaperRepository, _NativeEconomicVenue
from trader_domain.paper_ports import PaperSaved

def original_venue_satisfies_private_protocol(value: PaperVenue) -> _NativeEconomicVenue:
    return value

async def original_call_is_compatible(paper: PaperRepository, venue: PaperVenue) -> PaperSaved | None:
    return await paper.native_economic_operation(venue, "type-only", object())
'''
probe.write_text(text, encoding="utf-8")
source = context / "src/trader/store/repos/paper.py"
source_before = hashlib.sha256(source.read_bytes()).hexdigest()
assert source_before == "245c7f794ade7379125ba419288191044f9a2dfc3b554ed9b3c285cbecc70aed"
argv = ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe", "-I", "-B", "-m", "mypy", "--cache-dir", str(evidence / "mypy-cache"), str(probe.relative_to(context))]
start = {"argv": argv, "cwd": str(context), "source_sha256": source_before, "probe_sha256": hashlib.sha256(probe.read_bytes()).hexdigest(), "runtime": "MYPY_ONLY_NO_IMPORT_OR_EXECUTION"}
(evidence / "CYCLE_MYPY2_START.json").write_text(json.dumps(start, indent=2) + "\n", encoding="utf-8")
result = subprocess.run(argv, cwd=context, capture_output=True, check=False)
(evidence / "CYCLE_MYPY2.stdout.log").write_bytes(result.stdout)
(evidence / "CYCLE_MYPY2.stderr.log").write_bytes(result.stderr)
source_after = hashlib.sha256(source.read_bytes()).hexdigest()
receipt = {**start, "exit": result.returncode, "source_after": source_after, "identity_qualified": source_before == source_after and hashlib.sha256(probe.read_bytes()).hexdigest() == start["probe_sha256"], "compatibility": "actual PaperVenue -> private readonly VenueScope Protocol; actual original Store call", "architecture_runtime": "UNRUN_PENDING_ROOT_ACTUAL_FAILED_SCOPE"}
(evidence / "CYCLE_MYPY2_RESULT.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
print(result.stdout.decode("utf-8"))
print(result.stderr.decode("utf-8"))
print(json.dumps(receipt))
raise SystemExit(result.returncode or int(not receipt["identity_qualified"]))
