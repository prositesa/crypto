import ast
import hashlib
import json
from pathlib import Path
import zipfile

root=Path('C:/Users/NSDAA/CRYPTO')
parent=root/'.cache/continuation-20261024/linux-archives'
base=parent/'UID-PEER-INITIAL-CLOSE-REMEDY'
out=parent/'UID-PEER-LEG-A-CONTEXT-DIAGNOSTIC-V2'
out.mkdir(exist_ok=False);source=out/'source';source.mkdir()
manifest=json.loads((base/'manifest.json').read_text(encoding='utf-8'))
assert manifest['head']=='d4b680e834df99ea5768eb213dead469d03776de'
for name,sha in manifest['files'].items():
 data=(base/'source'/name).read_bytes();assert hashlib.sha256(data).hexdigest()==sha
 target=source/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
plugin='"""UNQUALIFIED passive diagnostic; never print messages, arguments or locals."""\nimport json\nimport pytest\n_observed = []\n\n@pytest.hookimpl(hookwrapper=True, tryfirst=True)\ndef pytest_runtest_makereport(item, call):\n    yield\n    try:\n        if call.excinfo is None or len(_observed) >= 8:\n            return\n        error = call.excinfo.value\n        chain = []\n        seen = set()\n        for _ in range(6):\n            if not isinstance(error, BaseException) or id(error) in seen:\n                break\n            seen.add(id(error))\n            cls = type(error)\n            module = type.__getattribute__(cls, "__module__")\n            name = type.__getattribute__(cls, "__name__")\n            safe = module == "builtins" or module == "sqlite3" or module.startswith("trader.") or module.startswith("trader_domain.")\n            chain.append({"type": (module + "." + name)[:120] if safe else "OTHER_EXCEPTION", "suppressed": bool(BaseException.__getattribute__(error, "__suppress_context__"))})\n            cause = BaseException.__getattribute__(error, "__cause__")\n            error = cause if isinstance(cause, BaseException) else BaseException.__getattribute__(error, "__context__")\n        _observed.append({"phase": call.when, "exception_types": chain})\n    except Exception:\n        _observed.append({"capture": "DIAGNOSTIC_CAPTURE_FAILED"})\n\ndef pytest_terminal_summary(terminalreporter):\n    try:\n        terminalreporter.write_line("UNQUALIFIED-SUPPRESSED-CONTEXT " + json.dumps(_observed, sort_keys=True))\n    except Exception:\n        try:\n            terminalreporter.write_line("UNQUALIFIED-SUPPRESSED-CONTEXT DIAGNOSTIC_REPORT_FAILED")\n        except Exception:\n            pass\n'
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
runner=runner.replace("assert tests, 'EMPTY_SELECTION'", "assert tests, 'EMPTY_SELECTION'\n"+"assert manifest.get('diagnostic_overlay', {}).get('authority') == 'UNQUALIFIED_DIAGNOSTIC_ONLY'\nassert tests == ['tests/unit/execution/test_native_oms_outcome.py::test_actual_sql_failure_rolls_back_order_h1_effects_and_all_financial_steps[fill]'], 'EXACT_FAILED_NODE_ONLY'\n")
ast.parse(runner)
(root/'.cache/continuation-20261024/run_uid_context_diag_leg_a_v2.py').write_bytes(runner.encode('utf-8'))
print(json.dumps({'out':str(out),'files':len(manifest['files']),'zip':manifest['archive_sha256'],'base2046_bytes_held':True,'diagnostic_only':True}))
