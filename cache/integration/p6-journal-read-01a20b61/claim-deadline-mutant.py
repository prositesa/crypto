from pathlib import Path
import subprocess
repo=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-journal-abort-mutant-01a20b61')
p=repo/'docs/HANDOFF.md'
s=p.read_text(encoding='utf-8')
line='- **P6-JOURNAL-DEADLINE-MUTANT-CLAIM-20261124:** Codex helper /root/p6_canary_delivery / session01a20b61 owns this never-merge branch and worktree solely for the semantic mutation removing both actual accounts._aborting_rows per-row abort calls. The unchanged c4 genuine first-row deadline controls must kill it; no production carrier edit, no cancelled Code/DATA subject, Linux x86 DIAG only. Preserve clean committed source, raw terminal proof and patch before byte-verified owned cleanup.\n\n'
p.write_text(s.replace('# HANDOFF: current work\n\n','# HANDOFF: current work\n\n'+line,1),encoding='utf-8')
subprocess.run(['C:/Python314/python.exe','-I','C:/Users/NSDAA/CRYPTO/_wf/codex-01a20b61/checked_commit.py','--repo',str(repo),'--message','docs(p6): claim genuine journal deadline mutant','--push','HEAD:codex/mut-p6-journal-abort-01a20b61-never-merge','docs/HANDOFF.md'],check=True,encoding='utf-8')
subprocess.run(['C:/Python314/python.exe','-I','scripts/sync_state.py','sync'],cwd=repo,check=True,encoding='utf-8')
