"""Exact original guard AST in stdlib DATA harness, never product import/owner proof."""
import ast
import copy
import hashlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer')
source=W/'src/trader/risk/native_paper.py'
tree=ast.parse(source.read_text(encoding='utf-8'))
cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='NativePaperWork')
original=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='check')
guard=next(n for n in original.body if isinstance(n,ast.If) and isinstance(n.test,ast.BoolOp))
metadata=copy.deepcopy(original)
metadata.body=metadata.body[:metadata.body.index(next(n for n in metadata.body if isinstance(n,ast.If)))+1]
metadata.decorator_list=[]
namespace={'InvalidCommit':ValueError,'asyncio':SimpleNamespace(current_task=lambda:None)}
exec(compile(ast.Module(body=[metadata],type_ignores=[]),str(source)+'[STDLIB_METADATA_ONLY]', 'exec'),namespace)
class DataWork:
    _issued=lambda self:None
    check=namespace['check']
namespace['NativePaperWork']=DataWork
clock=object();controller=SimpleNamespace(_clock=clock)
store=SimpleNamespace(_clock=clock,check_metadata=lambda:None)
expected=object();owner=SimpleNamespace(_closed=False,_store=store,_configuration=object(),_clock_controller=controller,_capture_root=lambda:expected)
work=DataWork()
work._owner=owner;work._consumed=False;work._backend=store;work._config=owner._configuration;work._clock=clock;work._controller=controller;work._before=expected;work._accounted_root=None;work._task=None
code=DataWork.check.__code__;lines=[]
mon=sys.monitoring;before=tuple(mon.get_tool(i) for i in range(6));tool=next(i for i in range(6) if before[i] is None)
mon.use_tool_id(tool,'exact-guard-line-metadata')
def seen(actual,line):
    assert actual is code
    lines.append(line)
results=[]
try:
    mon.register_callback(tool,mon.events.LINE,seen);mon.set_local_events(tool,code,mon.events.LINE)
    for mismatch in (False,True):
        owner._capture_root=(lambda:object()) if mismatch else (lambda:expected)
        lines.clear();raised=False
        try:work.check(caller=False)
        except ValueError as error:
            raised=True
            assert error.args==('native PAPER operation lifetime/root/task changed',)
        guard_lines=[n.lineno for n in guard.test.values]
        observed=[line for line in lines if line in guard_lines]
        old_overflow=len(observed)>10
        unique=list(dict.fromkeys(observed))
        results.append({'mismatch_DATA_only':mismatch,'raised_original_guard':raised,'all_line_events':list(lines),'guard_line_events':observed,'old_len10_overflow':old_overflow,'coalesced_guard_visits':unique,'coalesced_prefix':unique==guard_lines[:len(unique)],'new_unique_count':len(unique),'duplicate_count':len(observed)-len(unique)})
finally:
    mon.set_local_events(tool,code,0);mon.register_callback(tool,mon.events.LINE,None);mon.free_tool_id(tool);assert tuple(mon.get_tool(i) for i in range(6))==before
out=Path(__file__).with_name('HOST_EXACT_GUARD_LINE_REPETITION.json')
d={'grade':'HOST_STDLIB_EXACT_GUARD_METADATA_ONLY','python':sys.version,'actual_product_source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'guard_AST_sha256':hashlib.sha256(ast.dump(guard).encode()).hexdigest(),'source_guard_ast_preserved':'Original firstguard AST/line shape in DATA stubs only, no product imports/nativeauthority. Restafterfirstguard intentionallyoutsideharness.','results':results,'native_truth':'FE4overflowactualUNKNOWN with4starts/9events; no Rootpredicate inferred. Hostrepetition mayexplain observercounter but isnotnative3.14.8predicate proof.'}
out.write_text(json.dumps(d,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'sha256':hashlib.sha256(out.read_bytes()).hexdigest(),'results':results}))
