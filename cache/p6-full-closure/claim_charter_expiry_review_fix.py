from pathlib import Path
import subprocess
root=Path('C:/Users/NSDAA/CRYPTO'); repo=root/'.claude/worktrees/wf_9d669769-6a3-9'
h=repo/'docs/HANDOFF.md'; text=h.read_text(encoding='utf-8'); lines=text.splitlines()
note=' SAME batch review found IR09 MAJOR on CharterStore4feeb6f3: new decisions check proposal expiry only before mutation, then recheck device/lease but not proposal expiry immediately before COMMIT. Source retained at86aec7e42. ROOT claims signedworker TEST-ONLY addition in tests/safebox/test_charter.py for valid-start/clock-cross-expiry after real audit append with live device; assert rollback/no receipt/core change. Production charter.py READONLY until actual baseline failure is saved; preserve replay-after-expiry semantics. No claim this negative was previously covered. After baseline exact source-only final ownUTC proposal check and affected expiry/replay controls, no blanket replay.'
for prefix in ('- **P6 integrated startup CURRENT CLAIM','| P6 parallel SI7 charter persistence and authenticated acts |'):
 i=next(i for i,l in enumerate(lines) if l.startswith(prefix)); lines[i]=lines[i].rstrip(' |')+' '+note+(' |' if prefix.startswith('|') else '')
i=next(i for i,l in enumerate(lines) if l.startswith('- 2026-10-30:')); lines[i]='- 2026-10-30: حُفظت7ملفات لمساري تسجيل الدخول والميثاق. كشفت المراجعة فجوة في انتهاء صلاحية موافقة الميثاق أثناء المعاملة؛ نضيف شاهدًا يثبتها قبل الإصلاح. الفحوص الجديدة والقبول الكامل باقية.'
h.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
for a in (['git','add','docs/HANDOFF.md'],['git','commit','-m','docs(p6): claim causal proof for charter expiry crossing before commit'],['git','push','origin','claude/p6-attestd-runkinds']): subprocess.run(a,cwd=repo,check=True)
