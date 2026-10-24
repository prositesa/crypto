from pathlib import Path
import subprocess
root=Path('C:/Users/NSDAA/CRYPTO')
def git(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=root,text=True,encoding='utf-8').strip()
assert git('branch','--show-current')=='claude/project-status-remaining-dd262f'
assert not git('diff','--cached','--name-only')
assert 'docs/HANDOFF.md' not in git('diff','--name-only').splitlines()
p=root/'docs/HANDOFF.md';text=p.read_text(encoding='utf-8');marker=next(l for l in text.splitlines() if l.startswith('## Now ('))+'\n'
block='''
- 2026-10-24, Codex01a16a93 ROOT / handoff_audit / kr4_review / win-naji: CLAIM R12 whole-run meter.
  Exact2newclaimedpaths inPR9: src/trader/adapters/binance/budget.py and
  tests/unit/binance_read/test_budget.py (handoff_audit); coordinated one-line consumption in
  risk_wiring stayskr4_review. ActualA70public119.4s exposes real metric gap: rolling own_in_window
  expires charges after60s and cannot recover whole-run use. Add native read-only lifetime
  charged-weight with original admit/refund semantics incl expired-ticket/idempotent refund;
  preserve effective quotas/BudgetSnapshot, no new knob/clock/limit change. Private receipt
  extension may preserve Ticket4positional/repr/equality. No trackededit beforePR9claim+sync.
  Currentdelivery76751cdae reportOPEN; first1005accepted08504c29, KR12native84+14mutants done.
  Publicdiagnostic79ac09ce pins unavailable correctedclock beforehistoryread; actualexit4,
  noverdict/weight. kr4reproducesexpiry andusesONE realnative refresh_once, nohosttimefallback.
  A70V1/ARM/thorough running ontheirimmutable1278source; theirresults remain sourcebounded.
  Latestuserreadme895 cancels per-slice peer blocking; ONE finalbatch stillrequired before
  verifiedagentmerge. Preserve completedchecks, originals and all pending exactnextsteps.
'''
assert 'CLAIM R12 whole-run meter.' not in text;text=text.replace(marker,marker+block,1)
row=next(l for l in text.splitlines() if l.startswith('| P4 H4 final mutation campaign |'))
text=text.replace(row,row+'\n| P4 R12 whole-run weight meter | win-naji; Codex01a16a93 ROOT / handoff_audit; PR9 | CLAIMED budget.py + tests/unit/binance_read/test_budget.py; lifetime own chargedweight, genuine refunds/expiry, quota/Snapshot unchanged. Syncbeforeedit. |',1)
p.write_text(text,encoding='utf-8',newline='\n')
subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=root,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','commit','--only','docs/HANDOFF.md','-m','docs: claim cumulative public request weight measurement'],cwd=root,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','push','origin','claude/project-status-remaining-dd262f'],cwd=root,check=True)
print(git('rev-parse','HEAD'),flush=True)
