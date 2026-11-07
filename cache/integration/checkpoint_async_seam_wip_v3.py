from pathlib import Path
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-async-publication'
p = W / 'docs/HANDOFF.md'
prior = p.read_bytes()
s = prior.decode('utf-8')
status = ('SOURCE WIP, NOT SOURCE_READY: Root optional async TX1/slice/SYSTEM delegation authored on SAME original record/owner/deadline; legacy synchronous operations remain fallback only for complete legacy ports. Partial async machine/slice/SYSTEM capability refuses binding. Native commit_async consumes its same-Task one-use FULL receipt internally before None; Engine never repeats commit. Post-await K3 recheck precedes handoff/O2; no-send cleanup receives no renewed send horizon. Current Ruff format/check and strict mypy three files GREEN (SOURCE_WIP_STATICS_V3.txt); new native/focused tests NOT YET WRITTEN/RUN and finish_recovery_async protocol NOT YET consumed. No actual PAPER receiver/physical acceptance claimed. Existing H1-H5 original1305P19F remains RED; E11 exact remedy516f has23failed/affectedPASS and Root integrated review CLOSED0, conditional extraction duty satisfied. NEXT ordinary integrate516f dependency, qualify all inherited target catalogue rows/inputs, finish scoped recovery hook and meaningful new/affected tests. CLAIM SUPPLEMENT BEFORE SOURCE: Root owns ONLY tests/hardening/h5/rows/protect.json M5-04 anchor span when adding finish_recovery_async after original scoped O2 scan; preserve two original after-submit guards as one policy-fault mutation, original killer and every other target row exact. E11 completed/released this row; no weakening or return-to-single-inner-guard mutant. Full current gates/batch review/MAIN/phase5/6 remain OPEN.')
lines = s.splitlines()
i = [i for i,x in enumerate(lines) if x.startswith('- **ROOT native async publication seam CURRENT:**')]
assert len(i)==1
lines[i[0]] = '- **ROOT native async publication seam CURRENT:** ' + status
i = [i for i,x in enumerate(lines) if x.startswith('| Native async publication seam |')]
assert len(i)==1
lines[i[0]] = '| Native async publication seam | Root01a187fc / win-naji | ' + status + ' |'
anchor = '## Summary for the user\n\n'
new = '\n'.join(lines)+'\n'
assert new.count(anchor)==1
new = new.replace(anchor, anchor+'- مسار انتظار PAPER مكتوب جزئيًا واجتاز فحص المصدر فقط؛ الاختبارات والربط الفعلي باقية، ولا قبول كامل من نجاح فحص ساكن.\n',1)
assert p.read_bytes()==prior
p.write_text(new,encoding='utf-8',newline='\n')
files=['src/trader/execution/engine.py','src/trader/execution/tools.py','src/trader/execution/system.py','docs/HANDOFF.md']
for args in [['git','diff','--check'], ['git','add','--',*files], ['git','commit','-m','wip: preserve optional native async publication seams before dependency integration'], ['git','push','origin','HEAD']]:
    subprocess.run(args,cwd=W,check=True)
print(subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip())
