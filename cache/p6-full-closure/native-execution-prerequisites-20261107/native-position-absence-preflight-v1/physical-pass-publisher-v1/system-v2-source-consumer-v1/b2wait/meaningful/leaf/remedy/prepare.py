from __future__ import annotations
import hashlib,json,subprocess
from pathlib import Path
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q=Path(__file__).parent
checks=json.loads((Q/'CHECKS.json').read_text(encoding='utf-8'))
assert len(checks['results'])==6 and all(r['exit']==0 for r in checks['results'])
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip()=='ef5fe4ce2de3e9ac2a85c299dd9f10b1bc26e95e'
proof=json.loads((Q/'PROOF.json').read_text(encoding='utf-8'))
assert hashlib.sha256((W/'src/trader_domain/exec_publication.py').read_bytes()).hexdigest()==proof['source_sha256']
assert hashlib.sha256((W/'tests/unit/domain/test_native_recon_schema_adapter.py').read_bytes()).hexdigest()==proof['test_sha256']
agent=W/'AGENTS.md'
text=agent.read_text(encoding='utf-8')
anchor='- Live coordination between assistants (user 2026-11-07,'
assert text.count(anchor)==1
lesson=('- Fixed-schema performance repairs must measure the original full path first. Reuse only the one\n'
        '  original compiled schema while its complete known declaration metadata, dependent model rebuild\n'
        '  objects, MRO schema-hook slot/function/code, factory and adapter state remain original; changed\n'
        '  or unknown metadata uses the original fresh compiler without registration. Keep every original\n'
        '  value validation, byte/hash/owner check and deadline per call. Host construction/metadata tests\n'
        '  do not prove native runtime timing or phase acceptance. Resolve an existing helper by its exact\n'
        '  absolute path before dispatch; a nonexistent helper path is a preparation error, not its result.\n\n')
assert 'Fixed-schema performance repairs must measure' not in text
agent.write_text(text.replace(anchor,lesson+anchor),encoding='utf-8')
hf=W/'docs/HANDOFF.md'
text=hf.read_text(encoding='utf-8')
state=('SOURCE_WIP fixed Recon schema source checkpoint SAMEcommit/parentef5; lease main6f092a24e/fb77 exact2 constructoroperands+EOF fixedmetadata only. '
       'Actual1affCLEANRED measured139 TypeAdapter constructions/16.889342547s; original30s held. Originalbefore5constructsRED preserved; AFTER PURE_L0_HOST10PASS originalbytes/strictcopy/refusals/valuechange/model_rebuild/class+staticMROhook/dataclass/unknown/cache+factorytamper. '
       '109 originalDomain declarations +actualcompiled stdlibFraction layout=110 fixedentries (census omission corrected, no schema/layout change). '
       'Wholeoldmoduleinverse EXACT except2operands; every oldmodel/method/check original; originalB2service ee03ab51 unchanged. '
       'Full-config Ruff/format/mypy2GREEN +actualtaskimport32KEPT; proof/checks/after artifacts under b2wait/meaningful/leaf/remedy. Initial helperpath PREP_ERROR retained/corrected only; completed5checks reused. '
       'Sourceb0fa628a/test2dc8787e; no Source/Store/Runtime/OMS/Protection/math/schema/30s change; no values/results/approval cache. '
       'NEXT currentdefaultPG cleanfreeze +RootONEsource review then original genuineB2none FIRST/native30s; physical2HOLD untilPASS. '
       'Original1affRED/344overflow/e310/614healthyPASS retained; metadata16/historicalpriorFULL/fullSource/default/5+6 OPEN. '
       'NormalSync prior9254LOCK_HELD/nooverride; sync required aftercommit. No authornative.')
prefixes=[
    'SOURCE SYSTEM V2 CONSUMER CURRENT / recon_takeover / Root01a187fc / win-naji SAME156:',
    '- **P5 E13/E17 native reconciliation runtime CURRENT:**',
    '| P5 E13/E17 native reconciliation runtime | recon_takeover / Root01a187fc / win-naji SAME156 |',
]
lines=text.splitlines()
for prefix in prefixes:
    matches=[i for i,line in enumerate(lines) if line.startswith(prefix)]
    assert len(matches)==1,(prefix,matches)
    lines[matches[0]]=prefix+' '+state+(' |' if prefix.startswith('|') else '')
hf.write_text('\n'.join(lines)+'\n',encoding='utf-8')
print('Updated same task Now/row/summary and unnumbered samefix lesson; all other shared lines retained.')
