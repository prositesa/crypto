from pathlib import Path
import ast
import hashlib
import json

ROOT=Path('C:/Users/NSDAA/CRYPTO'); Q=Path(__file__).resolve().parent
p=ROOT/'.cache/p6-full-closure/native-import-proc-view-20261107/run_data26.py'
t=p.read_text(encoding='utf-8')
replacements={
 "import json\n":"import json\nimport os\nimport stat\n",
 "WORK=ROOT/'.claude/worktrees/p6-native-import-proc-view'":"WORK=ROOT/'.claude/worktrees/p5-native-channel-scope'",
 "FROZEN=Q/'frozen-25d3'":"FROZEN=Q/'frozen-68855'",
 "HEAD='25d3c0027dd8cb5a1088960f42a336d6315e3a43'":"HEAD='688551d9d660cd3e423a9e6c5fb2378e7126cfac'",
 "LABEL='P6-IMPORT-PROC-DATA26-25D3-A'":"LABEL='P5-CHANNEL-SCOPE4-68855-B'",
 "(Q/'DATA26_SELECTORS.txt')":"(Q/'SELECTORS.txt')",
 "LABEL,'A',*SELECTORS":"LABEL,'B',*SELECTORS",
 "get('pytest-A',{})":"get('pytest-B',{})",
 "{'passed':26}":"{'passed':4}",
 "'expected_cases':26":"'expected_cases':4",
 "'QUALIFIED_FOCUSED_PUBLIC_METADATA_ONLY'":"'QUALIFIED_FOCUSED_ARCHITECTURE_COMPONENT_ONLY'",
 "Q/'DATA26_RUN_STARTED.json'":"Q/'RUN_STARTED.json'",
 "Q/'DATA26_RESULT.json'":"Q/'RESULT.json'",
}
for a,b in replacements.items():
    expected=2 if a in {"'expected_cases':26","Q/'DATA26_RUN_STARTED.json'"} else 1
    assert t.count(a)==expected,(a,t.count(a))
    t=t.replace(a,b)
old="    return errors\n"
assert t.count(old)==1
extra='''    actual=set()
    pruned={'.git','.venv','.cache','_wf','.pytest_cache','.hypothesis','.import_linter_cache','__pycache__','.mypy_cache','.ruff_cache'}
    for parent,dirs,files in os.walk(WORK,followlinks=False):
        keep=[]
        for name in dirs:
            if name in pruned: continue
            path=Path(parent)/name
            if path.is_symlink() or path.is_junction(): errors.append('redirected source directory')
            keep.append(name)
        dirs[:]=keep
        for name in files:
            path=Path(parent)/name; relative=path.relative_to(WORK).as_posix()
            if relative=='.git': continue
            info=path.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or path.is_symlink(): errors.append('nonregular source: '+relative)
            actual.add(relative)
    if actual!=set(MANIFEST['files']):errors.append('all physical source set')
    return errors
'''
t=t.replace(old,extra)
ast.parse(t)
out=Q/'run_once.py'; assert not out.exists(); out.write_bytes(t.encode('utf-8'))
(Q/'RUNNER_BINDING.json').write_text(json.dumps({'caller_sha256':hashlib.sha256(out.read_bytes()).hexdigest(),'original_runner_sha256':'367ed6085bece8d8a01c89fabc2280d7f437d56a7c3cc57e2dea4b0bf1d05f7b','head':'688551d9d660cd3e423a9e6c5fb2378e7126cfac','selection':'Four literal actual-source scope/unused-grant/runtime and new fixed-context tests','before_after':'Original native runner plus independent HEAD/index/all physical source set/bytes/frozen bytes/ZIP/caller guards, own CID images and final own-label absence','cases':4,'phase_accepted':False},indent=2)+'\n',encoding='utf-8')
print(hashlib.sha256(out.read_bytes()).hexdigest())
