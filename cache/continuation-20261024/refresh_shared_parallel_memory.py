from pathlib import Path
p=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
before=p.read_bytes()
text=before.decode('utf-8')
start=text.index('2026-10-24, latest user override: parallel task BRANCHES')
end_marker="no allow-deletions. Read newest HANDOFF Now before taking over; don't recreate successful work."
end=text.index(end_marker,start)+len(end_marker)
note='''2026-10-24, latest user override: parallel task BRANCHES, like Claude, explicitly requested.
AGENTS section3/readme-answers2026-10-24 supersede earlier single-checkout continuation only
for claimed isolated tasks. Original CRYPTO still owns coordination/cache/sync/shared memory.
Canonical PR4 remains claude/project-status-remaining-dd262f; R12 source28f6db052 and docs
7c4ac0515 are published there, remaining exact5Linuxfailure repairs continue IN PLACE.
Temporary review copies under .claude/worktrees/codex-{kr1-risk,mv8-public,kr5-book} share
this SAME memory; none is a second canonical project. All branches published, user merges main.

PR5 KR5: sourcebf377c03f,174Windows+174Linux B PASS,3mutants killed and source review closed;
full gate/ARM/original46960raw-frame replay remain OPEN, no captured whole replay credit.
PR6 MV8: sourcec41430baf, closed sole peerfinding (bare interval without candle prefix).
Before8FAIL/after36Windows+36LinuxPASS,139distinctOKXcases union, originalLinux1199PASS on
deb3ae4bd reused as bounded evidence. Old gate deliberately stopped afterfinding (143/INFRA3);
repaired immutable gate RUNNING PID21556/exec31832 in linux-archives/MV8-REPAIRED.
PR7 KR1: source336f8432f, financial review closed, six typed-flow scanner repairs proven.
First20mutants +second independent20causal kills complete; second220baseline and1091file
identity proof. Empty aggregate-manifest report was corrected WITHOUT rerunning tests and
original retained. Full gate RUNNING PID46756/launcher37648/exec69186, gate-336f8432f.
PR5/6/7 dependPR4 and targetmain; none merged. Do not launch duplicate running gates.

R12 actual native PAPER/SIMULATION Windows approvals and4position collector exercised.
Linux on28f6db052 RED291PASS5FAIL: SIMULATIONmissingnativespec,3wrongstring-vsDecimal
fixture assertions, cold probe imports signing through HEAVY TEST helper rest_support->rig.
Root proved this testfixture import chain; kr4_review owns risk_support/test_risk_command
repairs, root owns architecturefile and any nativewiring fix. Publication concurrency finding:
RISK_LISTING root changes across HTTPawait, publicationSTALE; realHTTPalsoyields, so do not
silently hide it by making all fake calls atomic. Causal reviewer investigating exact native
retry/adoption contract; production availability debt stays open until addressed. Preserve
the291passes; next Linux only failed/affectednodes, not fullrepeat. Production3missing public
observations (24hvolume,lasttrade,independentfunding) remainUNKNOWN. Actualsuccessfulweight178,
not <40 claim. Public extractionb043d54b6 has47focusedLinux passes. OriginalR11RED preserved.

User questioned slow/repeated work. Existing ROADMAP top now has dated2026-10-24 status and
marks old2026-10-15R2/5%/ETA/single-lane figures HISTORICAL. No new ETA/percentage inferred.
Do not rebuild accepted stages or repeat known successful campaigns on assistant takeover.
No allow-deletions. Read newest HANDOFF Now before taking over; don't recreate successful work.'''
assert p.read_bytes()==before
p.write_bytes((text[:start]+note+text[end:]).encode('utf-8'))
print('Refreshed existing shared memory block in place, preserving other notes.')
