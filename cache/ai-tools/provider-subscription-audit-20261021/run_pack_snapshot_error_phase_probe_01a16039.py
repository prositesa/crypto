"""Reuse isolation controls for one new phase-specific package probe only."""
from pathlib import Path
here = Path(__file__).resolve().parent
text = (here / "run_pack_snapshot_api_probe_01a16039.py").read_bytes().decode()
text = text.replace("pack-snapshot-api-run0001", "pack-snapshot-error-phase-run0001")
text = text.replace("pack-snapshot-api-probe-01a16039.py", "pack-snapshot-error-phase-probe-01a16039.py")
text = text.replace("PACK_SNAPSHOT_API_PROOF", "PACK_SNAPSHOT_PHASE_PROOF")
exec(compile(text, __file__, "exec"))
