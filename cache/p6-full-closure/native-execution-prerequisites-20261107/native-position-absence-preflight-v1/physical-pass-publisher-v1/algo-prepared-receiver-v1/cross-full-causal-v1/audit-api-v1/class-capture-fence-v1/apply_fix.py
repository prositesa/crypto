"""Apply only Root ACK47671 original Source expectation capture and its same control."""
from pathlib import Path
import ast
import json

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WT=ROOT/'.claude/worktrees/p5-native-reconciliation-runtime'
Q=Path(__file__).parent
proposal=json.loads((Q/'PROP2.json').read_text(encoding='utf-8'))
aliases=proposal['precise_product_delta']['aliases_to_original_methods']
assert len(aliases)==29 and len(set(aliases.values()))==29
product=WT/'src/trader/sys/service/recon_runtime.py'
body=product.read_text(encoding='utf-8')
tree=ast.parse(body)
cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='NativeLocalStateSource')
check=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='_check')
before=ast.get_source_segment(body,check)
after=before
for name,alias in aliases.items():
    token='NativeLocalStateSource.'+name
    assert after.count(token)==1,(name,after.count(token))
    assert alias not in body
    after=after.replace(token,alias)
assert body.count(before)==1
body=body.replace(before,after)
body+='\n\n# Original class-defined producer functions, captured before any caller binding.\n'
body+='\n'.join(alias+' = NativeLocalStateSource.'+name for name,alias in aliases.items())+'\n'
compile(body,str(product),'exec')
product.write_text(body,encoding='utf-8',newline='\n')

test=WT/'tests/unit/service/test_native_recon_algo_receiver.py'
body=test.read_text(encoding='utf-8')
tree=ast.parse(body)
target='test_original_native_source_refuses_class_replaced_fill_capture_before_any_authority'
node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==target)
before=ast.get_source_segment(body,node)
after=before
replacements={
    'tmp_path: Path, monkeypatch: pytest.MonkeyPatch':'tmp_path: Path, monkeypatch: pytest.MonkeyPatch, method_name: str',
    'Original native Source causal control FIRST; no guard remedy/native result yet.':'Original native Source binding control: healthy baseline, then one class replacement.',
    'original = NativeLocalStateSource.capture_fills':'original = getattr(NativeLocalStateSource, method_name)',
    '        def substituted(*_args: object, **_kwargs: object) -> None:\n':'        calls: list[bool] = []\n\n        def substituted(*_args: object, **_kwargs: object) -> None:\n            calls.append(True)\n',
    'changed.setattr(NativeLocalStateSource, "capture_fills", substituted)':'changed.setattr(NativeLocalStateSource, method_name, substituted)',
    'assert NativeLocalStateSource.capture_fills is not original':'assert getattr(NativeLocalStateSource, method_name) is not original',
    '                    source._check()\n':'                    source._check()\n                assert calls == []\n',
    'assert NativeLocalStateSource.capture_fills is original':'assert getattr(NativeLocalStateSource, method_name) is original',
}
for old,new in replacements.items():
    assert after.count(old)==1,(old,after.count(old))
    after=after.replace(old,new)
decorator='@pytest.mark.parametrize(\n    "method_name",\n    [\n'
decorator+=''.join('        '+repr(name)+',\n' for name in aliases)
decorator+='    ],\n)\n'
assert body.count(before)==1
body=body.replace(before,decorator+after)
compile(body,str(test),'exec')
test.write_text(body,encoding='utf-8',newline='\n')

agents=WT/'AGENTS.md'
body=agents.read_text(encoding='utf-8')
marker='- Live coordination between assistants (user'
assert body.count(marker)==1 and '(59)' not in body
lesson='''  (59) A native binding fence compares each bound operation with the original function captured from
  its defining module before caller construction. Comparing it with the current class attribute lets
  class replacement change both sides. Freeze every operand in that same closed binding census, preserve
  the existing owner and check order, and test the healthy binding plus each affected replacement without
  executing the donated callback.
'''
agents.write_text(body.replace(marker,lesson+marker),encoding='utf-8',newline='\n')
print('Applied exact29 original Source expectations, same native control29 variants, reserved Rule59')
