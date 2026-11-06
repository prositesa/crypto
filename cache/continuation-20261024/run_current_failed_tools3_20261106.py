from pathlib import Path
import subprocess,sys,json,hashlib,concurrent.futures,ast
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds';E=R/'.cache/p6-full-closure/claude-integrated-review-pr48-20261105/current-main-integration-20261106/tools-remedy';F=E/'frozen';S=F/'source';m=json.loads((F/'manifest.json').read_text(encoding='utf-8'));sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def c(*args):return subprocess.check_output(args,cwd=W,encoding='utf-8').strip()
def identity():return ([n for n,v in m['files'].items() if sha(S/n)!=v]+([] if sha(F/'frozen.zip')==m['archive_sha256'] else ['ZIP'])+([] if c('git','rev-parse','HEAD')==m['head'] and not c('git','status','--porcelain') else ['HEAD_OR_INDEX']))
assert m['head']=='fc7b89a85433aeb59b8306036324763141340e92';assert not identity();index=c('git','ls-files','--stage');image=c('docker','image','inspect','trader-linux-test:c4c2f8cdce5c','--format','{{.Id}}');assert image=='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
def run(name):
 label='P6-CURRENT-FAILED-'+name.upper()+'-20261106';log=E/(name+'.linux.raw.log');assert not log.exists()
 with log.open('w',encoding='utf-8') as handle:r=subprocess.run([sys.executable,'-I','-B',str(S/'scripts/linux_gate.py'),'tool',name,'--label',label],cwd=S,stdout=handle,stderr=subprocess.STDOUT)
 path=S/'.cache/linux-gate'/label/'run-0001/summary.json';summary=json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
 record={'tool':name,'exit':r.returncode,'summary':summary,'log_sha256':sha(log),'source_held_after':not identity()};(E/(name+'.linux.terminal.json')).write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8');print(name,r.returncode,summary.get('verdict'),flush=True);return record
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:results=list(pool.map(run,['ruff-check','ruff-format','mypy']))
held=not identity() and c('git','ls-files','--stage')==index and c('docker','image','inspect','trader-linux-test:c4c2f8cdce5c','--format','{{.Id}}')==image
qualified=held and all(x['exit']==0 and x['summary'].get('verdict')=='GREEN' and x['source_held_after'] and x['summary'].get('machine')=='x86_64' and x['summary'].get('python')=='3.14.8' and x['summary']['steps']['snapshot']['files']==m['file_count'] and x['summary']['steps']['snapshot']['skipped']==0 for x in results)
(E/'FAILED3_TOOLS_TERMINAL.json').write_text(json.dumps({'head':m['head'],'identity_image_index_held':held,'results':results,'qualified_failed3_only':qualified,'prior_imports32_and_locks_reused':True,'phase_closed':False},indent=2)+'\n',encoding='utf-8');assert qualified,'Failed tools or source identity; stop dependent native'
selectors=json.loads((E.parent/'LEGACY_CURRENT_SELECTORS.json').read_text(encoding='utf-8'))['selectors'];extra='tests/unit/brain/test_record_v2.py::test_v2_brain_admin_records_the_plan_of_an_added_account_and_v1_stays_readable';assert extra not in selectors;selectors.append(extra)
assert len(selectors)==len(set(selectors));(E/'AFFECTED_SELECTORS.json').write_text(json.dumps(selectors,indent=2)+'\n',encoding='utf-8')
subprocess.run([sys.executable,'-I','-B','-X','utf8',str(R/'.cache/p6-full-closure/frozen_native.py'),'pytest',str(F),'P6-CURRENT-LEGACY-AFFECTED-TOOLS-20261106','A',*selectors],cwd=R,check=True);assert not identity()
print('FAILED_TOOLS3_AND_CURRENT_AFFECTED_TERMINAL',flush=True)
