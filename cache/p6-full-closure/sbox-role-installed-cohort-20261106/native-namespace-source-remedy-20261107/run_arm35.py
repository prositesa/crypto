from pathlib import Path
import hashlib,json,subprocess,sys
Q=Path(__file__).parent
W=Path(r'C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-arm-installed-role')
F=Q/'original-runner-frozen-859dd'
R=Path(r'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/frozen_router.py')
R_SHA='b5af3e32bcdfb91b0171f594209e499ff242c3dbb5ceb85368885d7b55974d76'
M=json.loads((F/'manifest.json').read_text(encoding='utf-8'))
HEAD='859dd2cfff3fb5925b99cfb1a58686af33fd8a19'
LABEL='P6-NAMESPACE-AFFECTED35-859DD-ARM'
selectors=(Q/'selectors-source-preflight.txt').read_text(encoding='utf-8').splitlines()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(*a):return subprocess.check_output(['git',*a],cwd=W)
index=git('ls-files','--stage','-z')
def guard():
 errors=[]
 if sha(R)!=R_SHA:errors.append('original wrapper')
 if git('rev-parse','HEAD').decode().strip()!=HEAD:errors.append('head')
 if git('status','--porcelain'):errors.append('status')
 if git('ls-files','--stage','-z')!=index:errors.append('index')
 if sha(F/'frozen.zip')!=M['archive_sha256']:errors.append('ZIP')
 for base in (W,F/'source'):
  for name,pin in M['files'].items():
   p=base/name
   if not p.is_file() or p.is_symlink() or p.stat().st_nlink!=1 or sha(p)!=pin:errors.append(str(base)+':'+name)
 return errors
before=guard();assert not before,before
(Q/'ARM35_BEFORE.json').write_text(json.dumps({'head':HEAD,'index_sha256':hashlib.sha256(index).hexdigest(),'original_wrapper_sha256':R_SHA,'before':before,'expected_snapshot':2408,'expected_full_git':2409,'literal_cases':35,'phase_accepted':False},indent=2)+'\n',encoding='utf-8')
completed=subprocess.run([sys.executable,'-I','-B',str(R),str(W),str(F),LABEL,*selectors],check=False)
after=guard()
raw_path=F/(LABEL+'-router-result.json')
raw=json.loads(raw_path.read_text(encoding='utf-8')) if raw_path.is_file() else {}
(Q/'ARM35_OUTER_QUALIFICATION.json').write_text(json.dumps({'raw_original_exit':completed.returncode,'raw_original_qualified':raw.get('qualified'),'after':after,'raw_result_path':str(raw_path),'source_head':HEAD,'literal_cases':35,'no_raw_receipt_rewrite':True,'source_projection_review_may_be_required':True,'root_role_accepted':False,'phase_accepted':False},indent=2)+'\n',encoding='utf-8')
raise SystemExit(completed.returncode if completed.returncode else 1 if after else 0)
