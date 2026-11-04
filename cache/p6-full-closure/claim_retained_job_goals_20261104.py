from pathlib import Path
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
path=root/'docs/HANDOFF.md'
raw=path.read_bytes()
text=raw.decode('utf-8')
prefix='- **P5 E17 async financial publication CURRENT '
lines=text.splitlines()
matches=[i for i,line in enumerate(lines) if line.startswith(prefix)]
assert len(matches)==1
lines[matches[0]]='- **P5 E17 async native-job / financial facade goals CLAIM (ROOT01a187fc / native_ej_existing / win-naji):** Originalee170218+328=546SIZE_HELD preserved. BEFOREnewedits genuineGoalA newretained_job.py+test_retained_job.py: independentlyusableSINGLEretainednativecallback life/admission/boundedcaller/collect/drain/debt; eightoriginalrealfinancialcallbacks+allDB/RAMoracles testitdirectly/noFinancialOwnerdependency. GoalBfinancial_owner.py+ownunit tests: SAMEactualStore/publisher/config/deadlinebindings+fill/outcomefacade usingA; originalnative-error/expired-admission/queued-expiry+bindingguards. No cycles/newfinancialarithmetic/defaults/postcommittimeouts. ALL11originalcases/assertionsmapped/preserved; actualALLfiles+coord<=400EACHorHELD/no artificialpartition/minify. Physicalpoolshutdownrequestedaftercallbackcompletion isnotthreadreapproof; serviceStack/Engine/genuinelease/deploygatesremainOPEN.'
anchor='## Now (current entries only; 2026-11-04)'
index=lines.index(anchor)
lines.insert(index+1,'\n- **P5 E17 retained native-job owner exclusive lease (ROOT01a187fc / native_ej_existing / win-naji):** GoalA NEWsrc/trader/sys/service/retained_job.py +NEWtests/unit/service/test_retained_job.py/cache-onlyunderoriginalasyncownercache. Existingfinancialpublicationfunctions/lockorderandalloldpacketbytesuntouched. Boundcallerwaitdoesnotcanceloriginaljob; dependentborrowedStoreclosesonlyafteractualquiescence, notmerelyboundedclose-return. Rootnative/SAMEreview/finalSIZE required.\n')
for index,line in enumerate(lines):
    if line.startswith('| P5 E17 async financial publication ownership |'):
        lines[index]='| P5 E17 async financial publication ownership | ROOT01a187fc / native_ej_existing / win-naji | Original546HELD; genuineGoalA retained_job owner+8realcallbackcases, GoalB SAMEfinancialfacade+old3/bindingcases claimedBEFOREedits. Eachallfile<=400orHELD; oracles/lifetime/lease/native/review/gatesOPEN. |'
assert path.read_bytes()==raw
path.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=root,check=True)
subprocess.run(['git','commit','-m','docs: claim genuine retained-job and financial facade goals'],cwd=root,check=True)
subprocess.run(['git','push','origin','main'],cwd=root,check=True)
