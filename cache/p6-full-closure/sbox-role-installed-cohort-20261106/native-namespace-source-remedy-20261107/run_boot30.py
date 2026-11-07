from pathlib import Path
import hashlib,json,subprocess,sys
Q=Path(__file__).parent
W=Path(r'C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-arm-installed-role')
F=Q/'original-runner-frozen-55b51'
R=Path(r'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/frozen_native.py')
R_SHA='367ed6085bece8d8a01c89fabc2280d7f437d56a7c3cc57e2dea4b0bf1d05f7b'
selectors=(Q/'public-boot-kernel-remedy-v1/SELECTORS.txt').read_text(encoding='utf-8').splitlines()
before=json.loads((Q/'public-boot-kernel-remedy-v1/WORKTREE_BEFORE.json').read_text(encoding='utf-8'))
manifest=json.loads((F/'manifest.json').read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def guard():
 errors=[]
 if sha(R)!=R_SHA:errors.append('runner')
 if subprocess.check_output(['git','rev-parse','HEAD'],cwd=W).decode().strip()!=before['head']:errors.append('head')
 if hashlib.sha256(subprocess.check_output(['git','ls-files','--stage','-z'],cwd=W)).hexdigest()!=before['index_sha256']:errors.append('index')
 for name,digest in before['tracked_physical_sha256'].items():
  p=W/name
  if not p.is_file() or p.is_symlink() or sha(p)!=digest:errors.append('work:'+name)
 if sha(F/'frozen.zip')!=manifest['archive_sha256']:errors.append('archive')
 for name,digest in manifest['files'].items():
  p=F/'source'/name
  if not p.is_file() or p.is_symlink() or p.stat().st_nlink!=1 or sha(p)!=digest:errors.append('source:'+name)
 return errors
assert not guard()
completed=subprocess.run([sys.executable,'-I','-B',str(R),'pytest',str(F),'P6-PUBLIC-BOOT-DATA30-55B51-X86','A',*selectors],check=False)
after=guard()
result=F/'P6-PUBLIC-BOOT-DATA30-55B51-X86-result.json'
raw=json.loads(result.read_text(encoding='utf-8')) if result.is_file() else {}
report=raw.get('summary',{}).get('steps',{}).get('pytest-A',{}).get('report',{})
qualified=completed.returncode==0 and not after and raw.get('qualified') is True and report.get('outcomes')=={'passed':30}
(Q/'public-boot-kernel-remedy-v1/ORDINARY_QUALIFICATION.json').write_text(json.dumps({'exit':completed.returncode,'after':after,'expected_literal_cases':30,'actual_report':report,'qualified':qualified,'native_metadata_only':True,'root_authority_accepted':False,'role_accepted':False,'phase_accepted':False},indent=2)+'\n',encoding='utf-8')
raise SystemExit(0 if qualified else 1)
