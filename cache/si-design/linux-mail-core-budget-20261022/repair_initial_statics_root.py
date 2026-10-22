"""Repair draft style/type diagnostics only; preserve first raw static RED."""
import ast
from pathlib import Path

here=Path(__file__).resolve().parent
p=here/'source/tests/safebox/mail/test_core_budget.py'
text=p.read_text()
lines=text.splitlines(keepends=True)
offsets=[0]
for line in lines:
    offsets.append(offsets[-1]+len(line))
changes=[]
for node in ast.walk(ast.parse(text)):
    if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id in {'Attempt','Sent'}:
        names=['actor','urgent','template_id','condition_key']
        if node.func.id=='Sent':names.insert(0,'sent_utc_ns')
        assert len(node.args)==len(names) and not node.keywords
        node.keywords=[ast.keyword(arg=name,value=value) for name,value in zip(names,node.args,strict=True)]
        node.args=[]
        start=offsets[node.lineno-1]+node.col_offset
        end=offsets[node.end_lineno-1]+node.end_col_offset
        changes.append((start,end,ast.unparse(node)))
for start,end,new in sorted(changes,reverse=True):text=text[:start]+new+text[end:]
for original in ['count,expected','delta,expected','normal,urgent,expected','template,condition']:
    text=text.replace('"'+original+'"',str(tuple(original.split(','))))
text=text.replace('match="^mail budget facts refused$"','match=r"^mail budget facts refused$"')
for match in ["Attempt(actor='CORE', urgent=False, template_id='NORMAL', condition_key=None)","Attempt(actor=Actor.CORE, urgent=1, template_id='NORMAL', condition_key=None)"]:
    assert text.count(match)==1
    text=text.replace(match+',',match+',  # type: ignore[arg-type]',1)
ast.parse(text)
p.write_text(text,newline='\n')
print('Keyword-only metadata construction, literal parametrize tuples, two intentional wrong-type injection annotations; no oracle/limit/assertion changes.')
