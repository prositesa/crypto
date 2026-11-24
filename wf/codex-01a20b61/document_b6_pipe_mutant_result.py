"""Record the measured causal result with original RED and exact runtime HEAD intact."""
from pathlib import Path
import hashlib
import json
import subprocess

C = Path('C:/Users/NSDAA/CRYPTO')
R = C / '.claude/worktrees/p6-b6-pipe-mutant-01a20b61-never-merge'
O = C / '.cache/integration/p6-scaffold-reconcile-01a20b61/b6-partial-pipe-mutant-actual-v1'
H = 'eb527d60096a482acb9ea8157c6b66c28e8cbef3'
git = lambda *args: subprocess.check_output(['git', '-C', str(R), *args])
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert git('rev-parse', 'HEAD').decode().strip() == H and not git('status', '--porcelain').strip()
result = json.loads((O / 'ACTUAL-CAUSAL-RESULT.json').read_bytes())
assert result['runtime_source_head'] == H and result['outcomes'] == {'failed': 1}
assert result['source_before_after_clean_and_exact'] and not result['owned_containers_remaining']
entries = {
'docs/HANDOFF.md': '- **P6-B6-PIPE-MUTANT-ACTUAL-KILLED-20261125:** NEVER MERGE isolated mutation runtimehead eb527d60096a482acb9ea8157c6b66c28e8cbef3. Sole original x86 DIAG-P6-B6-PIPE-MUTANT-20261125 TERMINAL actual1FAIL/0skip, pytest0.92s/process2.6s; unchanged oracle scaffold:64 refuses live FD12 identity(14,9398)==birth after second-EMFILE before any fork. This is the requested genuine FD regression bite, not collection/pin/Root/capability refusal. Official RED3findings including generic pass-floor remain preserved, no waiver/GREEN claimed. Original archive6a37a43d291ed00c16ef7f84a6ef14f181efc98f858470bef3108151253c3bb0 unique6CRC/everymemberbyte/sourcebefore-afterclean verified; original helper confirms ownedcontainers absent, attached source retained/no freeze created. Exact causal result0ded4dbf at p6-scaffold-reconcile-01a20b61/b6-partial-pipe-mutant-actual-v1. Fixed e191 ordinary21/a5ae reused without replay; nativepina3e4/allothercode/oracle held. This docs-only successor preserves runtimehead and every code byte; it is not new runtime evidence. No native/SSH/Rootcase/fullqual/provider/phase/release/deploy acceptance; attached never-merge WT retained, source ownership returned Root after clean push.\n\n',
'docs/spec/mistakes-ledger.md': '## 2026-11-25 - Real second-pipe fault kills the pre-try acquisition mutant\n\nSole original x86 DIAG on actual never-merge eb527 restored only the original _b6_start_worker body, with the entire current oracle byte-held. Actual1FAIL/0skip at scaffold line64: descriptor12 still had the first pipe birth identity(14,9398) after second construction raised EMFILE. The existing oracle caught the original EMFILE, refused any fork, then its identity assertion bit; its identity-checked finally owns only the measured first pair and listener context. No secondary cleanup failure was the terminal cause. Original tool RED3findings, including generic passed0 floor, remain untouched; this is mutation-kill evidence, not a GREEN gate. Pytest0.92s/process2.6s are distinct measured clocks, not a speed comparison. Archive6a37a43d unique6CRC/allbytes/exact runtimehead/sourceclean/ownedcontainers absent verified, attached source retained/no freeze. Result0ded4dbf; fixed21/a5ae reused without rerun, nativepina3e4 unchanged/no native authorization. Claim5a6 plus terminal sync61231 preceded the mutation. The existing B6 constructor lesson is causally supported: acquire each FD inside its owning try/finally and retire the first pair when the second constructor fails. NEVER MERGE this branch; all phase/default/native/current whole gates/release/deploy remain OPEN.\n\n'
}
record = {}
for name, entry in entries.items():
    p = R / name
    before = p.read_bytes()
    assert entry.encode() not in before
    if name.endswith('HANDOFF.md'):
        after = entry.encode() + before
    else:
        at = before.index(b'\n\n') + 2
        after = before[:at] + entry.encode() + before[at:]
    assert after.replace(entry.encode(), b'', 1) == before
    p.write_bytes(after)
    record[name] = {'before_sha256': sha(before), 'after_sha256': sha(after), 'inserted_text': entry, 'old_history_byte_held': True}
assert set(git('diff', '--name-only', H).decode().splitlines()) == set(entries)
assert all(name.startswith('docs/') for name in git('diff', '--name-only', H).decode().splitlines())
(O / 'RESULT-DOCUMENTATION.json').write_bytes((json.dumps({'runtime_source_head': H, 'code_unchanged': True, 'documents': record}, indent=2, sort_keys=True) + '\n').encode())
print(json.dumps({'result_docs_only': list(record), 'runtime_head_unchanged_in_receipts': H}))
