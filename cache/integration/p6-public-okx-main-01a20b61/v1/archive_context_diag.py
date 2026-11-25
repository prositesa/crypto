"""Original diagnostic archive API, exact leg-aware inspection; no source mutation."""
import argparse,hashlib,importlib.util,json,os,subprocess
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--leg',choices=['A','B'],required=True);a=p.parse_args()
C=Path('C:/Users/NSDAA/CRYPTO');A=Path(__file__).resolve().parent;W=C/'.cache/integration/inputs/p6-public-okx-context-1d32-01a20b61';H='1d32b5f2ca30b6e1c27965151874720ec93f88d4';L=f'DIAG-P6-OKX-1D32-CONTEXT-{a.leg}-20261125';O=C/'.cache/integration/diagnostics'/L
d=json.loads((O/'diagnostic.json').read_text());assert d['status']=='DIAGNOSTIC_NOT_QUALIFYING' and 'exit' in d and d['head']==d['head_after']==H and not d['status_before'] and not d['status_after']
def git(*args):
 if args[0] in {'status','diff'}:args=(*args,':(exclude,glob)**/bootstrap*.toml') if '--' in args else (*args,'--','.',':(exclude,glob)**/bootstrap*.toml')
 return subprocess.check_output(['git','-C',str(W),*args],env={**os.environ,'GIT_OPTIONAL_LOCKS':'0'})
assert git('rev-parse','HEAD').decode().strip()==H and not git('status','--porcelain').strip()
summaries=list((W/'.cache/linux-gate'/L).glob('run-*/summary.json'));assert len(summaries)==1
s=json.loads(summaries[0].read_text());assert s['head']==H and s['verdict']==('GREEN' if d['exit']==0 else 'RED')
spec=importlib.util.spec_from_file_location('original_diag_archive',C/'_wf/claude-85437152/qualify.py');assert spec and spec.loader;q=importlib.util.module_from_spec(spec);spec.loader.exec_module(q)
archive,sha=q.archive_logs(O,W,L)
containers=subprocess.check_output(['docker','ps','-a','--filter','label=trader.linux-gate.label='+L,'--format','{{.ID}}']).decode().splitlines()
step=s['steps']['pytest-'+a.leg];report=step['report'];r={'status':'CURRENT_CONTEXT_DIAG_NOT_QUALIFYING_ARCHIVED','head':H,'leg':a.leg,'label':L,'source_detached':True,'source_clean_head_held':True,'verdict':s['verdict'],'exit':d['exit'],'outcomes':report['outcomes'],'seconds':step['seconds'],'archive':str(archive),'archive_sha256':sha,'remaining_owned_containers':containers,'original_input_retained_for_A_then_verified_owned_cleanup':True,'native_wholequalification_or_phase':False}
(O/'ROOT-CONTEXT-INSPECTION.json').write_text(json.dumps(r,indent=2)+'\n',encoding='utf-8');(A/f'CONTEXT-{a.leg}-RESULT.json').write_text(json.dumps(r,indent=2)+'\n',encoding='utf-8')
print(json.dumps(r));assert not containers
for fail in report.get('failures',[]):print(json.dumps({'id':fail['id'],'fingerprint':fail['fingerprint'],'lines':fail['lines'][:14]},ensure_ascii=True))
