from pathlib import Path
from datetime import UTC, datetime
import ast, copy, hashlib, json, subprocess
R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/p5-stagea-native-account'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/stagea-native-account-v1'
BASE='dbe46842bc0cdd140511a66fdea396d096869570'
def run(*a):
    result=subprocess.run(a,cwd=W,capture_output=True,text=True,encoding='utf-8')
    if result.returncode:
        (Q/'PREPARATION_FAILURE.log').open('a',encoding='utf-8').write(repr(a)+'\n'+result.stdout+result.stderr+'\n')
        result.check_returncode()
    return result.stdout
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
files=['src/trader/risk/paper_config.py','src/trader/store/repos/paper.py','src/trader/admin/ctl/market_source.py','src/trader_domain/paper_financial.py','tests/unit/service/test_native_stage_a_account.py']
out=[]
for args in [('ruff','check',*files),('ruff','format','--check',*files),('mypy','--strict',*files)]:
    out.append(run(str(R/'.venv/Scripts/python.exe'),'-I','-B','-X','utf8','-m',*args))
(Q/'STATIC5_ORIGIN.log').write_text('\n'.join(out),encoding='utf-8',newline='\n')
def nodes(tree):
    def walk(stmts,prefix=''):
        for n in stmts:
            if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
                yield prefix+n.name,n
                if isinstance(n,ast.ClassDef): yield from walk(n.body,prefix+n.name+'.')
    return dict(walk(tree.body))
qualified={}
for f in files[:4]:
    old=ast.parse(run('git','show',f'{BASE}:{f}')); current=ast.parse((W/f).read_text(encoding='utf-8'))
    on,cn=nodes(old),nodes(current); changed=[]
    for name,n in on.items():
        if not isinstance(n,ast.ClassDef) and ast.dump(n,include_attributes=False)!=ast.dump(cn[name],include_attributes=False): changed.append(name)
    qualified[f]=changed
    if f.endswith('market_source.py'):
        inv=copy.deepcopy(cn['_required_keys']); del inv.body[1]; inv.args.args.pop(); inv.args.defaults.pop()
        assert ast.dump(inv)==ast.dump(on['_required_keys'])
        inv=copy.deepcopy(cn['_collect_native_stage_a'])
        for n in ast.walk(inv):
            if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='_required_keys': n.args.pop()
        assert ast.dump(inv)==ast.dump(on['_collect_native_stage_a'])
    if f.endswith('repos/paper.py'):
        inv=copy.deepcopy(cn['PaperRepository._capture_native_work'])
        for n in ast.walk(inv):
            if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='_NativeConfigurationObservation': assert len(n.args)==5; n.args.pop()
        assert ast.dump(inv)==ast.dump(on['PaperRepository._capture_native_work'])
    if f.endswith('trader_domain/paper_financial.py'):
        assert not changed
        assert (W/f).read_text(encoding='utf-8').startswith(run('git','show',f'{BASE}:{f}'))
test=ast.parse((W/files[-1]).read_text(encoding='utf-8'))
selectors=[files[-1]+'::'+n.name for n in test.body if isinstance(n,ast.FunctionDef) and n.name.startswith('test_')]
assert len(selectors)==3
for n in ast.walk(test):
    if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize':
        assert not (isinstance(n.args[0],ast.Constant) and 'request' in n.args[0].value.split(','))
proof={'grade':'SOURCE_STATIC_ONLY_NATIVE_UNRUN','base':BASE,'source_sha256':{f:sha(W/f) for f in files},'changed_original_functions':qualified,'legacy_required_keys_and_collector_call_inverse_exact':True,'writer_READ_observation_constructor_inverse_exact':True,'Domain_old_bytes_prefix_exact_EOF_only':True,'statics':'Ruff/format/mypy5GREEN','static_log_sha256':sha(Q/'STATIC5_ORIGIN.log'),'selectors':selectors,'limits':'Physical flat inventory and restrictive Task/root/epoch/deadline/return-source copy plus defining accessor/recursive projection donor0 controls3 authored UNRUN; actual nonempty position+working economic source later producer/control still OPEN. No P4/ENTRY/AI/M78/fill/phase acceptance.'}
if not (Q/'SOURCE_PROOF_AB99_BEFORE_ORIGIN_REMEDY.json').exists():
    (Q/'SOURCE_PROOF_AB99_BEFORE_ORIGIN_REMEDY.json').write_bytes((Q/'SOURCE_PROOF.json').read_bytes())
(Q/'SOURCE_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8',newline='\n')
(Q/'SELECTORS.txt').write_text('\n'.join(selectors)+'\n',encoding='utf-8',newline='\n')
h=W/'docs/HANDOFF.md';old=h.read_text(encoding='utf-8');stamp=datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
line=f'ANSWER {stamp} TO UID/E11/CLAUDE/ROOT: SAME StageA account origin remedy source/static5GREEN under addendum87b30bc5; SOURCE_PROOF SHA{sha(Q/"SOURCE_PROOF.json")}. Finite defining account reader kind/MRO/storage/method Code/globals fence before binding plus defining Domain projection EOF-only original/Code/globals and public recursive export identity; donorproperty/instance/Code/projection controls authored before native. All old Domain bytes prefix exact; legacy keys/collector/Store constructor inverses held. New3 actual lifecycle controls UNRUN; physical flat only, actual nonempty economic producer/control and genuine P4/actor/default OPEN. Originalab99PG171GREEN source-only/reviewOPEN1 retained; finalcurrentPG/SAMEreview next.'
new=old.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+line+'\n',1)
lines=new.splitlines()
for i,s in enumerate(lines):
    if s.startswith('| P5 native PAPER StageA actual account coverage |'):
        lines[i]=f'| P5 native PAPER StageA actual account coverage | Root01a187fc / win-naji | Origin remedy source/static5GREEN, proof{sha(Q/"SOURCE_PROOF.json")[:16]}; exact3 seams+DomainEOF-only/native flat and donor controls3UNRUN, SAMEreview/currentPG/physical acceptance/nonempty inventory/default OPEN. |'
new='\n'.join(lines)+'\n'
assert h.read_text(encoding='utf-8')==old;h.write_text(new,encoding='utf-8',newline='\n')
a=W/'AGENTS.md';s=a.read_text(encoding='utf-8');a.write_text(s+'\n- New account-coverage accessors must prove their defining original before class/instance binding, including the original storage descriptor, Code/globals and any public recursive projection target. Capture projection originals at their defining-module completion, not first consumer use. Add real donor-zero/refusal/restoration controls in the same repair.\n',encoding='utf-8',newline='\n')
run('git','add',*files,'docs/HANDOFF.md','AGENTS.md');print(run('git','commit','-m','Pin native account accessor and recursive financial projection before use'))
print(run('git','push','origin','HEAD'));print(json.dumps(proof))
