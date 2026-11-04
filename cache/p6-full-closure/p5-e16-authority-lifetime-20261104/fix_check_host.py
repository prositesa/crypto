import ast,hashlib,json,pathlib,subprocess
B=pathlib.Path('C:/Users/NSDAA/CRYPTO');W=pathlib.Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO');O=pathlib.Path(__file__).parent
source=W/'src/trader/sys/control/authority.py';s=source.read_text(encoding='utf-8')
a='''            if recovery_passed is not True or record.lva_id in self._voided:
                return False
            if record.consent_id in self._voided_consents or self._stop_live or self._emergency:
                return False
            if type(current_consent_id) is not str or current_consent_id != record.consent_id:
                return False
'''
b='''            if (
                recovery_passed is not True
                or record.lva_id in self._voided
                or record.consent_id in self._voided_consents
                or self._stop_live
                or self._emergency
                or type(current_consent_id) is not str
                or current_consent_id != record.consent_id
            ):
                return False
'''
assert s.count(a)==1
conditions=[n.test for n in ast.parse('def proof():\n'+a).body[0].body]
def flatten(n):return sum((flatten(v) for v in n.values),[]) if isinstance(n,ast.BoolOp) and isinstance(n.op,ast.Or) else [ast.dump(n)]
assert sum((flatten(n) for n in conditions),[])==flatten(ast.parse('def proof():\n'+b).body[0].body[0].test)
source.write_bytes(s.replace(a,b).encode('utf-8'))
p=W/'tests/unit/control/test_authority_lifetime.py';s=p.read_text(encoding='utf-8')
s=s.replace('from collections.abc import Mapping\n','from typing import TYPE_CHECKING\n')
marker='from threading import Event, Thread\n';assert s.count(marker)==1
insert='\nif TYPE_CHECKING:\n    from collections.abc import Mapping\n'
# Add the type-only block immediately before the first class/function/decorator.
tree=ast.parse(s);node=next(n for n in tree.body if isinstance(n,(ast.ClassDef,ast.FunctionDef)))
lines=s.splitlines(True);lines[node.lineno-1:node.lineno-1]=[insert+'\n'];s=''.join(lines)
tree=ast.parse(s);lines=s.splitlines(True);changes=[]
for n in ast.walk(tree):
    if isinstance(n,ast.Assert) and isinstance(n.test,ast.BoolOp) and isinstance(n.test.op,ast.And):
        assert n.msg is None
        indent=' '*n.col_offset
        raw=''.join(indent+'assert '+ast.get_source_segment(s,v)+'\n' for v in n.test.values)
        changes.append((n.lineno-1,n.end_lineno,raw))
for start,end,raw in sorted(changes,reverse=True):lines[start:end]=[raw]
s=''.join(lines).replace('except BaseException as error:', 'except BaseException as error:  # noqa: BLE001 -- Surface every worker failure in the owning test thread.')
p.write_bytes(s.encode('utf-8'))
(O/'ROOT-STATIC-REPAIR-PROOF.json').write_text(json.dumps({'restore_preconditions_exact_short_circuit_OR_order':True,'composite_assertions_split_all_conjuncts_retained':len(changes),'thread_failure_collection_retained':'narrow BLE001 rationale; no worker failure swallowed','first15style_failures_preserved':True,'native_unrun':True},indent=2),encoding='utf-8')
paths=['src/trader/sys/control/authority.py','tests/unit/control/test_authority_lifetime.py'];exe=str(B/'.venv/Scripts/python.exe');results={}
for path in paths:
    p=W/path;s=p.read_text(encoding='utf-8');r=subprocess.run([exe,'-I','-B','-m','ruff','format','--no-cache','--stdin-filename',path],cwd=W,input=s.encode('utf-8'),capture_output=True,check=True)
    assert ast.dump(ast.parse(s))==ast.dump(ast.parse(r.stdout.decode('utf-8')));p.write_bytes(r.stdout)
for name,args in [('ruff',['ruff','check','--no-cache',*paths]),('format',['ruff','format','--no-cache','--check',*paths]),('mypy',['mypy','--strict','--no-incremental','--cache-dir',str(O/'mypy-cache'),*paths])]:
    r=subprocess.run([exe,'-I','-B','-m',*args],cwd=W,capture_output=True);raw=r.stdout+r.stderr;(O/(name+'-second.log')).write_bytes(raw)
    results[name]=r.returncode;(O/'STATIC-SECOND.json').write_text(json.dumps(results),encoding='utf-8');print(name,r.returncode,raw.decode('utf-8',errors='replace')[:3000],flush=True)
    if r.returncode:raise SystemExit(r.returncode)
command=[exe,'-I','-B','-m','pytest','-q','-o','pythonpath='+W.as_posix(),'-o','addopts=','tests/unit/control/test_authority_lifetime.py']
r=subprocess.run(command,cwd=W,capture_output=True);raw=r.stdout+r.stderr;(O/'HOST-DATA-FIRST.log').write_bytes(raw)
(O/'HOST-DATA-FIRST.json').write_text(json.dumps({'exit':r.returncode,'raw_sha256':hashlib.sha256(raw).hexdigest(),'platform':'Windows pure DATA/threads, NOT native Linux or gate acceptance','argv':command},indent=2),encoding='utf-8');print('HOST DATA',r.returncode,raw.decode('utf-8',errors='replace')[-5000:],flush=True)
raise SystemExit(r.returncode)
