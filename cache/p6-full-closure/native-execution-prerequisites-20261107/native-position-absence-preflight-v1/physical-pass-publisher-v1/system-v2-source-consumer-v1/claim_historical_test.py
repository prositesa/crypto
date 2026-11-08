from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q = Path(__file__).parent
HF = W / 'docs/HANDOFF.md'
raw = HF.read_bytes()
(Q / 'HIST_TEST_CLAIM_HANDOFF_BEFORE.bin').write_bytes(raw)
text = raw.decode('utf-8')
state = ('SOURCE_WIP: same product7f/adbe/schema11 +physicaltest799/d916 unchanged; actual NONE1+schema11+fault2=14 distinct boundedPASS retained, not wholeSource. '
         'ONE UID ENTRY integratedbatch CLOSED0_SOURCE c1/b85 after exact OPEN2 fixes; report3f98cf6a +independent wholemodule/test inversef89e76d3; currentPGstatic171/CLEAN, ALL31nativeUNRUN/actor/readdeadline/preplanrefresh/ADD debtsOPEN. '
         'Root Gapctor36a boundedsource review CLOSED0_SOURCE358aff3a, originalparent/moduleinverse exact; native remedy Rootowned. '
         'CLAIM BEFORECODE: Root RELEASE exact historical TESTONLY proposal0da872 on SAME156. APPEND ONLY test_actual_source_close_adopts_system_fills_from_two_physical_full_intervals_once in existing tests/unit/service/test_native_system_query_receiver.py +neededimports; oldwholeprefix/bodies/product exact. '
         'Genuine original history/Source/Desk SYSTEM/TX2-lost observation; actual partial nonflat financialFULL then same-system finalflat currentFULL, old+new fill identities/money once. Original30s/custody/guards, no product/API/cache/codec/permission change/no predetermined refusal. '
         'NEXT author newwhole case after claimedcommit+normalSync, freeze/inverse/statics/currentPG then Rootbatchreview/native dispatch only. Historical controlUNWRITTEN/UNRUN; historical producer/default/currentaffectedunion/STREAMbootUnknown/fullgates/merge/release/phase5+6OPEN. NormalSync43486LOCK_HELD retained/nooverride; nextnormalSync afterclaim.')
prefixes = [
    'SOURCE SYSTEM V2 CONSUMER CURRENT / recon_takeover / Root01a187fc / win-naji SAME156:',
    '- **P5 E13/E17 native reconciliation runtime CURRENT:**',
    '| P5 E13/E17 native reconciliation runtime | recon_takeover / Root01a187fc / win-naji SAME156 |',
]
lines = text.splitlines(keepends=True)
for prefix in prefixes:
    matches = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(matches) == 1, (prefix, len(matches))
    i = matches[0]
    ending = '\r\n' if lines[i].endswith('\r\n') else '\n'
    lines[i] = prefix + ' ' + state + (' |' if prefix.startswith('|') else '') + ending
HF.write_bytes(''.join(lines).encode('utf-8'))
subprocess.run(['git', 'diff', '--check'], cwd=W, check=True)
subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=W, check=True)
subprocess.run(['git', 'commit', '-m', 'Claim original two-FULL SYSTEM close causal control'], cwd=W, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip()
subprocess.run(['git', 'push', 'origin', 'codex/p5-native-reconciliation-runtime'], cwd=W, check=True)
(Q / 'HIST_TEST_CLAIM.json').write_text(json.dumps({'head': head, 'before_handoff_sha256': hashlib.sha256(raw).hexdigest(), 'source_scope': 'one appended historical two-FULL causal test only', 'product_unchanged': True}, indent=2) + '\n', encoding='utf-8')
print(head)
