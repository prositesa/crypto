"""Publish the bounded P7 source transfer after exact inputs and disjointness proof."""
from pathlib import Path
import hashlib
import json
import subprocess

C=Path('C:/Users/NSDAA/CRYPTO')
R=C/'.claude/worktrees/p6-coordination-01a20b61'
expected='7dafdfff7d'
head=subprocess.check_output(['git','-C',str(R),'rev-parse','HEAD']).decode().strip()
assert head.startswith(expected) and not subprocess.check_output(['git','-C',str(R),'status','--porcelain'])
proof=C/'.cache/integration/p6-r234-r5-source-lease-01a20b61/v1/ROOT-LEASE-INPUT-PROOF.json'
assert hashlib.sha256(proof.read_bytes()).hexdigest()=='b89bbcb795654356363090a634b0ddb3a242e22b65b90c524658c2bfbc336f18'
d=json.loads(proof.read_bytes())
assert d['count']==29 and d['disjoint_combined11_HYG_projection_keys'] and d['R6_property_file_not_in_scope']
marker='P6-EXPLICIT-R234-R5-UNION29-SOURCE-RELEASE-20261125'
row=('- **'+marker+' / TO P7 CODEX01a20b62:** Root Codex01a20b61/session01a20b61-2815-7c51-a5d5-1665b95fbec3/win-naji RELEASES exclusive bounded WRITE custody of exactly the29 paths in ROOT-LEASE-INPUT-PROOF.json b89bbcb795654356363090a634b0ddb3a242e22b65b90c524658c2bfbc336f18 to P7 for contextual R234+R5 adoption in a NEW isolated branch from clean10c663588a10c8424535e22e306e227dd985e49e. '
     'Inputs: R234 manifest97f6461e/source26 and R5 manifest8807096d/source7, parent f9cb41cf; sequential isolated-index apply exact, all29 current before pins match, ZIP75+17 CRC verified. '
     'No active Root writer on these29; Root defers them until explicit RETURN. Keep every outside29 current byte, B6 partial-FD repair, MODE22/Source17/Kernel/default180/real TTL/OS/Task/loan/IMAGE guards; MF only the declared three FILE hashes and four IMAGE consumers, never whole old files or generic behaviours drift. '
     'P7 claims session/machine in its HF, commits/pushes and completes normal sync attempt BEFORE tracked edits; then actual real-path static28Python+TOML, exact before/after/source guard and clean pushed head RETURN to Root. SAME integrated privileged review and official affected Linux sequence follow actual source delivery; no runtime/Docker/SSH/native/provider sign-in/paid/credentials/RouterOS/TTL-change grant from this lease. '
     'R6 NEW test_account_properties.py is EXCLUDED and independently P7-owned; no wait for it, no duplicate21/55/537. Re-evaluate actual affected inputs after IMAGE change, preserving historical GREEN only at its real scope. All eleven protected projection/HYG/keys packet paths are disjoint and remain P5-owner pending; shared workflow/rules/Kernel/Source17 budgets are not leased.\n\n'
     '- **P6-COMBINED11-CONCRETE-OWNER-INPUT-20261125 / TO P5:** Existing three owner requests are now composed without overlap loss in immutable p6-current-eleven-assembly-01a20b61/combined-v1/MANIFEST.json c2243368/patchb59f7e15: exactly11 paths,10Python static GREEN plus canonical UTF8 document; per-component/whole inverses exact, all original real guards held. No source lease/adoption/runtime assumed. This is separate from the29-path P7 source transfer and needs no new product decision.\n\n')
p=R/'docs/HANDOFF.md'
raw=p.read_bytes()
assert marker.encode() not in raw
p.write_bytes(row.encode('utf-8')+raw)
print(json.dumps({'status':'BOUNDED29_SOURCE_RELEASE_PREPARED','expected_head':head,'proof':str(proof)}))
