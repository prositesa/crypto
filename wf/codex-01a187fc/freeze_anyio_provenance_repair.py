from pathlib import Path
import ast, hashlib, json, os, subprocess
R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p5-http-cleanup-676'
B=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/provenance-repair-v1'
B=Path('\\\\?\\'+str(B)); assert not B.exists(); B.mkdir()
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
sha=lambda b:hashlib.sha256(b).hexdigest()
def git(*args): return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=W,env=env)
def save(name,value): (B/name).write_text(json.dumps(value,indent=2)+'\n',encoding='utf-8')
base='4ab273cd44cfffad6c07b449b8f8159555cca666'
assert git('rev-parse','HEAD').decode().strip()==base
old=ast.parse(git('show',base+':tests/unit/scaffold/test_lock.py').decode())
new=ast.parse((W/'tests/unit/scaffold/test_lock.py').read_text(encoding='utf-8'))
funcs=lambda t:{n.name:ast.dump(n,include_attributes=False) for n in t.body if isinstance(n,ast.FunctionDef)}
assert all(funcs(new)[k]==v for k,v in funcs(old).items())
controls=[]
for n in new.body:
    if isinstance(n,ast.FunctionDef) and n.name.startswith('test_single_pin_'):
        count=1
        for d in n.decorator_list:
            if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':count*=len(d.args[1].elts)
        controls.append({'selector':'tests/unit/scaffold/test_lock.py::'+n.name,'cases':count})
assert sum(c['cases'] for c in controls)==48
assert not git('diff',base,'--','requirements.lock','requirements-dev.lock','deps/locks','deps/lock-manifest.json','deps/release-policy.json','deps/release-ages.json','pyproject.toml')
checks=[]
for label,cmd in [('ruff',['check']),('format',['format','--check'])]:
    done=subprocess.run([str(R/'.venv/Scripts/python.exe'),'-I','-m','ruff',*cmd,'scripts/lock.py','tests/unit/scaffold/test_lock.py'],cwd=W,capture_output=True)
    (B/(label+'.stdout.txt')).write_bytes(done.stdout);(B/(label+'.stderr.txt')).write_bytes(done.stderr)
    checks.append({'name':label,'exit':done.returncode});assert done.returncode==0
done=subprocess.run([str(R/'.venv/Scripts/python.exe'),'-I','-m','mypy','scripts/lock.py','tests/unit/scaffold/test_lock.py'],cwd=W,capture_output=True)
(B/'mypy.stdout.txt').write_bytes(done.stdout);(B/'mypy.stderr.txt').write_bytes(done.stderr)
checks.append({'name':'mypy','exit':done.returncode});assert done.returncode==0
save('SOURCE_REPAIR_PROOF.json',{'base':base,'finding':'OPEN1 matching false/malformed provenance accepted before writes and ignored by manifest verification','repair':'exact schema plus actual target version/sole pure wheel hash binding before writes and in check_manifest','all91_original_functions_AST_exact':len(funcs(old))==91,'old23_cases_unchanged':True,'new25_paired_document_and_manifest_controls':'UNRUN','current_new_cases':48,'selectors':controls,'checks':checks,'locks_adopted_or_installed':False,'protected_name':'UNREAD_NO_PATH_STAT_HASH','changed_source_sha256':{s:sha((W/s).read_bytes()) for s in ['scripts/lock.py','tests/unit/scaffold/test_lock.py']}})
p=W/'docs/HANDOFF.md'; oldtext=p.read_text(encoding='utf-8');i=oldtext.index('\n',oldtext.index('## Now'))+1
note='\nANSWER 2026-11-12 TO ROOT: Source4ab OPEN1 provenance finding repaired on same HTTP branch: exact four-field declaration/type/canonical-name/from-to/hash validation plus actual generated target/version/solepurewheel hash binding BEFORE lock writes; same binding in check_manifest; legacy no-field behavior retained. New25 paired-report/manifest tamper and true-positive controls UNRUN; old23 and all91 prior functions AST exact. Current48 total new controls; Ruff/format/Mypy2 GREEN, locks/pyproject/policy byteheld, no native resolution/install. Source proof maintenance-approved-v1/provenance-repair-v1/SOURCE_REPAIR_PROOF.json. Root SAME review/currentPG/tests next, transport PLAN via qualified PR170 only; .3 still Root exclusive.\n\n'
text=oldtext[:i]+note+oldtext[i:]
text=text.replace('23 new controls UNRUN; actual wheel/RECORD/tag verified.','48 new controls UNRUN after provenance finding repair; actual wheel/RECORD/tag verified.')
assert p.read_text(encoding='utf-8')==oldtext;p.write_text(text,encoding='utf-8')
git('add','scripts/lock.py','tests/unit/scaffold/test_lock.py','AGENTS.md','docs/HANDOFF.md','docs/spec/mistakes-ledger.md')
git('commit','-m','fix: bind maintenance provenance to actual lock rows before writes')
head=git('rev-parse','HEAD').decode().strip();tree=git('rev-parse','HEAD^{tree}').decode().strip()
assert not git('status','--porcelain','--','.',':(exclude)deploy/router/bootstrap.toml')
git('push','origin','codex/p5-http-cleanup-676')
packet={'head':head,'tree':tree,'source_proof_sha256':sha((B/'SOURCE_REPAIR_PROOF.json').read_bytes()),'status':'SOURCE_REPAIR_STATIC_ONLY_ALL48_UNRUN','old23_held':True,'new25_unrun':True,'protected_name_unread':True}
save('FROZEN.json',packet);print(json.dumps(packet,indent=2))
