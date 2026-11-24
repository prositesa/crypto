from pathlib import Path
import subprocess,json
canon=Path('C:/Users/NSDAA/CRYPTO');label='DIAG-P6-ADMIN-ROW-B';head='3d04e3490d5e6571aa0096d1f9fdfd6f2b8f38ac'
frozen=canon/'.cache/integration/frozen'/label;meta=canon/'.cache/integration/diagnostics'/label
summaries=list((frozen/'.cache/linux-gate'/label).glob('run-*/summary.json'))
if len(summaries)!=1: raise RuntimeError('Exact summary needed')
s=json.loads(summaries[0].read_text(encoding='utf-8'))
if s['head']!=head or s['verdict']!='GREEN' or s['steps']['pytest-B']['report']['outcomes']!={'passed':4}: raise RuntimeError('Focused four controls not proved')
audit={'head':head,'focused_outcomes':s['steps']['pytest-B']['report']['outcomes'],'test_only_repair':True,'product_source_tree':'d879ed9bb15a644f3d000ec547b7c5c566936bc6','remaining_accounts_read_entry_observer':'tests/unit/brain/test_admin_accounts.py:1391; explicit inside_retry barrier delegates actual retained _retry_native_prefix decoding in accounts.py205-235; both cases passed first fullB. Not removed.','other_real_observers':'admin.read_entry settings decoder and operations.read_entry native lookup decoder remain unchanged; both passed first fullB.','search_scope':'all tests; accounts.read_entry / multiline setattr for seven reviewed consumers; no broad codec ban','behavior_control':'actual first-row assertion is retained and genuine per-row-abort mutant killed both error families, archivee72bf9e3','phase_acceptance':False}
(meta/'causal-proof.json').write_text(json.dumps(audit,indent=2)+'\n',encoding='utf-8',newline='\n')
subprocess.run(['C:/Python314/python.exe','-I',str(canon/'_wf/codex-01a20b61/finish_diagnostic.py'),label,str(frozen),head,'origin/claude/p6-canary','p6-journal-read-01a20b61','--exit','0','--remove'],check=True,encoding='utf-8')
repo=canon/'.claude/worktrees/p6-closure-01a20b61'
for args,want in [(['rev-parse','HEAD'],head),(['status','--porcelain'],'')]:
 got=subprocess.run(['git','-C',str(repo),*args],check=True,capture_output=True,encoding='utf-8').stdout.strip()
 if got!=want: raise RuntimeError('Exact clean qualifying source not proved')
subprocess.run(['C:/Python314/python.exe','-I',str(canon/'_wf/claude-85437152/qualify.py'),str(repo),'P6-JOURNAL-3D04-B','--leg','B','--target','x86','--base','a8b22822cfa3630d2125beb10d41a0a3cc366dfb'],check=True,encoding='utf-8')
