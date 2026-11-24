"""Keep the current source and three concrete owner actions visible before historical rows."""
from pathlib import Path
import subprocess

C=Path('C:/Users/NSDAA/CRYPTO')
R=C/'.claude/worktrees/p6-coordination-01a20b61'
head='dbbeb4f0b7dba4a5523172612b916217fe58443d'
assert subprocess.check_output(['git','-C',str(R),'rev-parse','HEAD']).decode().strip()==head
assert not subprocess.check_output(['git','-C',str(R),'status','--porcelain'])
p=R/'docs/HANDOFF.md'
raw=p.read_bytes()
marker='P6-CURRENT-OWNER-ACTIONS-20261125'
assert marker.encode() not in raw
summary=('## P6 current owner actions — 2026-11-25\n\n'
         '- **'+marker+':** Root01a20b61/win-naji: clean pushed10c66358/PR217 Draft, code7391. Normal-main static693files: Mypy643/fence0 GREEN, exactly2 protected projection findings (archive96cedc92); no current whole B/A/native pass.\n'
         '- **P5 source-owner action required:** release/adopt ONLY two expected=dict(request) lines (patchb08bca43/proof09d85f60); HYG8 six producer/two test regions (cb6c/eef89b, lifetime supplement8c3e); Phase6 keys constant/map6 hunk (af4f/1fa). All concrete packets are ready, all real guards retained; no P6 writer on those protected paths. These requests grant no phase acceptance or deadline change.\n'
         '- **Independent P7:** new test_account_properties.py is claimed dbbeb4f0; no overlap with returned P6 source, no duplicate21/55/537. Source ownership and unfinished phase/runtime/deploy obligations remain explicit below.\n\n'
         'Older coordination rows below retain their dated evidence; this current P6 summary supersedes their stale carrier/pending-result wording only.\n\n')
assert p.read_bytes()==raw
p.write_bytes(summary.encode('utf-8')+raw)
print('Prepared current P6 summary; preserved every older byte')
