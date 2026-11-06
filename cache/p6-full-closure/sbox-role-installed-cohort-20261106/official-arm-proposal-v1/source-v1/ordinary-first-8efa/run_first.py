import hashlib,json,subprocess,sys
from pathlib import Path
BASE=Path(__file__).resolve().parent
TARGET=BASE/'FROZEN-8EFA'
WORK=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-arm-installed-role')
RUNNER=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/frozen_native.py')
selectors=(BASE/'SELECTORS.txt').read_text(encoding='utf-8').splitlines()
original=json.loads((BASE/'WORKTREE_BEFORE.json').read_text(encoding='utf-8'))
manifest=json.loads((TARGET/'manifest.json').read_text(encoding='utf-8'))
def guard():
    problems=[]
    if subprocess.check_output(['git','rev-parse','HEAD'],cwd=WORK,text=True).strip()!=original['head']:problems.append('HEAD')
    if hashlib.sha256(subprocess.check_output(['git','ls-files','--stage','-z'],cwd=WORK)).hexdigest()!=original['index_sha256']:problems.append('INDEX')
    for n,d in original['tracked_physical_sha256'].items():
        if not (WORK/n).is_file() or hashlib.sha256((WORK/n).read_bytes()).hexdigest()!=d:problems.append('WORK:'+n)
    physical={str(p.relative_to(TARGET/'source')).replace('\\','/') for p in (TARGET/'source').rglob('*') if p.is_file() and not p.relative_to(TARGET/'source').parts[0]=='.cache'}
    if physical!=set(manifest['files']):problems.append('FROZEN_FILE_SET')
    return problems
before=guard();assert not before,before
command=[sys.executable,'-I',str(RUNNER),'pytest',str(TARGET),'P6-ARM-CONTROL-ORDINARY-FIRST-8EFA','A',*selectors]
completed=subprocess.run(command,check=False)
after=guard()
(BASE/'QUALIFICATION.json').write_text(json.dumps({'runner_exit':completed.returncode,'before':before,'after':after,'source_head':original['head'],'archive_sha256':manifest['archive_sha256'],'frozen_git_files':manifest['file_count'],'selector_functions':len(selectors),'new_functions':42,'affected_old_functions':19,'ordinary_cache_evidence_retained':True,'pristine_root_admission_copy':False,'qualified':completed.returncode==0 and not after},indent=2)+'\n',encoding='utf-8')
raise SystemExit(completed.returncode if completed.returncode else 1 if after else 0)
