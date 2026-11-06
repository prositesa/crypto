from pathlib import Path
import hashlib
import json
import runpy
import subprocess
R=Path('C:/Users/NSDAA/CRYPTO');api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
head=api['checked'](R,'git','rev-parse','HEAD');assert not api['checked'](R,'git','status','--porcelain')
path=R/'docs/HANDOFF.md';old=path.read_bytes();lines=old.decode('utf-8').splitlines()
state=('CLAIMED_BEFORE_SOURCE Root01a187fc / e11_integrated_review author / win-naji, actualP6L9initialrelease prerequisite, SAMEPR48 sourceassembly. '
 'ClaudePR125 frozenreturned0b07be790 (actualGitHubbodyupdated00:08UTC/sourceonly2files/reviewACCEPT_WITH_FIXES applied; local570P4F withpin+3basefailures) is SOURCE_ONLY WIPparent, notreadyMAIN/phase. Rootwillordinaryintegrateexact125+imageKERNEL_SHA+relaypin together, preserveREDs/oldwholetests. '
 'NEWdistinctRootresidualgoal preflight70549/design1bf3: sourcelease7 ONLY supervisor.py/WHOLEtest_supervisor.py (successorAFTERfrozen125returnedsource; Claudeexistingrepairnotduplicated), supervisor_image.py/WHOLEtest_image_supervisor.py, entrypoint.sh/WHOLEtest_entrypoint_static.py, WHOLEtest_brain_clock_daemon_relay.py. '
 'Cacheproposalfirst basedimmutablecurrentPR48+EXACT1252files, no activeSource/HANDOFFeditsbyauthor. Rootexplicitengineeringcontract: genuinekernelownedSSHmaintenance factory actualRootRUN/control andexactSSH-onlygraph, normalCore1001stateconstructorunchanged; actualoutput-onlyredactedboundedwhole-recordLogSinkforunpersistedlogscustodyfailure, explicitunpersistedstatus. '
 'Coredataunsafe=>productHELD/SSHmaintenance, NEVERfake/NoneCorestate/borrowedRootUIDfacade/rawspawn/lateattach/productREADY. RootRUN/trustedkernel/SSHauthunsafe=>INFRA_HELD, nofallbacktrust. PIDIO=>honestUNCONFIRMEDliveness/no stalePIDsuccess. No symlinkheal/chown/delete/StrictModesbroaden. '
 'KernelactualfinalSHA repinnedimage+relaytogether; alloldtests/asserts+realnativecustody/owner/key/clock/stop/reap semanticsheld. Nativecausalwitness/affectedchecks/currentgates/integratedreview/merge/release stillrequired. No31checker/29releasedpins/P0repeat/RouterOS/productdata/power/LIVEchanges.')
now='- **P6 Root SSH management continuity residual CURRENT (Root01a187fc / e11_integrated_review / win-naji):** '+state
row='| P6 Root SSH management continuity residual | Root01a187fc / e11_integrated_review / win-naji | '+state+' |'
assert not any(x.startswith('- **P6 Root SSH management continuity residual CURRENT') for x in lines)
i=next(i for i,x in enumerate(lines) if x.startswith('- **P6 Root account-operator IMAGE context CLAIM'));lines.insert(i,now)
i=next(i for i,x in enumerate(lines) if x.startswith('| P6 Root account-operator IMAGE context'));lines.insert(i,row)
prefix='- **P6 RELEASED REPAIRS CURRENT';i=next(i for i,x in enumerate(lines) if x.startswith(prefix))
lines[i]+=' ROOT2026-11-06 ownershipACK: actualPR125body00:08 reports570P4F/basecomparisonCOMPLETE/reviewapplied/frozenreturned0b07; sourceassembly+twoRootpinsnext. RootclaimsNEWresidualmanagementgoal7pathsafterthisfrozenreturn, notparallelredoofClaude125repair. Claude29/31exclusiveworkcontinuesunchanged.'
mark=lines.index('## ملخص للمستخدم (Arabic summary for the user)');end=next(i for i in range(mark+1,len(lines)) if lines[i].startswith('## '))
lines[mark+1:end]=[x for x in lines[mark+1:end] if not x.startswith('- ROOT ')]
lines.insert(mark+2,'- ROOT إصلاح كلاودي للمشرف محفوظ برأس0b07؛ أُسندت بقايا بدءSSH إلى مهمةRoot محددة بسبعة ملفات بعد تسليم إصلاحه المجمد. سيبقى Core معلقًا عند عطل بياناته مع إدارةSSH موثوقة، وأعطال النواة أو مفاتيحSSH تبقى مرفوضة. PR95 يعمل بالتوازي، وتشخيصSQL المحدد مستمر.')
lines.insert(mark+3,'')
assert path.read_bytes()==old and api['checked'](R,'git','rev-parse','HEAD')==head
path.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
subprocess.run(['git','diff','--check'],cwd=R,check=True);subprocess.run(['git','add','docs/HANDOFF.md'],cwd=R,check=True)
subprocess.run(['git','commit','-m','docs: claim Root SSH startup residual after frozen Claude supervisor delivery'],cwd=R,check=True)
new=api['checked'](R,'git','rev-parse','HEAD');subprocess.run(['git','push','origin','main'],cwd=R,check=True)
assert api['checked'](R,'git','ls-remote','origin','refs/heads/main').split()[0]==new
print(json.dumps({'claim':new,'scope':7,'author':'e11_integrated_review'}),flush=True)
