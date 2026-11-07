from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');Q=Path(__file__).resolve().parent
WORK=ROOT/'.claude/worktrees/p5-paper-model-keys'
claim=json.loads((Q/'CLAIM.json').read_text(encoding='utf-8'))
def git(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=WORK,encoding='utf-8').strip()
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
changed=git('diff','--name-only').splitlines();assert set(changed)==set(claim['scope'])
allowed_old={
 'tests/unit/config/test_deferred_keys.py':{'test_the_table_is_not_empty_and_has_no_duplicate_name'},
 'tests/unit/config/test_defaults.py':{'test_every_registered_default_is_covered_by_a_decision_row'},
 'tests/unit/config/test_registry.py':set(),
}
counts={};named_changes={};literal_params=[]
for name in claim['scope']:
    if not name.endswith('.py'):continue
    old=ast.parse((Q/'before'/name).read_text(encoding='utf-8'))
    new=ast.parse((WORK/name).read_text(encoding='utf-8'))
    def nodes(tree):return {node.name:ast.dump(node,include_attributes=False) for node in tree.body if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
    a,b=nodes(old),nodes(new);assert set(a)<=set(b)
    differing={key for key in a if a[key]!=b[key]}
    assert differing==allowed_old.get(name,set()),(name,differing)
    named_changes[name]={'old_named_nodes':len(a),'changed_old_named_nodes':sorted(differing),'new_named_nodes':sorted(set(b)-set(a))}
    if name.startswith('tests/'):
        counts[name]=sum(isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name.startswith('test_') for node in new.body)
    for node in ast.walk(new):
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize' and node.args:
            try:names=ast.literal_eval(node.args[0])
            except (ValueError,TypeError):continue
            names=names.replace(' ','').split(',') if isinstance(names,str) else names
            assert 'request' not in names,(name,names)
            literal_params.append({'path':name,'names':names})
selectors=list(counts)
assert len(selectors)==3
(Q/'SELECTORS.txt').write_text('\n'.join(selectors)+'\n',encoding='utf-8')
proof={'status':'SOURCE_STATIC_READY_NATIVE_UNRUN','source_paths':claim['scope'],
       'source_sha256':{name:sha(WORK/name) for name in claim['scope']},
       'named_node_proof':named_changes,'literal_parametrize_names':literal_params,
       'minimum_test_functions':sum(counts.values()),'whole_test_functions':counts,
       'final_statics':{'ruff_check':'PASS chunk458a4f','ruff_format_check':'PASS chunk366d50','strict_mypy5':'PASS chunk223d4f'},
       'preserved_pre_native_failures':{'coordination':'Inherited HANDOFF heading preflight refused before source; adapt only actual existing branch headings.',
                                        'initial_ruff':'Six draft lint findings (three Decimal spelling, two composite assertions, one multistatement raises). All corrected before native; no suppressed rules.'},
       'sync61556':'Terminal LOCK_HELD exit1; no lock break/deletion authorization or full-sync claim.',
       'status85623':'Terminal LOCK_HELD exit1; code claim pushed independently.',
       'H1_H5':'No original production function/class renamed, moved or changed; only new constants/catalogue plus five deferred rows. Existing E15 wire latency mutant remains byte-exact; no broad hardening replay.',
       'phase_accepted':False}
(Q/'SOURCE_PREFLIGHT.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
path=WORK/'docs/HANDOFF.md';before=path.read_bytes();text=before.decode('utf-8')
body=('Exact seven-file E15 five-key source is authored; Ruff/check/format and strict mypy5 GREEN. '
      'Original MEASURED_REST_RTT, impact0, queue1.0, fault0.002, seed1 defaults are registered as H/NEVER using original v1 supported constraints. '
      'Five deferred rows moved; exact generated export/evidence and whole existing three tests updated. '
      'All original production functions and all old named test nodes except the exact catalogue-count/default-coverage companions remain AST-exact. '
      'Initial six draft Ruff findings and inherited heading preflight preserved; fixed before native without waivers. '
      'Sync61556/status85623 returned LOCK_HELD; no lock break or full-sync claim; branch claim/source pushed independently. '
      'Native whole three-module selection is UNRUN; SOURCE_PREFLIGHT.json/SELECTORS.txt in .cache/p6-full-closure/p5-paper-model-keys-20261107. '
      'Next: exact-source first frozen Linux B scope and E11 independent review, then SAME PR134 handback; no PAPER issuer/default-runtime or phase acceptance.')
lines=text.splitlines(keepends=True);seen=0
for i,line in enumerate(lines):
    if line.startswith('- **P5 E15 PAPER model key producer CURRENT:**'):
        lines[i]='- **P5 E15 PAPER model key producer CURRENT:** '+body+'\n';seen+=1
    elif line.startswith('| P5 E15 PAPER model key producer |'):
        lines[i]='| P5 E15 PAPER model key producer | Root01a187fc / win-naji | '+body+' |\n';seen+=1
assert seen==2
text=''.join(lines)
summary='- ROOT استلم تسجيل إعدادات PAPER الخمسة الأصلية فقط؛ لم يُعدل المنتج بعد، ولا قبول للمراحل.'
assert text.count(summary)==1
text=text.replace(summary,'- ROOT سجل إعدادات PAPER الخمسة الأصلية؛ فحوص المصدر ثابتة وناجحة، وفحص Linux المحدد لم يبدأ بعد. المزامنة رفضت قفلًا مشغولًا؛ لا قبول للمراحل.',1)
assert path.read_bytes()==before
path.write_text(text,encoding='utf-8',newline='\n')
subprocess.run(['git','-c','core.fsmonitor=false','diff','--check'],cwd=WORK,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','add','--',*claim['scope'],'docs/HANDOFF.md'],cwd=WORK,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','config: register the original five E15 PAPER model settings'],cwd=WORK,check=True)
head=git('rev-parse','HEAD')
subprocess.run(['git','push','origin','codex/p5-paper-model-keys'],cwd=WORK,check=True)
assert subprocess.check_output(['git','ls-remote','origin','refs/heads/codex/p5-paper-model-keys'],cwd=WORK,text=True).split()[0]==head
(Q/'SOURCE_COMMIT.json').write_text(json.dumps({'head':head,'minimum_test_functions':proof['minimum_test_functions'],'source_preflight_sha256':sha(Q/'SOURCE_PREFLIGHT.json')},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'source':head,'minimum_functions':proof['minimum_test_functions'],'native':'UNRUN'}),flush=True)
