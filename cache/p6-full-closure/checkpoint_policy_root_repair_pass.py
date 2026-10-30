from pathlib import Path
import json, subprocess
root=Path('C:/Users/NSDAA/CRYPTO'); repo=root/'.claude/worktrees/wf_9d669769-6a3-9'; p=root/'.cache/p6-full-closure/runtime-transport-policy-v1/native-ctime-repair/P6-SAFEBOX-POLICY-ROOT-CTIME-55c/result.json'
r=json.loads(p.read_text(encoding='utf-8')); assert r['qualified'] and r['exit']==0 and len(r['reports'])==1 and len(r['reports'][0]['controls'])==21
h=repo/'docs/HANDOFF.md'; lines=h.read_text(encoding='utf-8').splitlines()
note=' CURRENTSafeBoxRootrepairactual21PASS0other/raw'+r['log_sha256']+'/source55c/1895/ZIP069daec7, allsource+ZIP+image+Py3.14.8held, realUID1120O_PATHsuccess/directoryO_RDONLYdenial+allmutationguardsheld. Original65ddctimefixturefailure remainsHISTORICAL, bothhoststaticfailures retained; no readerproductionchange/assertionrelaxation. B244/Image12 reused, no replay. Exactnext: publishedSI5qualification35529 stillrunning and three disjointclosureworkers; full6OPEN.'
for prefix in ('- **P6 integrated startup CURRENT CLAIM','| P6 IMAGE transport policy and trusted startup budgets |'):
 i=next(i for i,l in enumerate(lines) if l.startswith(prefix)); lines[i]=lines[i].rstrip(' |')+note+(' |' if prefix.startswith('|') else '')
i=next(i for i,l in enumerate(lines) if l.startswith('- 2026-10-30:')); lines[i]='- 2026-10-30: نجح إصلاح شاهدSafeBoxفي21تحققRootفعلي، مع حفظالإخفاقالأصلي؛ ونجاح244فحصًا و12شاهدRootللصورةمحفوظ. المساعدونالثلاثةيعملونعلىCoreوالصورةوالميثاقبملفاتمنفصلة. فحصالربطبعدSI5والقبولالكاملوالنشرباقية.'
h.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
for a in (['git','add','docs/HANDOFF.md'],['git','commit','-m','docs(p6): qualify the repaired native SafeBox policy custody controls'],['git','push','origin','claude/p6-attestd-runkinds']): subprocess.run(a,cwd=repo,check=True)
