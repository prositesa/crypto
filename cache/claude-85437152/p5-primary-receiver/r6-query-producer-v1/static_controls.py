"""Static controls and selector audit; does not import any product/test module."""
from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys

E=Path(__file__).parent
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1')
ruff=Path('C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe')
label=sys.argv[1]
paths={
    'src/trader/sys/service/paper_protection_source.py':E/'pps-receiver-candidate/src/trader/sys/service/paper_protection_source.py',
    'tests/unit/service/test_native_paper_receiver_reads.py':E/'pps-receiver-candidate/tests/unit/service/test_native_paper_receiver_reads.py',
    'tests/unit/service/test_native_paper_query_journal.py':E/'tests-candidate/tests/unit/service/test_native_paper_query_journal.py',
    'tests/unit/service/test_native_paper_query_lifecycle.py':E/'tests-candidate/tests/unit/service/test_native_paper_query_lifecycle.py',
}
snapshot=E/label
snapshot.mkdir(exist_ok=False)
rows=[]
for name,p in paths.items():
    before=p.read_bytes()
    original=snapshot/name
    original.parent.mkdir(parents=True,exist_ok=True)
    original.write_bytes(before)
    if name.startswith('tests/'):
        order=subprocess.run([str(ruff),'check','--select','I','--fix','--stdin-filename',str(W/name),'-'],input=before,capture_output=True,check=True,cwd=W)
        fmt=subprocess.run([str(ruff),'format','--stdin-filename',str(W/name),'-'],input=order.stdout,capture_output=True,check=True,cwd=W)
        p.write_bytes(fmt.stdout)
    data=p.read_bytes()
    tree=ast.parse(data.decode('utf-8'))
    functions=[node.name for node in tree.body if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name.startswith('test_')]
    for node in ast.walk(tree):
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize' and node.args:
            try: values=ast.literal_eval(node.args[0])
            except (ValueError,TypeError): continue
            names=values.split(',') if isinstance(values,str) else values
            if any(name.strip()=='request' for name in names):
                raise SystemExit('reserved pytest request parameter: '+name)
    check=subprocess.run([str(ruff),'check','--output-format','json','--stdin-filename',str(W/name),'-'],input=data,capture_output=True,check=False,cwd=W)
    fmtcheck=subprocess.run([str(ruff),'format','--check','--stdin-filename',str(W/name),'-'],input=data,capture_output=True,check=False,cwd=W)
    rows.append({'path':name,'sha256':hashlib.sha256(data).hexdigest(),'ruff_exit':check.returncode,'format_exit':fmtcheck.returncode,'findings':json.loads(check.stdout),'selectors':[name+'::'+fn for fn in functions]})
(E/(label+'.json')).write_text(json.dumps(rows,indent=2)+'\n',encoding='utf-8')
print(json.dumps(rows,indent=2))
raise SystemExit(int(any(row['ruff_exit'] or row['format_exit'] for row in rows)))
