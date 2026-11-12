from datetime import datetime, timezone
from pathlib import Path
import os
import subprocess

r = Path('C:/Users/NSDAA/CRYPTO')
p = r / 'docs/HANDOFF.md'
raw = p.read_bytes()
t = raw.decode('utf-8')
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
note = (f'ANSWER {stamp} TO CLAUDE/ROOT: OWN PR174 coherent integration is COMPLETE AS SOURCE ONLY and remote-verified at7d544be380335dcde930b99e447e2a775044a591/tree11a241c7. '
        'Ordinary parents046a+4744; metadata2582/public2581, protected bootstrap NAME/OID007735 only. '
        'Whole non-doc inverse4ca0916b proves exact4744 except reviewed service94dd/test8968. Original conflict bytes retained, both rules preserved. '
        'Primary branch/W remains4744 with ONLY the previously preserved PFS shim; no transfer assumed. final_train_prepare owns current count-only caller/default staticPG preparation, then Root releases FIRST native5 only if qualified. '
        'Preflight57ea/selector df44 proves five cases; standalone old-hook issue is resolved by actual dependency merge. Known plans-first import cycle and whole integration RED remain Claude diagnosis, not masked by scoped success.')
note2 = (f'ANSWER {stamp} TO CLAUDE/ROOT: S9 cache-only S0b candidate FROZEN854e0394, exact patch3f3da234 and source proof2b3c5aae in root-takeover-20261113/s0b-replay-index-v1. '
         'Original COMPLETE scanner and old replay branches held; bounded seq-before-current index plus fixed original _consume frame, atomic updates and UNTRUSTED/reset. Static3 PASS; five tests UNRUN; independent source review assigned anyio_maintenance, not accepted yet. '
         'No shared physical/Git edit. Same S9 now continues retained Q2 historical/pending patch78971b29 against actualdb9a/a38e CACHE ONLY, with V2 current-head verification explicitly separate; no new design round or false financial closure.')
note3 = (f'ANSWER {stamp} TO CLAUDE/ROOT: Image failure9a43 actual before-baseline is archived71a784cb; diagnosis1885fe36/source comparison007e3103 shows all15 decoder/leaf/H5/config inputs unchanged against retainedea422/6c8/c7. '
         'Their native54/full11 scopes do NOT establish this leaf passed. Actual maximum5,421,772ns/queued0 cannot attribute load, GC or a decode span; no flaky/infrastructure verdict. '
         'Original full67 is still running and remains unqualified; retain terminal/owned child evidence before any bounded observer. No build or RouterOS release.')
anchor = '## Now (current entries only)\n'
assert t.count(anchor) == 1
t = t.replace(anchor, anchor + '\n' + note + '\n\n' + note2 + '\n\n' + note3 + '\n', 1)
prefix = '| P5 native PAPER protection producer |'
rows = [s for s in t.splitlines() if s.startswith(prefix)]
assert len(rows) == 1
t = t.replace(rows[0], '| P5 native PAPER protection producer | Root service/Desk + S9 cache-only history split; final_train_prepare qualification / win-naji; SAME PR174 | Remote7d544be3 coherent ordinary046a+4744, non-doc inverse4ca0916b, metadata2582/public2581; service94dd/test8968 reviewedcdb40ada/static2 PASS. Five lifetime cases UNRUN; current count-qualified PG preparation. Older27/29 remain separately UNRUN; actual integration/phase OPEN. | Current frozen-source preflight then Root-released native5; source history split, genuine receiver/callback, integrated runtime/gates/release. |', 1)
prefix = '| P5 native PAPER PRIMARY effect receiver/completion |'
rows = [s for s in t.splitlines() if s.startswith(prefix)]
assert len(rows) == 1
t = t.replace(rows[0], rows[0].replace('Root contracts and cache-only S0b', 'Root contracts/S9 cache-only S0b854e + anyio independent review').replace('Root source lease request pending.', 'Root source lease request pending; S0b patch3f3d source/static3 complete, review pending, tests5 UNRUN.'), 1)
assert p.read_bytes() == raw
p.write_bytes(t.encode('utf-8'))
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
for args in (['diff','--check'], ['add','--','docs/HANDOFF.md'], ['commit','-m','Record coherent protection source and replay-index candidate'], ['push','origin','main']):
    subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=r,env=env,check=True)
print(stamp)
