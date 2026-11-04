import pathlib,hashlib,json,subprocess
W=pathlib.Path('C:/Users/NSDAA/.codex/worktrees/p5-audit-close/CRYPTO')
O=pathlib.Path(__file__).parent
paths=['src/trader/sys/service/control_fallback.py','tests/unit/service/test_control_fallback.py','tests/unit/service/test_control_fallback_temp_failure.py']
before={p:hashlib.sha256((W/p).read_bytes()).hexdigest() for p in paths}
def update(p, changes):
    f=W/p;s=f.read_text(encoding='utf-8')
    for a,b in changes:
        assert s.count(a)==1,(p,a)
        s=s.replace(a,b)
    f.write_text(s,encoding='utf-8')
update(paths[0],[('from collections.abc import Mapping\n',''),('if TYPE_CHECKING:\n','if TYPE_CHECKING:\n    from collections.abc import Mapping\n\n'),('                assert self._head is not None','                if self._head is None:\n                    raise SinkFailureError("CONTROL_FALLBACK_UNAVAILABLE")')])
update(paths[1],[('canonical_bytes, loads_strict','loads_strict'),('    from pathlib import Path\n    from collections.abc import Iterator','    from collections.abc import Iterator\n    from pathlib import Path'),('    assert receipt.outcome.fallback_noted and not receipt.outcome.audited','    assert receipt.outcome.fallback_noted\n    assert not receipt.outcome.audited'),('    assert not state.live_authorized and state.lva is None','    assert not state.live_authorized\n    assert state.lva is None'),('    "action,payload,actor",','    ("action", "payload", "actor"),'),('match="core.db unreadable"','match=r"core\.db unreadable"'),('    assert waited == pid and os.waitstatus_to_exitcode(status) == -int(signal.SIGKILL)','    assert waited == pid\n    assert os.waitstatus_to_exitcode(status) == -int(signal.SIGKILL)')])
update(paths[2],[('import pytest\n\n',''),('from tests.unit.service.test_control_fallback import storage as storage','from tests.unit.service.test_control_fallback import storage as storage  # noqa: PLC0414 -- Register the exact real-storage fixture.'),('from trader.execution.ejournal import EmergencyJournal\n',''),('    from os import PathLike\n','    from os import PathLike\n\n    import pytest\n\n    from trader.execution.ejournal import EmergencyJournal\n'),('    assert not state.live_authorized and not receipt.outcome.fallback_noted','    assert not state.live_authorized\n    assert not receipt.outcome.fallback_noted')])
(O/'STATIC-REPAIR-SOURCE.json').write_text(json.dumps({'before':before,'after':{p:hashlib.sha256((W/p).read_bytes()).hexdigest() for p in paths},'known_major_remains_unfixed':True,'assertions_split_not_removed':True,'causal_native_unrun':True},indent=2)+'\n',encoding='utf-8')
exe='C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe'
for name,args in [('ruff',['ruff','check','--no-cache',*paths]),('format',['ruff','format','--check',*paths]),('mypy',['mypy','--strict','--no-incremental',*paths])]:
    r=subprocess.run([exe,'-I','-B','-m',*args],cwd=W,capture_output=True)
    (O/f'{name}-second.log').write_bytes(r.stdout+r.stderr)
    print(name,r.returncode,(r.stdout+r.stderr).decode('utf-8',errors='replace')[:4500])
    if r.returncode:raise SystemExit(r.returncode)
