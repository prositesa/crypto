"""Preserve first static RED; narrow test typing and AST-identical source spelling."""
import ast
import hashlib
import json
import shutil
from pathlib import Path

HERE=Path(__file__).resolve().parent
history=HERE/"history/static-epoch1"
assert not history.exists()
shutil.copytree(HERE/"candidate",history/"candidate")
shutil.copyfile(HERE/"candidate-pins.json",history/"candidate-pins.json")
path=HERE/"candidate/tests/architecture/rules/clock.py"
raw=path.read_bytes();text=raw.decode("utf-8")
assignment=next(n for n in ast.parse(text).body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="_NATIVE_DURATION_SOURCE" for t in n.targets))
assert isinstance(assignment.value,ast.Constant) and isinstance(assignment.value.value,str)
lines=text.splitlines(keepends=True)
assert assignment.lineno==assignment.end_lineno
old=lines[assignment.lineno-1]
new='_NATIVE_DURATION_SOURCE = """'+assignment.value.value+'"""\n'
assert text.count(old)==1
fixed=text.replace(old,new,1)
assert ast.dump(ast.parse(text),include_attributes=False)==ast.dump(ast.parse(fixed),include_attributes=False)
path.write_bytes(fixed.encode("utf-8"))
path=HERE/"candidate/tests/safebox/test_duration.py"
text=path.read_bytes().decode("utf-8")
text=text.replace('from typing import Any\n','import threading\nfrom collections.abc import Callable\nfrom typing import Any\n',1)
assert text.count('_duration.threading')==5
text=text.replace('_duration.threading','threading')
assert text.count('assert _duration._wait_ns(')==2
text=text.replace('    assert _duration._wait_ns(duration) is None','    wait: Callable[[int], object] = _duration._wait_ns\n    assert wait(duration) is None',1)
text=text.replace('    assert _duration._wait_ns(0) is None','    wait: Callable[[int], object] = _duration._wait_ns\n    assert wait(0) is None',1)
text=text.replace('match="^vault duration must be native nanoseconds within five seconds$"','match=r"^vault duration must be native nanoseconds within five seconds$"')
ast.parse(text)
path.write_bytes(text.encode("utf-8"))
pins={p:hashlib.sha256((HERE/"candidate"/p).read_bytes()).hexdigest() for p in json.loads((HERE/"candidate-pins.json").read_bytes())}
(HERE/"candidate-pins.json").write_bytes((json.dumps(pins,indent=2)+"\n").encode())
(history/"repair-notes.json").write_bytes((json.dumps({"kind":"static-only first RED repair","clock_constant_wholeAST_exact":True,"native_production_source_unchanged":True,"NEWtest_typing_changes":"Direct stdlib threading module, typed same-function Callable alias retains isNone assertions; raw regex semantics unchanged.","functional_runs":0},indent=2)+"\n").encode())
print(json.dumps(pins))
