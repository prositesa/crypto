from pathlib import Path
import hashlib
import json

ROOT=Path('C:/Users/NSDAA/CRYPTO')
PATH=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
before=PATH.read_bytes()
old=before.decode('utf-8')
marker='Historical checkpoint follows; newer HANDOFF/source wins.'
front,tail=old.split(marker,1)
saved=ROOT/'.cache/continuation-20261024/shared-memory-current-20261106'/('project_pr-workflow-before-'+hashlib.sha256(before).hexdigest()+'.md')
if saved.exists():
    assert saved.read_bytes()==before
else:
    saved.write_bytes(before)
replacements={
    '- PR134 ordinary parent integration': '- PR134 parent integration 2b4735be8 and separate E8 eight/HYG2 six passes remain bounded. Its first peer5 never ran: own queued V3 driver was ended with zero raw/Snapshot/CID, all 2147 source/ZIP/image held. Final proof PEER_QUEUE_CANCELLED_UNRUN_FINAL.json supersedes the historical RUNNING file. P6 now continues SAME PR134/worktree under main7fe7d80cd, merging exact patient PR1397c8a and correcting own functional fixtures. Preserve deterministic timeout500 subjects, busy_timeout, horizons, all assertions and product bytes. Claude owns four App waits; do not duplicate them. Fresh source/driver rebind and nonauthor delta review precede first5.',
    '- Official installed-role ARM source': '- Official installed-role source 031 has changed11 x86 PASS, raw dcb4181d, source/archive/index/image/cleanup held. Separate composed old8efa plus whole new fixture had causal4 FAIL, raw b353ca33; explicitly allGitfalse. Old130 not replayed. DraftPR140 docs edcb1382 retains source031. These results do not qualify later host union or whole phase.',
    '- After final corrected Role source freeze': '- Current host union is frozen adbd53287 on codex/p6-role-host-artifact-reader. Whole source/caller reviews are closed and ACTUAL Windows packet admission passes. Actual B10 native ChangeTime/birth/write/held-handle reader is used through captured modules; observed ctypes._layout is the only added stdlib dependency. Prior031 ctime/013 implicit-import failures are preserved. Packet69aa28db explicitly binds full2380 ZIP34cf2c21 and normal inventorydfc408e4; execution2379 omits only deploy/router/bootstrap.toml. All164 inputs and seven artifact bytes are reused, not rebuilt/retested.',
    '- Current main11f592fd8': '- Current main79da7d06 records the bounded role11 PASS/causal4 FAIL and actual original admin20k regression. Claude train4 ARM passed4146; full train4/5 acceptance remains pending. Train6 was stopped unfinished to free slots because it needs product repair. No per-PR MERGE_ACK exists. Read latest HANDOFF before edits; it overrides this checkpoint.',
    '- E11 is ACTIVE on codex/p6-private-vault-migration-source': '- E11 remains ACTIVE on codex/p6-private-vault-migration-source. Core/CLI and Root borrower/quiescence/durable hold code is delivered but has concrete owned-cleanup/reap/setsid follow-ups; no source-ready claim. First queued42 was ended before any test; index drift was UNQUALIFIED and preserved. Current whole goal43 and native Root/1001 proof remain open. Actual product stat-only observation: /data uid/gid1000 mode750, /data/state absent. Planned L9 interim Root-owned storage layout is a real deployment prerequisite; never auto-chown/adopt current product data. No product test/write occurred.',
}
lines=front.splitlines()
for prefix,value in replacements.items():
    hits=[i for i,x in enumerate(lines) if x.startswith(prefix)]
    assert len(hits)==1,(prefix,hits)
    lines[hits[0]]=value
extra=[
    '- User directly reaffirmed permanent rules (a30b820d0 in AGENTS/readme-answers): new functional DB writer tests use FUNCTIONAL_JOURNAL_WAIT_MS;500 stays only for deterministic timeout subjects. Before moving/renaming/splitting product functions run or explicitly report H1-H5 source-anchor effects in the same PR. Read paths need real clocks and production-sized histories. Rules apply to everyone and current work.',
    '- Root-owned detached verification context keeps its historical folder name p6-arm-installed-role-frozen-031e but now genuinely holds adbd, after complete old-byte recovery proof. See ACTUAL_ADBD_VERIFICATION_CONTEXT_PROOF.json. P6/UID task worktrees were not modified. Current19 is prepared, unrun; target turn reserved after Claude train5 before train6. One original closed installed-role purpose may run only after strict19 pass/source/cleanup and actual free original lock. Caller961547ba reviewed; no generic Root command/path/FD/PID API, no force/adoption/reset, original180/shared2 budgets.',
    '- Actual train6 admin regression is now reproduced: original tests-only b7dbbfc08/full2165/ZIPa403a0fa returns service UNAVAILABLE with20k real SystemClock committed rows (0P1F, rawdcf0dbf5, source/image/cleanup held). Adapter hides inner exception; do not infer its raw cause. DraftPR141 sourcebe0d82ef9 adds genuine native verified-prefix proof; product500 read budget unchanged. Root found nested same-writer _work publish invalidation; depth fix and real long-history nested test are staged. Candidate not accepted. New10 actually started after cancellation guard detected raw/container, so it was NOT canceled; keepbe0 source frozen until terminal, then adopt follow-up. Oldcausal is not replayed. Independent socketTimeout remains open.',
    '- Latest user asked what remains and timing. Arabic status must say both5/6 still open. Root gave a rough12-24 additional work-hour planning estimate, explicitly no guarantee of today. Do not turn that estimate into an acceptance promise or drop required scope. Continue actual prerequisites, no routine handover/permission question.',
]
i=next(i for i,x in enumerate(lines) if x.startswith('Previous detailed current notes'))
lines[i:i]=extra+['']
after=('\n'.join(lines).rstrip()+'\n\n'+marker+tail).encode('utf-8')
assert PATH.read_bytes()==before
PATH.write_bytes(after)
record={'before_sha256':hashlib.sha256(before).hexdigest(),'after_sha256':hashlib.sha256(after).hexdigest(),'backup':str(saved),'historical_tail_exact':PATH.read_text(encoding='utf-8').split(marker,1)[1]==tail,'new_mirror_confirmed':False}
(ROOT/'.cache/continuation-20261024/shared-memory-current-20261106/LATE_CURRENT_REFRESH.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print(json.dumps(record),flush=True)
