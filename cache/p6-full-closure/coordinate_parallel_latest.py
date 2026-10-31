from pathlib import Path
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');P5=ROOT/'.claude/worktrees/project-status-remaining-dd262f';P6=ROOT/'.claude/worktrees/wf_9d669769-6a3-9'
def git(*a):return subprocess.check_output(['git',*a],cwd=ROOT,encoding='utf-8').strip()
assert git('branch','--show-current')=='main' and not git('status','--porcelain')
prefix5=('- **Phase5 CURRENT FULL CLOSURE','| P5 E17 audit ports and service composition |','| P5 E17 Store-backed admin reads |','| P5 E17 actual read-service composition |','- الخامسة والسادسة عند ')
prefix6=('- **P6 integrated startup CURRENT CLAIM','- **P6 R12 SBox STATUS source CURRENT','- **P6 R12 Root STATUS source CURRENT','| P6 R12 Core cancellation','| P6 R12 actual Root','| P6 P0 ')
updates={}
for work,prefixes in [(P5,prefix5),(P6,prefix6)]:
    lines=(work/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()
    for prefix in prefixes:
        matches=[l for l in lines if l.startswith(prefix)]
        assert len(matches)<=1,prefix
        if matches:updates[prefix]=matches[0]
p=ROOT/'docs/HANDOFF.md';before=p.read_bytes();lines=before.decode('utf-8').splitlines();found=set();out=[]
historic=('- **Claude 85437152 (2026-10-31 ~17:00): STACK P5B VERIFIED MERGED','- **(previous step) STACK P5B','- **Claude 85437152 (2026-10-31 ~14:30): STACK OF NINE VERIFIED MERGED','- **Claude 85437152 (2026-10-31 ~06:30): PR49')
for line in lines:
    if line.startswith(historic):continue
    if line.startswith('- الخامسة عند '):line=updates['- الخامسة والسادسة عند '];found.add('- الخامسة والسادسة عند ')
    for prefix,value in updates.items():
        if line.startswith(prefix):line=value;found.add(prefix);break
    if line.startswith('| Phase 5 full closure |'):line='| Phase 5 full closure | ROOT Codex01a187fc / win-naji; successor to stoppedClaude85437152 | ACTIVE parallel with6. Original PR76 audit goal: actual1502x86+116router PASS, full gate still RUNNING. Independent Reads+composition adopted branch codex/p5-e17-admin-reads; first37PASS1FAIL plus failed-order repair PASS1, composition22+affected run and review in progress. Then remaining E17/SI9/E18/MV/SI8/E19/H1-H5/V/review/merges/release/deploy/user acceptance. Full5 OPEN; source branches/evidence preserved. |'
    if line.startswith('- 2026-10-30 (ROOT '):line='- 2026-10-30 (ROOT current2026-10-31): الخامسة والسادسة عند ROOT وتعملان بالتوازي بقرار المستخدم. P5 audit1502x86/116router PASS؛ الفحص الشامل جارٍ. Reads:37PASS1FAIL محفوظة ثم الحالة الفاشلة فقط PASS1؛ ربط القراءة بالخدمة4188 قيد الفحص والمراجعة. P6 Runtime02cd: الفحوص المتأثرة24PASS والمراجعة المصدرية CLOSED0؛ شاهد Root الفعلي وP0 قيد التجهيز. لا إغلاق5/6 أو قبول نشر؛ بقية الربط والفحوص والمراجعة والطفرات والدمج والإصدار والنشر والفحص الفعلي مطلوبة. 7/8 محفوظتان لدورهما.'
    out.append(line)
for prefix,value in updates.items():
    if prefix not in found:
        if prefix.startswith('| '):idx=next(i for i,l in enumerate(out) if l.startswith('| Phase 5 full closure |'))+1
        else:idx=next(i for i,l in enumerate(out) if l.startswith('## Now'))+2
        out.insert(idx,value)
assert p.read_bytes()==before;p.write_text('\n'.join(out)+'\n',encoding='utf-8',newline='\n')
for args in [['git','add','docs/HANDOFF.md'],['git','commit','-m','docs: coordinate current parallel Phase 5 and 6 integration'],['git','push','origin','main']]:subprocess.run(args,cwd=ROOT,check=True)
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md');old=memory.read_bytes();note=old.decode('utf-8').splitlines();prefix='CURRENT 2026-10-30 user transfer:'
matches=[i for i,l in enumerate(note) if l.startswith(prefix)];assert len(matches)==1
note[matches[0]]=prefix+' Latest user2026-10-31 transfers stoppedClaude5 to ROOT01a187fc/win-naji and explicitly runs5/6 parallel; then saved7/8. P5 source PR76 audit00e458/source445d actual1502x86+116router qualified, whole x86 gate running. Reads+actual read-service composition on codex/p5-e17-admin-reads source4188/docs0f734: original37PASS1FAIL preserved plus failed-order-only PASS1 d114/ZIPe200/raw ead6d2c3; new22+affected native and ONE integrated review running. P6 PR48 Runtime02cd unchanged after test-only repair8458; actualfailed/changed24PASS/ZIPf1cb/rawb56f, source review9d824 CLOSED0; IR26 actualRoot EXITED-before-C witness/resource named-volume variant pending. Isolated P0 kit four-new-file author in progress; no actual hardware measure/RouterOS action. Missing realSTATUSidentity/currentHELLO/Runner/factory/portal/accounts/images/wheel/SI9/ARM/full gates/mutations/review/verified merges/release/deploy/laptop-off/user acceptance keep5/6 OPEN. No LIVE/paid/secrets/new9-20takeover. Cache mirror full completion INCOMPLETE; start sync/status LOCK_BUSY respected, no lock override. Current sources/HANDOFF and exact receipts control; no false fresh whole verdict or replayGREEN.'
assert memory.read_bytes()==old;memory.write_text('\n'.join(note)+'\n',encoding='utf-8',newline='\n')
print(json.dumps(dict(main=git('rev-parse','HEAD'),source5=subprocess.check_output(['git','rev-parse','HEAD'],cwd=P5,encoding='utf-8').strip(),source6=subprocess.check_output(['git','rev-parse','HEAD'],cwd=P6,encoding='utf-8').strip(),memory_updated=True)),flush=True)
