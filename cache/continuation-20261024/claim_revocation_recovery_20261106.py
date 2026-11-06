from pathlib import Path
import runpy,json,hashlib
R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/p6-attestd-runkinds'
h=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'),run_name='helpers')
claim=(' Root CLAIM active narrow REVOKED recovery repair: source observation is confirmed by literal current Core recover copying record.body() reason/context_retirement into UNKNOWN, '
 'while unchanged Domain AccountOperationRecordV1 forbids these fields outside REVOKED. '
 'BrainPLAN c588a63edf99ea01bb27a813451f146785e800fd7e0fbd63a33059612b22cbdc / AMENDMENT6 actual custody applies. '
 'Exact lease ONLY Core src/trader/sys/service/brain_account_operation.py and WHOLE tests/unit/brain/test_account_operation_journal.py plus coordination docs; '
 'no UID/Root producer/schema/LOCKED change or other Claude/B files. Stage actual journal revocation→restart→recover causal controls on unchanged production first, '
 'freeze strict source/ZIP and nativeX86; then minimal Core UNKNOWN projection must clear revocation-only fields while preserving original REVOKED bytes/hash/reason/uncertainty in durable prefix. '
 'Recovered result remains UNKNOWN with None result/no cleanup receipt, provider debt held/no retry/activation/RUN/side effects. '
 'Add idempotent second recovery/read-only history and no local lease adoption checks, preserve all old tests/AST. '
 'This does NOT resolve separate claimed UNKNOWN+NOT_STARTED interoperability debt aa791. Native causal result pending; meaningful static/affected native/gates/review remain required.')
out={}
for key,work in [('pr48',W),('main',R)]:
 p=work/'docs/HANDOFF.md';s=p.read_text(encoding='utf-8').splitlines()
 repl=[]
 for prefix in ['- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT','| P6 genuine HUMAN LOGOUT/REMOVE producer |']:
  old=next(x for x in s if x.startswith(prefix))
  assert 'Root CLAIM active narrow REVOKED recovery repair:' not in old
  new=old.replace('CURRENT overall review assembly 43e1ee00c8f160f0d5c4acf42d4418446a77b063','CURRENT overall review assembly 360938d9a749dd0d439107cf1b481685d6db518e')
  new=new.replace('Actual PR95 first current whole gate fc356 is RUNNING (Tools GREEN/A+B pending);','Actual PR95 fc356 whole gate GREEN48117 EACH/ToolsGREEN, docs9e1d159; latestmain union6cf701 input/new-source qualification is now running;')
  new=new.replace('SI9 root-only candidate V1 review7ca9 found socket ownership loss; V2 is pending source review,','SI9 root-only V1 review7ca9 found socket ownership loss; V2 source review7d66 CLOSED0 and production30c369 adopted, native36 turn pending,')
  new=new.rstrip(' |')+claim+(' |' if prefix.startswith('|') else '')
  repl.append((prefix,new))
 out[key]=h['update'](work,h['checked'](work,'git','rev-parse','HEAD'),'docs: claim exact revoked account recovery projection repair',repl,
 '- ROOT حُجز إصلاح محدد لاستعادة سجل إلغاء الحساب بعد إعادة تشغيل الخدمة: نثبت العطل على المصدر الحالي أولًا، ثم نصحح حقول الانتقال مع إبقاء الإلغاء الأصلي ودَين التنظيف ومنع إعادة التنفيذ. لا تغيير لصلاحيات الخزنة أو إجراءات كلاودي.')
e=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer/revoked-recovery-20261106';e.mkdir(exist_ok=True)
(e/'CLAIM.json').write_text(json.dumps({'records':out,'scope':claim,'owner':'Root01a187fc / win-naji'},indent=2)+'\n',encoding='utf-8')
