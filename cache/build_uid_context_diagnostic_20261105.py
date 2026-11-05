import ast
import hashlib
import json
from pathlib import Path
import zipfile

root=Path('C:/Users/NSDAA/CRYPTO')
parent=root/'.cache/continuation-20261024/linux-archives'
base=parent/'UID-PEER-INITIAL-CLOSE-REMEDY'
out=parent/'UID-PEER-LEG-A-CONTEXT-DIAGNOSTIC'
out.mkdir(exist_ok=False);source=out/'source';source.mkdir()
manifest=json.loads((base/'manifest.json').read_text(encoding='utf-8'))
assert manifest['head']=='d4b680e834df99ea5768eb213dead469d03776de'
for name,sha in manifest['files'].items():
 data=(base/'source'/name).read_bytes();assert hashlib.sha256(data).hexdigest()==sha
 target=source/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
plugin='''"""UNQUALIFIED passive diagnostic; never print messages, arguments or locals."""
import json
_observed = []

def pytest_runtest_makereport(item, call):
    if call.excinfo is None:
        return None
    error = call.excinfo.value
    chain = []
    seen = set()
    for _ in range(6):
        if not isinstance(error, BaseException) or id(error) in seen:
            break
        seen.add(id(error))
        cls = type(error)
        module = type.__getattribute__(cls, "__module__")
        name = type.__getattribute__(cls, "__name__")
        safe = module == "builtins" or module == "sqlite3" or module.startswith("trader.") or module.startswith("trader_domain.")
        chain.append({"type": (module + "." + name)[:120] if safe else "OTHER_EXCEPTION", "suppressed": bool(BaseException.__getattribute__(error, "__suppress_context__"))})
        cause = BaseException.__getattribute__(error, "__cause__")
        error = cause if isinstance(cause, BaseException) else BaseException.__getattribute__(error, "__context__")
    _observed.append({"phase": call.when, "exception_types": chain})
    return None

def pytest_terminal_summary(terminalreporter):
    terminalreporter.write_line("UNQUALIFIED-SUPPRESSED-CONTEXT " + json.dumps(_observed, sort_keys=True))
'''
ast.parse(plugin)
name='scripts/uid_failure_context_diag.py';(source/name).write_bytes(plugin.encode('utf-8'))
manifest['files'][name]=hashlib.sha256((source/name).read_bytes()).hexdigest()
archive=out/'source.zip'
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
 for path in manifest['files']:z.writestr(path,(source/path).read_bytes())
manifest['archive_sha256']=hashlib.sha256(archive.read_bytes()).hexdigest()
manifest['diagnostic_overlay']={'base_committed_head':manifest['head'],'all_original_2046_bytes_held':True,'added_only':[name],'pure_committed_source':False,'authority':'UNQUALIFIED_DIAGNOSTIC_ONLY','instrumentation':'passive pytest reporting; exception TYPE only; no native wrappers, return/assertion/budget changes','original_failed_leg':'A','prior_nonreproduction_leg':'B'}
(out/'manifest.json').write_bytes(json.dumps(manifest,indent=2).encode('utf-8'))
runner=(root/'.cache/continuation-20261024/run_pinned_linux.py').read_text(encoding='utf-8')
old="'pytest', '--leg', 'B', '--label', label, '--', *tests"
assert runner.count(old)==1
runner=runner.replace(old,"'pytest', '--leg', 'A', '--label', label, '--', '-p', 'scripts.uid_failure_context_diag', *tests")
runner=runner.replace("result = {'head': manifest['head'],", "result = {'diagnostic_only': True, 'phase_accepted': False, 'head': manifest['head'],")
ast.parse(runner)
(root/'.cache/continuation-20261024/run_uid_context_diag_leg_a.py').write_bytes(runner.encode('utf-8'))
print(json.dumps({'out':str(out),'files':len(manifest['files']),'zip':manifest['archive_sha256'],'base2046_bytes_held':True,'diagnostic_only':True}))
