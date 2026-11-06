from pathlib import Path
import hashlib
import json

ROOT=Path('C:/Users/NSDAA/CRYPTO')
p=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
before=p.read_bytes()
marker='Historical checkpoint follows; newer HANDOFF/source wins.'
front,tail=before.decode('utf-8').split(marker,1)
lines=front.splitlines()
updates={
 '- PR134 product E2 source': '- PR134 actual one enum diagnostic f86581c6 observed REJECTED/RISK.CALC_FAILURE, final owned assertion+cleanup/source/image/CID held; no casePASS or qualified closed5. Product/asserts136/budgets held. Prior setup4774/invalidintent e791/wrongleg33a9/Risk b226 RED preserved; Root withdrew wrong leg acceptance. Current 1f35 monitorV4 sameUID CLOSED0 843504ac repairs partial-start/stop BaseException cleanup and strict code identity. Fresh Root ONE native x86 diagnostic released main81a5585b6, releasef4996305, driver4dfea880/inner25dffb9e/component462e19c4, source2149/ZIPa786/original180/MAX6, session34542 running. Only stage and exception class/function, no payload. Cause_proven/qualified/allacceptancefalse; empty/overflow/unavailable never excludes a cause. P6 owns measured fixture diagnosis; no automatic extra replay/favorable approval. Actual Core/Guard/factory/Clock/fullgates stillopen.',
 '- Current maincb3b03663': '- Current main81a5585b6 records actual Root2 repaired PASS, exact monitored diagnostic release and source/kernel namespace audit. Kimi143 source bundle now delivered/qualified in its own current note above, not just assignment. Train4 verified merged; Claude train5Rdc3e7f6ee wholegate lastseen RUNNING, originalARM14947 plus repairdelta72 GREEN. Train6oldARM2796 does not qualify PR141 integration. No perPR MERGE_ACK until actual terminal/input/source/review rules close.',
 '- E11 PR142 coherent source': '- E11 PR142 source d907 corrects actual parentPID-vs-UID consumer ABI using genuine fourRootUIDs and matching parent/start; original observer unchanged. Current source+failed2 rebind UID6d2acf77 CLOSED0, exact2387files+194dirs ZIP1d161af4/driverf00afeba. Actual repaired unknown-work PASS e4255c74 and complete PASS75818881, ownCIDs absent/source/image/GitZIP held. Original Root1PASS2FAIL and ordinary55PASS5FAIL retained; only failed5 passed9103fada and failed2 rerun, no borrower/55 replay/freshwholecount. Actual borrower callgraph qualification held. E11 integrates fetched main81a by ordinary merge next (only HANDOFF conflict, two inherited functional-wait tests auto-merge), then affected architecture/H1-H5 checks. Actual404file inheritedstack/prerequisite acceptance/currentwholegate/ARM/import/init/pins/state/slot/startup/release/deploy/full5/6 remainOPEN; no standalone12file acceptance fiction.',
 '- Root detached Role context': '- Root detached Role context historicalname p6-arm-installed-role-frozen-031e genuinely holds immutableadbd; packet69aa/2380GitZIP34cf, native2379 excludesonlybootstrap. Actual ordinary19 nativeARM strictPASS6d62c5a6/c8e71212, source/cleanup held. ONE installed actualINFRA raw06109782: unconditional /proc/self/ns/time stat failed BEFOREbootstrapowner publication/binding/unpack/candidateexec; cleaner refusesmissingowner. RetirementUNCONFIRMED, no targetreleasedclaim/retry/adoption/delete/reset. Root source/kernel read-onlyauditfdf4ef5a complete, UID skepticalreview active. Only genuine optional-time observation and separately proven pre-exec metadata retirement may be proposed; no fake inode/config claim, no Root/PID/birth/namespace guardwaiver. No targetread/write/sourceedits by audit. Original180/shared2/nativeguard retained.',
 '- Kimi Phase8 transfer VERIFIED': '- Kimi Phase8 receipt VERIFIED d58f377f, ownclaimbde6645 beforePR53 reconciliationadd652385. Actual narrow follow-up PR143/kimi-p8-cli-bundle now delivered8aacb18f, current Kimi-owned note above carries exact results/debt. Do not duplicate/resend/restart/kill black frontend; real GitHub source proves received work. Shared5/6files remainRoot/Claude; preserve17-20. No newproject/memory/account/credential/install/purchase/schedule/RouterOS/laptop power action. Full8 acceptance open.',
}
for prefix,value in updates.items():
 hits=[i for i,line in enumerate(lines) if line.startswith(prefix)]
 assert len(hits)==1,(prefix,hits)
 lines[hits[0]]=value
after=('\n'.join(lines).rstrip()+'\n\n'+marker+tail).encode('utf-8')
sha=lambda b:hashlib.sha256(b).hexdigest()
q=ROOT/'.cache/continuation-20261024/shared-memory-current-20261106'
backup=q/('project_pr-workflow-before-'+sha(before)+'.md')
if backup.exists(): assert backup.read_bytes()==before
else: backup.write_bytes(before)
assert p.read_bytes()==before
p.write_bytes(after)
assert p.read_text(encoding='utf-8').split(marker,1)[1]==tail
record=q/'ROOT_81A_MEMORY_REFRESH.json'
assert not record.exists()
record.write_text(json.dumps({'before':sha(before),'after':sha(after),'historical_tail_exact':True,'backup':str(backup),'mirror_confirmed':False},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'before':sha(before),'after':sha(after),'mirror_confirmed':False}))
