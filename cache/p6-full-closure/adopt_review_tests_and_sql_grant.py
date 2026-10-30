from pathlib import Path
import ast, hashlib, json, subprocess
root=Path('C:/Users/NSDAA/CRYPTO'); repo=root/'.claude/worktrees/wf_9d669769-6a3-9'; out=root/'.cache/p6-full-closure/parallel-closure-20261030/review-repair-claims'; out.mkdir(exist_ok=True)
test=repo/'tests/safebox/test_charter.py'; pin=hashlib.sha256(test.read_bytes()).hexdigest(); assert pin=='4c4a74eb1f2f07034afa49eaa6fa648cc7b1a04eea9ca4581b7ba406052d90a0'
assert hashlib.sha256((repo/'src/trader_safebox/consent/charter.py').read_bytes()).hexdigest()=='4feeb6f3a624765ef1624f19976cf9f9951acb9ca5413f52e1b3411f9b613114'
mf=repo/'src/trader_safebox/data/MANIFEST.toml'; before=mf.read_text(encoding='utf-8'); old='e1f80addce204a655d9430cf559751b6685815cc0ce119fff85493357c443693'; assert before.count(old)==1; mf.write_text(before.replace(old,pin,1),encoding='utf-8',newline='\n')
scope=repo/'tests/architecture/rules/scope_sb.py'; oldscope=scope.read_text(encoding='utf-8'); (out/'scope_sb-before.py').write_text(oldscope,encoding='utf-8',newline='\n')
lines=oldscope.splitlines(); tree=ast.parse(oldscope)
grant=next(n for n in tree.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='SB_GRANTS')
addition='''    Grant(
        "src/trader_safebox/ledger.py",
        "SCOPE-STREAM",
        "literal 'DELETE'",
        SB_PLAN + " SI7; 4.8 same sbox.db transaction",
        "Closed local SQL mutation verb in LedgerTransaction.change; no venue route or IO.",
    ),'''.splitlines()
lines[grant.end_lineno-1:grant.end_lineno-1]=addition; text='\n'.join(lines)+'\n'
anchor='    ("src/trader_safebox/gate/portal.py", "SCOPE-CRED", "imports cryptography"),\n'; assert text.count(anchor)==1
row='("src/trader_safebox/ledger.py", "SCOPE-STREAM", "literal \'DELETE\'")'
text=text.replace(anchor,anchor+'    '+row+',\n',1); scope.write_text(text,encoding='utf-8',newline='\n')
trip=repo/'tests/architecture/test_tripwires.py'; oldtrip=trip.read_text(encoding='utf-8'); anchor='        ("src/trader_safebox/gate/portal.py", "SCOPE-CRED", "imports cryptography"),\n'; assert oldtrip.count(anchor)==1; newtrip=oldtrip.replace(anchor,anchor+'        '+row+',\n',1); trip.write_text(newtrip,encoding='utf-8',newline='\n')
def calls(s): return [ast.dump(n,include_attributes=False) for n in ast.walk(ast.parse(s)) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='Grant']
assert calls(text)[:-1]==calls(oldscope)
old_functions={n.name:ast.dump(n,include_attributes=False) for n in ast.parse(oldtrip).body if isinstance(n,ast.FunctionDef)}; new_functions={n.name:ast.dump(n,include_attributes=False) for n in ast.parse(newtrip).body if isinstance(n,ast.FunctionDef)}
assert {k for k in old_functions if old_functions[k]!=new_functions[k]}=={'test_the_safe_box_adds_exactly_its_pinned_restricted_grants'}
checks=[]
for args in (('check','--no-cache'),('format','--check')):
 d=subprocess.run([str(root/'.venv/Scripts/python.exe'),'-m','ruff',*args,str(scope),str(trip)],cwd=repo,capture_output=True,text=True,encoding='utf-8'); checks.append({'args':args,'exit':d.returncode,'stdout':d.stdout,'stderr':d.stderr}); (out/'static.json').write_text(json.dumps(checks,indent=2)+'\n',encoding='utf-8',newline='\n'); assert d.returncode==0,(d.stdout,d.stderr)
h=repo/'docs/HANDOFF.md'; lines=h.read_text(encoding='utf-8').splitlines()
note="Actual first architecture de936/1941/ZIPe5ea RED1+PASS8/raw2c9f74de: local SQL DELETE literal needed its exact SI7 row. Added one local SQL grant plus matching restricted PIN and expected tuple; old grants/functions held, no venue/network/process permission. Failure retained; orchestration stopped before new cohorts. IR09 tests-only4c4a adopted, production4fee READONLY pending real baseline. New TEST-ONLY claims: IR10 canceled real-stream start (core worker test only, production01af READONLY); IR11 valid loader slot grammar (helper test_brain_installation only); IR12 killed-after-link/restart for both projection/runtimepolicy publishers (helper test_brain_startup_coordinator and test_brain_runtime_policy only). Production stays READONLY until actual causal proof. Root projection packaging a86 committed; initial venv Git/MSYS push failed, normal direct push succeeded with no credential access/change."
for prefix in ('- **P6 integrated startup CURRENT CLAIM','| P6 parallel SI7 charter persistence and authenticated acts |','| P6 parallel Core control and account-context relay |','| P6 parallel IMAGE installed-provider projection |'):
 i=next(i for i,l in enumerate(lines) if l.startswith(prefix)); lines[i]=lines[i].rstrip(' |')+' '+note+(' |' if prefix.startswith('|') else '')
i=next(i for i,l in enumerate(lines) if l.startswith('- 2026-10-30:')); lines[i]='- 2026-10-30: فحص المعمارية سجل8ناجحة وإخفاقًا لتسجيل كلمة SQL المحددة؛ صُحح التسجيل دون توسيع صلاحيات التنفيذ. المراجعة كشفت فجوات انتهاء الموافقة وإلغاء الاتصال وأسماء الإصدار ونشر الملف عند الانهيار؛ شواهدها أولًا ثم إصلاحها، والفحوص الأولى لم تُعتمد بعد.'
h.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
(out/'claims.json').write_text(json.dumps({'IR09_test_sha256':pin,'IR09_production_unchanged':True,'IR10':'core TEST ONLY','IR11_IR12':'helper TEST ONLY','first_arch_actual_raw':'2c9f74deb0fa4b852d36a8cbd8d7d134ba94cc4c0c6d8b7c39c938c9e6b1d056','SQL_scope_exact_literal_only':True,'old_grants_prefix_exact':True,'only_one_tripwire_function_changed':True,'native_repair':'UNRUN'},indent=2)+'\n',encoding='utf-8',newline='\n')
for a in (['git','add','tests/safebox/test_charter.py','src/trader_safebox/data/MANIFEST.toml','tests/architecture/rules/scope_sb.py','tests/architecture/test_tripwires.py','docs/HANDOFF.md'],['git','commit','-m','fix(p6): register the owned SQL verb and preserve expiry regression proof'],['git','push','origin','claude/p6-attestd-runkinds']): subprocess.run(a,cwd=repo,check=True)
