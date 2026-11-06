from pathlib import Path
import ast
import hashlib
import json
import runpy
import subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds'
T=R/'.cache/p6-full-closure/claude-integrated-review-pr48-20261105/root-ssh-continuity-rootfs-fixture-v2'
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
def sha(b):return hashlib.sha256(b).hexdigest()
assert sha((T/'SOURCE_READY.json').read_bytes())=='889d42dca28036a5612e989b5bf9ca1883fbf24895959dfdd6ba714e9ad69d74'
name='tests/unit/deploy/test_supervisor.py';old=(W/name).read_bytes();new=(T/'files'/name).read_bytes()
assert sha(old)=='f3f0db512c730d817067f610413812ca7fe534382f30c3bf2e6038a577cf6535'
assert sha(new)=='d9d22eecec1942982794abbb6264e4620e326a93cd82f0789a2be0a5398b3e6c'
assert api['checked'](W,'git','rev-parse','HEAD')=='77915c185c193fc78862210f1f5d4a0e2d196a5a' and not api['checked'](W,'git','status','--porcelain')
bad=b'            sup.ServiceSpec("sshd", ("/usr/sbin/sshd", "-D", "-e"), Path("/"), (1001,)),\n'
added=b'        with pytest.raises(sup.SupervisorError, match="sshd groups refused"):\n            sup.ServiceSpec("sshd", ("/usr/sbin/sshd", "-D", "-e"), Path("/"), (1001,))\n'
assert old.count(bad)==1 and new.count(added)==1
assert old.replace(bad,b'')==new.replace(added,b'')
a,b=ast.parse(old.decode('utf-8')),ast.parse(new.decode('utf-8'))
assert [ast.dump(n) for n in ast.walk(a) if isinstance(n,ast.Assert)]==[ast.dump(n) for n in ast.walk(b) if isinstance(n,ast.Assert)]
for syntax in (a,b):syntax.body=[n for n in syntax.body if not isinstance(n,ast.FunctionDef) or n.name!='_root_maintenance_native_case']
assert ast.dump(a)==ast.dump(b)
(T/'ROOT_INDEPENDENT_SOURCE_REVIEW.json').write_text(json.dumps({'reviewer':'Root01a187fc nonauthor','verdict':'CLOSED_0_SOURCE_ONLY','exact_inverse_bytes':True,'all_Assert_AST_exact':True,'other_module_AST_including_pid3_and_main_exact':True,'native_groups_refusal_preserved_at_actual_constructor':True,'production_unchanged':True,'RootFS_R2_native_pending':True},indent=2)+'\n',encoding='utf-8')
canonical=(R/'docs/HANDOFF.md').read_bytes();prior=(W/'docs/HANDOFF.md').read_bytes();lines=canonical.decode('utf-8').splitlines()
state=('CURRENT THISFIXTURECOMMIT changes ONLY WHOLEtest_supervisor.py f3f0→d9d22 after READY889d/FREEZEf629 and Root inverse source review CLOSED0. Invalid supplementary-group construction now has its own exact existing sshd-groups refusal assertion; malformed argv/cwd remain genuine factory controls. All Assert AST, other functions/main, PID3 fault producer and budgets remain exact. Production remains actual43e1 c799874b kernel/4108765e image; paired relay/image pins held. No MAIN/phase acceptance. '
 'Ordinary native ARM first15 on43e1 =10PASS5FAIL c3bd, then fixture-only6614 failed5-only =5PASS4546bb on2309ZIP39b/source held/strict removed true. The10 were not replayed; fifteen distinct ordinary controls are qualified across two runs, no fresh15-run GREEN. Prior fixture corrections retain all original317/cumulative V2 assertions. '
 'First real RootFS X86 Root43e1 failed3c1aff at an eagerly constructed invalid-group ServiceSpec before its refusal context; no manual PASS report and PID prewrite/postcommit/retirement groups were not reached. Source/ZIP/image identities held and own Docker label was removed. The current one-fixture correction addresses exactly that frontier; RootFS R2 is PENDING. '
 'UID owns only new cache runner root_supplement_ssh_r2_20261106.py, preserving R1bae/43e1 immutable; pin a fresh exact current Git source/whole manual, one --root-maintenance case, original RUN5 schema and image/source/ZIP before/after plus actual own-label removal. Original max6 semaphore; no old helper/lookup replay or synthetic counts. '
 'Genuine SSH-only mode uses actual Root control and protected output-only logs; Core data faults hold product, while unsafe RootRUN/kernel/SSH auth or unconfirmed PID retirement fails closed. Both before/after-write PID retirement and current liveness denial remain; native RootFS/postcommit3 and actual SSH/stop/reap/factory/mount/Clock/release/deploy and full current gates/review/verified merges remain OPEN. No fake Core state/UID or product graph admission. '
 'Retained HISTORICAL: old4=1P3F01a89c, installation DATA3 PASS94f391, PID probe1PASSaab443, old seven public DATA failuresaab443. These are bounded; no fresh570/whole-phase claim. Claude29/31 leases unchanged. No P0 repeat, credentials, RouterOS, LIVE/paid, product-data or laptop power actions.')
prefix='- **P6 Root SSH management continuity residual CURRENT';repls=[(prefix,prefix+' (Root01a187fc / E11 fixture / UID RootFS runner / win-naji):** '+state),
 ('| P6 Root SSH management continuity residual |','| P6 Root SSH management continuity residual | Root01a187fc / E11 fixture / UID RootFS runner / win-naji | '+state+' |')]
for p,v in repls:
    ix=[i for i,x in enumerate(lines) if x.startswith(p)];assert len(ix)==1;lines[ix[0]]=v
mark=lines.index('## ملخص للمستخدم (Arabic summary for the user)');end=next(i for i in range(mark+1,len(lines)) if lines[i].startswith('## '))
lines[mark+1:end]=[x for x in lines[mark+1:end] if not x.startswith('- ROOT ')]
summary='- ROOT اعتُمد إصلاح موضع توقع رفض المجموعات في اختبار RootFS وحده بعد مراجعة مستقلة. جميع التأكيدات والإنتاج وضوابط الكتابة والمهل محفوظة. الخطوة التالية فحص RootFS على مصدر مجمد جديد؛ لا نجاح مزعوم للفحوص التي لم تصلها المحاولة الأولى.'
lines.insert(mark+2,summary);lines.insert(mark+3,'')
assert (R/'docs/HANDOFF.md').read_bytes()==canonical and (W/'docs/HANDOFF.md').read_bytes()==prior
(W/name).write_bytes(new);(W/'docs/HANDOFF.md').write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
subprocess.run(['git','diff','--check'],cwd=W,check=True);subprocess.run(['git','add',name,'docs/HANDOFF.md'],cwd=W,check=True)
assert set(api['checked'](W,'git','diff','--cached','--name-only').splitlines())=={name,'docs/HANDOFF.md'}
subprocess.run(['git','commit','-m','test: assert malformed SSH groups at the actual constructor frontier'],cwd=W,check=True)
head=api['checked'](W,'git','rev-parse','HEAD');subprocess.run(['git','push','origin','claude/p6-attestd-runkinds'],cwd=W,check=True)
assert api['checked'](W,'git','ls-remote','origin','refs/heads/claude/p6-attestd-runkinds').split()[0]==head
main=api['update'](R,api['checked'](R,'git','rev-parse','HEAD'),'docs: record exact RootFS fixture fix and current native boundaries',[(p,v.replace('THISFIXTURECOMMIT',head)) for p,v in repls],summary,cleanup_root_summaries=True)
(T/'ACTUAL_SOURCE_ADOPTION.json').write_text(json.dumps({'source':head,'main':main,'candidate_sha256':sha(new),'production_exact':'43e1ee00c8f160f0d5c4acf42d4418446a77b063','RootFS_R2_pending':True},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'source':head,'main':main,'RootFS_runner_released':True}),flush=True)
