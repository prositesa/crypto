import ast,hashlib,json,pathlib,subprocess
B=pathlib.Path('C:/Users/NSDAA/CRYPTO');W=pathlib.Path('C:/Users/NSDAA/.codex/worktrees/p5-audit-close/CRYPTO');O=pathlib.Path(__file__).parent
p=W/'tests/unit/service/test_control_runtime.py';s=p.read_text(encoding='utf-8');tree=ast.parse(s);lines=s.splitlines(True);changes=[]
for n in ast.walk(tree):
    if isinstance(n,ast.Assert) and isinstance(n.test,ast.BoolOp) and isinstance(n.test.op,ast.And):
        assert n.msg is None;raw=''.join(' '*n.col_offset+'assert '+ast.get_source_segment(s,v)+'\n' for v in n.test.values);changes.append((n.lineno-1,n.end_lineno,raw))
for start,end,raw in sorted(changes,reverse=True):lines[start:end]=[raw]
s=''.join(lines);assert s.count('with pytest.raises(OSError):')==1;s=s.replace('with pytest.raises(OSError):','with pytest.raises(FileNotFoundError):');p.write_bytes(s.encode('utf-8'))
(O/'ROOT-STYLE-COMPANION-PROOF.json').write_text(json.dumps({'all_conjuncts_split_retained':len(changes),'source_asserts_replaced_with_explicit_closed_failure':2,'custody_rename_oracle_strengthened':'FileNotFoundError at original path lstat, after same directory rename; original OSError broader','no_payload_or_scope_cut':True},indent=2),encoding='utf-8')
paths=['src/trader/sys/service/control_runtime.py','tests/unit/service/test_control_runtime.py'];exe=str(B/'.venv/Scripts/python.exe');results={}
for path in paths:
    p=W/path;s=p.read_text(encoding='utf-8');r=subprocess.run([exe,'-I','-B','-m','ruff','format','--no-cache','--stdin-filename',path],cwd=W,input=s.encode('utf-8'),capture_output=True,check=True);assert ast.dump(ast.parse(s))==ast.dump(ast.parse(r.stdout.decode('utf-8')));p.write_bytes(r.stdout)
for name,args in [('ruff',['ruff','check','--no-cache',*paths]),('format',['ruff','format','--no-cache','--check',*paths]),('mypy',['mypy','--strict','--no-incremental','--cache-dir',str(O/'mypy-cache'),*paths])]:
    r=subprocess.run([exe,'-I','-B','-m',*args],cwd=W,capture_output=True);raw=r.stdout+r.stderr;(O/(name+'-adoption-second.log')).write_bytes(raw);results[name]=r.returncode;(O/'STATIC-ADOPTION-SECOND.json').write_text(json.dumps(results),encoding='utf-8');print(name,r.returncode,raw.decode('utf-8',errors='replace')[:3500],flush=True)
    if r.returncode:raise SystemExit(r.returncode)
