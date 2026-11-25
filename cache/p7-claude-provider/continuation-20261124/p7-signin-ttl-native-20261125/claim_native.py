import json
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
area = Path(__file__).resolve().parent
proof = json.loads((area / 'APPLICABILITY_PARENT.json').read_bytes())
assert proof['all73_actual_Git_bytes_mode_blob_verified']
marker = b'P7 ORIGINAL REAL900S TTL NATIVE RESERVED'
entry = b'- **P7 ORIGINAL REAL900S TTL NATIVE RESERVED, 2026-11-25 / Root Codex01a20b62 / win-naji:** ONE P7 native job is reserved exclusively on test2, label DIAG-P7-SIGNIN-TTL-7376895-TEST2-20261125, clean detached73768959738008a3ae79e310128c6d67f3198fbf. Original closed brain-b6-signin-ttl runs through the existing receipt CLI diagnostic=True, never qualifying. Read-only applicability576e0688/ZIPc6800b97 and Root parent1071170e verify all73 current source bytes/modes/blobs:72 held from original CBB99, sole portal helper changed and covered by SAME915/41584/d237; actual signin AST/wheel13/real900s validators held. Existing x86251/99 retain their original mechanism scope; no duplicate x86 run or whole-current qualification. Live original source/wheel/profile/test2/ownership/deadline/cleanup gates still decide execution; any refusal/uncertainty is preserved. Budgets TTL900/idle600/default180/Root1200/host1500/TERM5 unchanged. Before public load2.09/2.24/2.23 with MemAvailable13946240KiB is captured at the actual read, no peak/timing claim. No other P7 native job, no held P6 test effects, provider/credential/LIVE/RouterOS action or phase credit. Source2 is already ordinarily joined by P6 at33136 with scoped review915 and staticB32/A2; HYG owner/current whole B+A/native wholephase/finaltrain/release/deploy remain OPEN.\n\n'
roots = [root, Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO/.cache/p7-continuation-20261124')]
for repo in roots:
    path = repo / 'docs/HANDOFF.md'
    raw = path.read_bytes()
    assert marker not in raw
    path.write_bytes(entry + raw)
print('Reserved exactly one official native case on test2; existing HANDOFF bytes held.')
