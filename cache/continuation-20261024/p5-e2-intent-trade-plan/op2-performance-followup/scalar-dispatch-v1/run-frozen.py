from pathlib import Path
import json,hashlib,subprocess,sys,os,zipfile
r=Path('C:/Users/NSDAA/CRYPTO');d=r/'.cache/continuation-20261024/p5-e2-intent-trade-plan/op2-performance-followup/scalar-dispatch-v1';a=r/'.cache/continuation-20261024/linux-archives/P5-E2-SCALAR-DISPATCH-SOURCE-20261028'
read=lambda p:Path('//?/'+p.resolve().as_posix()).read_bytes()
sha=lambda p:hashlib.sha256(read(p)).hexdigest()
spec=json.loads(read(d/'native-spec.json'));ready=json.loads(read(d/'source-ready.json'));m=json.loads(read(a/'manifest.json'));files=m['files']
def proof():
 assert sha(a/'manifest.json')==ready['manifest_sha256'] and sha(a/'source.zip')==ready['ZIP']
 seen=set()
 for root,dirs,names in os.walk(a/'source'):
  dirs[:]=[x for x in dirs if x not in {'.cache','__pycache__','.pytest_cache','.mypy_cache','.ruff_cache'}]
  for n in names:
   p=Path(root)/n;q=p.relative_to(a/'source').as_posix();assert p.is_file() and not p.is_symlink() and q in files and sha(p)==files[q],q;seen.add(q)
 assert seen==set(files)
 with zipfile.ZipFile(a/'source.zip') as z:
  ns=[n for n in z.namelist() if not n.endswith('/')];assert set(ns)==set(files) and len(ns)==len(files)
  for n in ns:assert hashlib.sha256(z.read(n)).hexdigest()==files[n]
 return True
def image():return subprocess.run(['docker','image','inspect','trader-linux-test:c4c2f8cdce5c','--format','{{.Id}}'],check=True,capture_output=True,text=True,encoding='utf-8').stdout.strip()
assert image()=='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
assert proof();results=[]
for leg in ['A','B']:
 label='P5-E2-SCALAR-DISPATCH-'+leg+'-20261028';argv=[sys.executable,'-I','-B','-X','utf8',str(a/'source/scripts/linux_gate.py'),'pytest','--leg',leg,'--label',label,'--','-c','pyproject.toml',*spec['selectors']]
 with (d/('native-'+leg+'.log')).open('xb') as log:p=subprocess.run(argv,cwd=a/'source',stdout=log,stderr=subprocess.STDOUT,check=False)
 held=proof();assert image()=='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
 summary=a/'source/.cache/linux-gate'/label/'run-0001/summary.json';v=json.loads(read(summary));rpt=v['steps']['pytest-'+leg]['report'];passed=rpt['outcomes'].get('passed',0)
 problems=[]
 if p.returncode or v['verdict']!='GREEN' or v['findings']:problems.append('official process/verdict/findings')
 if rpt['exit_status'] or rpt['outcomes']!={'passed':passed} or passed<sum(spec['literal_test_functions'].values()) or rpt['deselected'] or rpt['failures'] or rpt['skips']:problems.append('nonpassing/missing cases')
 row={'leg':leg,'process_exit':p.returncode,'actual_passed':passed,'problems':problems,'source_before_after_held':held,'argv':argv,'summary_sha256':sha(summary),'raw_sha256':sha(d/('native-'+leg+'.log'))};results.append(row)
 (d/('native-'+leg+'-qualified.json')).write_text(json.dumps(row,indent=2)+'\n',encoding='utf-8');print(json.dumps(row),flush=True)
 assert not problems
(d/'native-qualified.json').write_text(json.dumps({'status':'GREEN_AFFECTED_ONLY','source_head':m['head'],'source_files':len(files),'ZIP':m['archive_sha256'],'source_ready_sha256':sha(d/'source-ready.json'),'helper_sha256':sha(Path(__file__)),'spec_sha256':sha(d/'native-spec.json'),'results':results,'whole_E2_or_phase_acceptance':False},indent=2)+'\n',encoding='utf-8')
