from pathlib import Path
import hashlib
import json

ROOT=Path('C:/Users/NSDAA/CRYPTO')
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
before=memory.read_bytes()
sha=lambda b:hashlib.sha256(b).hexdigest()
marker='Historical checkpoint follows; newer HANDOFF/source wins.'
front,tail=before.decode('utf-8').split(marker,1)
lines=front.splitlines()
updates={
    '- Claude owns Bybit B2/B3;': '- Claude owns Bybit B2/B3, now verified merged in train4. New user0d241ea1e also transfers MV21/MV23/MV24 to Claude; NEW registry.py/two_leg.py first, shared E17 wiring only after coordination. Root keeps E17/SI9/MV22/P6. Do not start or duplicate registry/two-leg/campaign work. Existing Bybit file leases stay Claude-owned.',
    '- PR134 functional-wait correction': '- PR134 product E2 source remains preserved; patient helper corrected while all real read500 inputs held. Native peer attempts preserve setupRED4774, forbidden-fieldREDe791, wronglegRED33a9 and genuine second-intent RiskGate refusalREDb226; no qualified closed5 report, even though ACK/terminal_late returned internally. Root explicitly withdrew wrong leg semantic approval; full action contract requires entryleg0. Current trigger DATA7ec derives identity with original+.next, actualschema/product/asserts unchanged. Source1f35 adds enum-only observation on genuine refusal; UID diagnostic review OPEN for final propagated assertion vs later cleanup exception binding. ONE fixed unknown_hold diagnostic may run only after UIDCLOSED0 and exact source/driver/cleanup proof per maincb3b03663; all acceptanceflagsfalse, no oldcase replay or favorable approval. Root/author then repair only actual measured fixture cause. Original E8eight/HYG2six bounded passes retained.',
    '- Current maind872541db': '- Current maincb3b03663 records verified Kimi Phase8 ownership/start, bounded Root3 release and actual P6 ordinary55PASS5FAIL. Read latest HANDOFF; it overrides this checkpoint. Train4 verified merged; Claude train5R carrier dc3e7f6ee fullgate and repaired router delta remain unaccepted until actual terminal/inputqualification/RootperPRACK. Original train5 ARM14947 and train6 ARM2796 GREEN are bounded scopes, not repaired source/fullphase acceptance. No blanket MERGE_ACK.',
    '- E11 source33e1f672': '- E11 PR142 coherent source4fed/full2387/ZIP5fe281f4 closed SAME integrated UIDsource review a88d6517. Firstnew50+affectedold10 nativeactual55PASS5FAIL raw10b7fbf0, source/image/ownCIDheld; preserve55, no repeat. Failed5 fixture correction da998 changes three newtestnodes only: valid names, unrelatedSSHretry deferral preserving stale-PID kill branch, and explicit same-generation backupCORRUPT refusal preserving detached primary/history. No originalbackup/production semantics changed and no later-mutation/restart claim. Failed5 frozen packet/UIDinverse pending. Root full fixed-purpose driver761f review CLOSED: exactly three supplemental Root public-fixture cases on4fed, firstborrower launched session99007, othersunrun. No ARM/IMAGE/privateproducer/init/slot/phaseacceptance. Real production/data1000:1000 mode750/absentstate still needs planned L9 Root-ownedlayout, neverauto-chown/adopt.',
    '- Root-owned detached verification context': '- Root detached Role context historicalname p6-arm-installed-role-frozen-031e genuinely holds immutableadbd; packet69aa/2380GitZIP34cf, native2379 excludesonlybootstrap. Existing Windows admission/caller/source review remain closed; ordinary19+fixedinstalledRole purpose still UNRUN. After originaltrain5/6GREEN, actualshared .3 lock moved to Claude train5r-arm PID28653/PGID28650/start121428765; P6 targetcoordinator waits its release, no force/BUSYloop. Original180/shared2containment andstrict19PASS/source/cleanup prerequisite unchanged.',
}
for prefix,value in updates.items():
    hits=[i for i,line in enumerate(lines) if line.startswith(prefix)]
    assert len(hits)==1,(prefix,hits)
    lines[hits[0]]=value
assert not any(line.startswith('- Kimi Phase8 transfer VERIFIED') for line in lines)
i=next(i for i,line in enumerate(lines) if line.startswith('Previous detailed current notes'))
lines.insert(i,'- Kimi Phase8 transfer VERIFIED under latest user7-9 parallel request: SAME session_bf64e024 owns existingPR53/codex/p8-gemini-provider. Ownclaimbde6645 beforeedits and actualremoteadd652385 reconcile artifact terminal evidence, no source/test/report change or GREEN replay. UIDreceipt d58f377f and RootGitHubcheck confirm receipt/start despite black frontend; do not send again/restart/kill. Historical unconfirmed dispatch receipt is superseded, no UI-send receipt invented. First reconciliation goal COMPLETE; NEXT genuine missing Gemini-only component awaits its own exact fileclaim, not yetsourceimplemented. Shared5/6files stay Root/Claude. No newproject/memory/account/credential/install/purchase/schedule/RouterOS/laptop power action. Userdecision is inreadmeans/main ea9f37bf8; full8acceptance stillopen.')
after=('\n'.join(lines).rstrip()+'\n\n'+marker+tail).encode('utf-8')
backup=ROOT/'.cache/continuation-20261024/shared-memory-current-20261106'/('project_pr-workflow-before-'+sha(before)+'.md')
if backup.exists():
    assert backup.read_bytes()==before
else:
    backup.write_bytes(before)
assert memory.read_bytes()==before
memory.write_bytes(after)
assert memory.read_text(encoding='utf-8').split(marker,1)[1]==tail
out=ROOT/'.cache/phase8-kimi-assignment-20261106/SHARED_MEMORY_VERIFIED_TEAM_RECORD.json'
assert not out.exists()
out.write_text(json.dumps({'before':sha(before),'after':sha(after),'historical_tail_exact':True,'backup':str(backup),'mirror_confirmed':False},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'before':sha(before),'after':sha(after),'mirror_confirmed':False}))
