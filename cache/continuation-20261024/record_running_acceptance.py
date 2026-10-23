from pathlib import Path
root=Path('C:/Users/NSDAA/CRYPTO')
entry='''- 2026-10-24, Codex 01a16a93 / win-naji: exact running acceptance checkpoint, DO NOT
  restart these processes or rerun already completed focused cohorts. Immutable R14 source
 0525a5d58c96d1daa97ba9b26aceec191d2fb4e8,1185files, ZIP72d53ae9014edda4975c058de6e6e17122c1926a37227cbaeef5a4d3f8d8aab1.
  Combined whole gate PID24696/exec95598; ARM PID46084/exec11785; thorough PID22320/exec80035.
  All3 queued behind existing6slots, source/logs under linux-archives/P4-R14. Thorough targets
  exactly3existing propertyfiles/36@givenfunctions with unchanged7200s pytest budget; rawstats
  must prove10000each (metadata proof is not execution). Separate raw logs/process/result
  JSONs retained for every job. No acceptance or userapproval resultrows written.
  Active whole gates: KR1source336f8432f PID46756/exec69186; MV8sourcec41430baf PID21556/
  exec31832; KR5sourcebf377c03f PID39176/exec90055. Docker verified6actualA/Bcontainers;
  no resource expansion or duplicate jobs. Known6mypy tool debts only so far, pytest outcomes
  not final. Current PR4/5/6/7 remain unmerged; user merges main. Root and reviewers now only
  inventory existing H1/H2 partial deltas while these immutable sources run, no new code edits
  or fresh hardening campaigns started. Reuse existing review artifacts, no repeated research.
  R12 Linux299distinct accepted focused union, R14registration10controls and profilemetadata
  proofs are finished. Production3input sources/publicusercheck, SI1frozen guard adoption,
  full R14/ARM/thorough and H1-H4/V remain OPEN. Read terminal resultfiles first at takeover.

'''
for tree in (root,root/'.claude/worktrees/codex-mv8-public',root/'.claude/worktrees/codex-kr5-book'):
    path=tree/'docs/HANDOFF.md'
    before=path.read_bytes()
    assert 'exact running acceptance checkpoint' not in before.decode('utf-8')
    point=before.index(b'\n\n',before.index(b'## Now ('))+2
    assert path.read_bytes()==before
    path.write_bytes(before[:point]+entry.encode('utf-8')+before[point:])
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
before=memory.read_bytes()
note='''

LATEST 2026-10-24, canonical source0525a5d58 (R12 repaired + R14 preparation) publishedPR4.
R12Linux GREEN8repaired/new cases, reused291priorvalidpasses =299distinct; actualcoldpublic
command loads no vault/signing/cryptography. Bounded freshread repair reviewed+causallyproven:
transientclockwinner2reads approves, persistent3reads refuses, missingrow1read refuses.
Production3missing observations remainOPEN; actualuserpubliccheck/weighttarget not accepted.
R14registeredphase4exitnames(no default/acceptance/userapproval), ARMappend3existingpaths,
reportdocs/evidence/phase-4/report.md +missingglossarylines.10targetedcontrolsPASS, static4files
PASS.5actualMVdecorators thorough2500->10000, dev/ci/gate unchanged,0examplesexecutedbyprobe.
Source0525immutable1185files ZIP72d53ae9014edda4975c058de6e6e17122c1926a37227cbaeef5a4d3f8d8aab1.
R14wholegate24696/exec95598, ARM46084/exec11785, thorough22320/exec80035 queued6slotbound.
Original3wholegates stillactive: KR1 46756/exec69186 source336f; MV8 21556/exec31832 sourcec414;
KR5 39176/exec90055 sourcebf377. Read resultJSONs in canonicalcache beforepolling/restarting.
No duplicatejob/repeatedsuccessfulcohort. HANDOFFNow has exactpaths+NEXT, branchdocsupdated.
H1/H2savedpartialdelta inventories read-onlyunderway, no hardeningcodeapplied/newcampaign.
SI1frozenguardfileexistsinsavedpartialandneedsadoption; don'tinventoraddmissingARMpath.
All PR4/5/6/7 unmerged; user'smainmerge. Existingsharedmemory ONLY. No allow-deletions.
'''
assert 'LATEST 2026-10-24, canonical source0525a5d58' not in before.decode('utf-8')
assert memory.read_bytes()==before
memory.write_bytes(before+note.encode('utf-8'))
print('Updated existing3handoffs + same sharedmemory with exact running processes.')
