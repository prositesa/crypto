from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
coord=root/'docs/HANDOFF.md'
raw=coord.read_bytes()
text=raw.decode('utf-8')
anchor='## Now (current entries only; 2026-11-04)\n'
assert text.count(anchor)==1
entry='\n- **P5 E11 existing report-wait key promotion CLAIM (ROOT01a187fc / win-naji):** Asyncfinancialowner preflight found exec.report_wait_ms remainsdeferred/unusableinactualSettings. P5a370E11 expresslymovesexistingH/8000default fromdeferred (EX-03belowshimdeadline); no inventedbudget/policy. Exclusivekeys.py/deferred.py/newconfigtest+integerpropertyDATA tuple lease; genuinekeypromotionONLY, asyncowner separatedependency. NEXTactualstrict registry/AIreach/typedpositiveoverride/nativegate/SAMEreview; no operational/phaseclaim.\n'
text=text.replace(anchor,anchor+entry,1)
anchor='| Task | Machine | State |\n|---|---|---|\n'
text=text.replace(anchor,anchor+'| P5 E11 report wait key promotion | ROOT01a187fc / win-naji | ExistingH/8000report_wait promoted fromdeferred for actualSettings dependency; focusedtyped/AIreachchecks/static/native/review/gatesOPEN. |\n',1)
assert coord.read_bytes()==raw
coord.write_text(text,encoding='utf-8',newline='\n')
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=root,check=True)
subprocess.run(['git','commit','-m','docs: claim existing execution report wait key promotion'],cwd=root,check=True)
subprocess.run(['git','push','origin','main'],cwd=root,check=True)
work=Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO')
assert subprocess.check_output(['git','status','--porcelain'],cwd=work)==b''
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=work,text=True).strip()=='29b4734e5d91f045979284836481c21622a1f90a'
subprocess.run(['git','switch','-c','codex/p5-report-wait-key','main'],cwd=work,check=True)
out=root/'.cache/p6-full-closure/p5-report-wait-key-20261104'
out.mkdir(exist_ok=False)
names=['src/trader/config/keys.py','src/trader/config/deferred.py','tests/unit/config/test_properties.py']
before={}
for name in names:
    data=(work/name).read_bytes()
    before[name]=hashlib.sha256(data).hexdigest()
    (out/('before-'+Path(name).name)).write_bytes(data)
path=work/names[0]
text=path.read_text(encoding='utf-8')
anchor='# E5 promotes existing EX-15/16/18 defaults; values remain H, AI reach NEVER.\n'
assert text.count(anchor)==1
text=text.replace(anchor,'# E11 promotes the existing EX-03 wait; native publication may finish after a caller timeout.\nEXEC_REPORT_WAIT_MS: Final = int_key(\n    "exec.report_wait_ms",\n    default=8000,\n    source="EXECUTION EX-03; P5 E11: report caller wait below shim deadline, not transaction rollback",\n)\nPHASE_5_REPORT_KEYS: Final[tuple[AnyKey, ...]] = (EXEC_REPORT_WAIT_MS,)\n\n'+anchor,1)
anchor='    *PHASE_5_ENTRY_KEYS,\n'
assert text.count(anchor)==1
text=text.replace(anchor,anchor+'    *PHASE_5_REPORT_KEYS,\n',1)
path.write_text(text,encoding='utf-8',newline='\n')
path=work/names[1]
text=path.read_text(encoding='utf-8')
old='    *_rows(\n        _PHASE_EXEC,\n        f"{_EX13}, EX-03 (the report wait stays below the shim deadline)",\n        ("exec.report_wait_ms", 8000),\n    ),\n'
assert text.count(old)==1
path.write_text(text.replace(old,'',1),encoding='utf-8',newline='\n')
path=work/names[2]
text=path.read_text(encoding='utf-8')
anchor='    "exec.journal.db_timeout_ms",  # P5 E5: EXECUTION EX-16 (milliseconds)\n'
assert text.count(anchor)==1
path.write_text(text.replace(anchor,'    "exec.report_wait_ms",  # P5 E11: existing EX-03 caller report wait (milliseconds)\n'+anchor,1),encoding='utf-8',newline='\n')
name='tests/unit/config/test_report_wait_key.py'
names.append(name)
assert not (work/name).exists()
(work/name).write_text('''"""The existing E11 report wait is a HUMAN setting, never a transaction deadline."""

import pytest

from trader.config import ConfigError, default_registry
from trader.config.deferred import DEFERRED_KEYS
from trader.config.keys import EXEC_REPORT_WAIT_MS
from trader.config.vocab import AiReach, KeyClass


def test_original_wait_is_registered_once_and_remains_human_only() -> None:
    registry = default_registry()
    key = registry.resolve("exec.report_wait_ms")
    assert key is EXEC_REPORT_WAIT_MS
    assert key.default.value == 8000
    assert key.cls is KeyClass.H
    assert "EX-03" in key.source and "P5 E11" in key.source
    assert key.name not in {row.name for row in DEFERRED_KEYS}
    rule = registry.rule_for(key.name)
    assert rule is not None and rule.ai_reach is AiReach.NEVER
    with pytest.raises(ConfigError):
        registry.check_ai_read(key.name)
    with pytest.raises(ConfigError):
        registry.check_ai_write(key.name, tool="set_config", role="RISK_GOVERNOR")


@pytest.mark.parametrize("wire", ["true", "1.0", '\\"1\\"', "0", "-1", "null"])
def test_wait_refuses_wrong_kinds_and_nonpositive_values(wire: str) -> None:
    registry = default_registry()
    with pytest.raises(ConfigError):
        registry.parse_value(EXEC_REPORT_WAIT_MS, wire)


@pytest.mark.parametrize("value", [1, 8000, 40_000])
def test_positive_human_override_is_not_silently_replaced_by_default(value: int) -> None:
    assert default_registry().parse_value(EXEC_REPORT_WAIT_MS, str(value)) == value
''',encoding='utf-8',newline='\n')
python=str(root/'.venv/Scripts/python.exe')
checks=[]
for mode in [('ruff','check','--no-cache'),('ruff','format','--no-cache','--check'),('mypy','--cache-dir',str(out/'mypy-cache'))]:
    result=subprocess.run([python,'-I','-m',*mode,*names],cwd=work,capture_output=True,text=True,encoding='utf-8',check=False)
    (out/f'static-{len(checks)}.log').write_text(result.stdout+result.stderr,encoding='utf-8')
    checks.append({'command':mode,'exit':result.returncode})
    if result.returncode:
        break
proof={'scope':'P5a370E11 existing report_wait_ms8000 classH promotion, no transaction timeout','before':before,'files':{name:hashlib.sha256((work/name).read_bytes()).hexdigest() for name in names},'checks':checks,'native':'NEXT','phase_closed':False}
(out/'SOURCE-STATIC.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
assert len(checks)==3 and all(item['exit']==0 for item in checks),checks
print(json.dumps(proof))
