from pathlib import Path
import subprocess,json,hashlib,runpy
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds';e=R/'.cache/p6-full-closure/claude-integrated-review-pr48-20261105/current-main-integration-20261106'
h=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'),run_name='helpers');c=h['checked']
before=c(W,'git','rev-parse','HEAD');main=c(R,'git','rev-parse','HEAD');assert not c(W,'git','status','--porcelain')
pins={n:hashlib.sha256((W/n).read_bytes()).hexdigest() for n in ['deploy/router/supervisor.py','deploy/router/supervisor_image.py','deploy/router/entrypoint.sh','src/trader/sys/service/brain_account_operation.py','tests/unit/brain/test_account_operation_journal.py']}
r=subprocess.run(['git','merge','--no-ff','--no-commit',main],cwd=W,encoding='utf-8',text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
(e/'actual-merge.stdout').write_text(r.stdout,encoding='utf-8');(e/'actual-merge.stderr').write_text(r.stderr,encoding='utf-8');assert r.returncode in (0,1)
unmerged=c(W,'git','diff','--name-only','--diff-filter=U').splitlines();assert unmerged==['docs/HANDOFF.md'],unmerged
for stage in (1,2,3):
 data=subprocess.check_output(['git','show',f':{stage}:docs/HANDOFF.md'],cwd=W)
 (e/f'HANDOFF-stage{stage}.md').write_bytes(data)
latest_main=subprocess.check_output(['git','show',main+':docs/HANDOFF.md'],cwd=W)
lines=latest_main.decode('utf-8').splitlines()
note=('SAME PR48 ordinary current-main integration after reviewed source31832 and doc8e588; actualsource parents '+before+' + '+main+'. '
 'Only HANDOFF conflict, all3stage bytes retained current-main-integration-20261106; latest canonical main Now/rows/claims retained rather than stale branch summaries. '
 'Seven accepted train1 product inputs now added: power boot/heartbeat bounded I/O, Domain admin_wire append and four L0 view/model leaves plus hardening/domain tests. '
 'No package/grant/config/locked dependency change; existing Root kernelc799/image4108/entrypointedbef/Core recovery661a/test1e218 exactly held. '
 'Prior component evidence remains bounded: actual424 on6215, SQLaffected2PASS3648, oldDATA3PASS94f/PID1PASSaab, ordinarySSH10+5PASS, actualRootFSR2PASS e665, '
 'REVOKED causal4FAILf083→minimalprojection4PASS e3cb/review41fa; no unchanged GREEN replay. Original integrated286278P8F EACH and failed8-only8PASS EACH retained historical. '
 'Changed whole source now requires actual Tools/affected architecture and whole current supervisor/image/relay plus affected recover consumers BEFORE authoritative fullgate. '
 'First X86 current affected scope pending; nativeRoot/Clock/factory/mount/eligibleCLIs/fullgates/mutations/finalintegratedreview/verifiedMAINmerge/release/deploy and full5/6 remainOPEN. '
 'Claude29/31 leases unchanged; SI11/SI12 notinitialclosureblockers. No P0 replay/productimage deployed/RouterOS/LIVE/paid/productdata/power action.')
repl=[('- **P6 integrated HIGH1/HIGH2/HIGH3 CURRENT','- **P6 integrated HIGH1/HIGH2/HIGH3 CURRENT (Root01a187fc / win-naji; PR48DRAFT):** '+note),('| P6 integrated high-priority fixture regressions |','| P6 integrated high-priority fixture regressions | Root01a187fc / win-naji; PR48DRAFT | '+note+' |')]
for prefix,value in repl:
 ids=[i for i,x in enumerate(lines) if x.startswith(prefix)];assert len(ids)==1;lines[ids[0]]=value
idx=lines.index('## ملخص للمستخدم (Arabic summary for the user)');lines.insert(idx+2,'- ROOT دُمجت تحديثات main الحالية في فرع٦ مع حفظ تعديلات كلاودي والآباء وأدلة الإخفاق. مصدر Root وإصلاح الاستعادة محفوظان؛ فحص الأدوات والتكامل المتأثر هو التالي، لا قبول كامل أو نشر بعد.')
(W/'docs/HANDOFF.md').write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
for n,pin in pins.items():assert hashlib.sha256((W/n).read_bytes()).hexdigest()==pin,n
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=W,check=True);subprocess.run(['git','diff','--cached','--check'],cwd=W,check=True)
subprocess.run(['git','commit','-m','merge: qualify current main inputs in the phase six review assembly'],cwd=W,check=True)
head=c(W,'git','rev-parse','HEAD');assert c(W,'git','show','-s','--format=%P','HEAD').split()==[before,main]
subprocess.run(['git','push','origin','claude/p6-attestd-runkinds'],cwd=W,check=True);assert c(W,'git','ls-remote','origin','refs/heads/claude/p6-attestd-runkinds').split()[0]==head
mainrec=h['update'](R,c(R,'git','rev-parse','HEAD'),'docs: point to ordinary current main integration for phase six',[(p,v.rstrip(' |')+' Actual ordinary branch merge '+head+'.'+(' |' if p.startswith('|') else '')) for p,v in repl],
 '- ROOT جُمعت تحديثات كلاودي الحالية مع مصدر المرحلة٦ بدمج عادي محفوظ الآباء؛ لا تعارض منتج، وتعارض التسليم فقط حُفظ وحُسم بالمعلومات الأحدث. المصدر جاهز لفحص الأدوات والتكامل الحالي.')
(e/'ACTUAL_ORDINARY_MERGE.json').write_text(json.dumps({'head':head,'parents':[before,main],'main_pointer':mainrec,'critical_pins_held':pins,'product_conflicts':[],'coordination_conflict_stages_preserved':True,'acceptance':'PENDING_CURRENT_GATES'},indent=2)+'\n',encoding='utf-8')
print('ACTUAL_INTEGRATION_SOURCE',head,flush=True)
