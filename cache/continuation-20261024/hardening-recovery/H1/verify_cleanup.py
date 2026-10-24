"""Prove H1 assertion/ID preservation and rerun only execution-expression dependants."""
import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WT=ROOT/'.claude/worktrees/codex-p4-hardening'
OLD=ROOT/'.claude/worktrees/project-status-remaining-dd262f/.cache/claude-85437152/hard/H1/tree/tests/unit/risk/test_hardening_bypass.py'
REL='tests/unit/risk/test_hardening_bypass.py'
OUT=Path(__file__).resolve().parent/'static-cleanup'
OUT.mkdir(exist_ok=False)
PYTHON=ROOT/'.venv/Scripts/python.exe'
old,new=ast.parse(OLD.read_text(encoding='utf-8')),ast.parse((WT/REL).read_text(encoding='utf-8'))
def functions(tree):
    return {n.name:n for n in tree.body if isinstance(n,ast.FunctionDef)}
class ComparisonMeaning(ast.NodeTransformer):
    def visit_Compare(self,node):
        self.generic_visit(node)
        if len(node.ops)==1 and isinstance(node.ops[0],ast.Gt):
            node.left,node.comparators[0]=node.comparators[0],node.left
            node.ops=[ast.Lt()]
        return node
left,right=functions(old),functions(new)
assert set(left)==set(right)
for name in left:
    a,b=left[name],right[name]
    assert [ast.dump(n) for n in a.decorator_list]==[ast.dump(n) for n in b.decorator_list]
    old_asserts=[ast.dump(ComparisonMeaning().visit(n)) for n in ast.walk(a) if isinstance(n,ast.Assert)]
    new_asserts=[ast.dump(ComparisonMeaning().visit(n)) for n in ast.walk(b) if isinstance(n,ast.Assert)]
    assert old_asserts==new_asserts, name
graph={name:{n.func.id for n in ast.walk(node) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name)}
       for name,node in left.items()}
changed={'_held','_unguarded_targets','_unverified_pending',
         'test_h1_a_larger_replace_entry_cannot_add_to_a_trade',
         'test_h1_an_account_mode_the_engine_cannot_trade_under_refuses_entries',
         'test_h1_a_crossed_preference_is_refused'}
affected=set(changed)
while True:
    nxt=affected|{name for name,calls in graph.items() if calls&affected}
    if nxt==affected:
        break
    affected=nxt
selected=sorted(name for name in affected if name.startswith('test_'))
nodes=[REL+'::'+name for name in selected]
assert nodes and len(selected)<34
proof={'all34_test_function_names_and_parametrize_ids_unchanged':True,
       'every_assertion_preserved_after_equivalent_gt_lt_normalization':True,
       'only_assertion_spelling_change':'(4+5)*UNIT_RISK > _budget(case) becomes _budget(case) < (4+5)*UNIT_RISK',
       'typed_call_changes':'Two exact six-element FamilyCase tuples are unpacked explicitly and forwarded in the same order; no changed argument or expected result.',
       'nonexecution_changes':'Local dict annotation; unused local/lambda dummy names; unused noqa removal; formatting.',
       'default_change':'The same immutable Decimal(1) is constructed once at module load as ONE, replacing construction at _held definition; transitive dependants selected.',
       'affected_helper_roots':sorted(changed),'targeted_test_functions':selected,
       'original_test_sha256':hashlib.sha256(OLD.read_bytes()).hexdigest(),
       'cleaned_test_sha256':hashlib.sha256((WT/REL).read_bytes()).hexdigest()}
(OUT/'equivalence-and-selection.json').write_text(json.dumps(proof,indent=2),encoding='utf-8')
def pins():
    paths=[*sorted((WT/'src').rglob('*.py')),WT/REL]
    return {p.relative_to(WT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
before=pins()
env=dict(os.environ,PYTHONPATH=str(WT/'src')+os.pathsep+str(WT),PYTHONDONTWRITEBYTECODE='1',
         PYTHONIOENCODING='utf-8',HYPOTHESIS_STORAGE_DIRECTORY=str(OUT/'hypothesis'),
         MYPY_CACHE_DIR=str(OUT/'mypy'),RUFF_CACHE_DIR=str(OUT/'ruff'),
         TEMP=str(OUT/'temp'),TMP=str(OUT/'temp'))
(OUT/'temp').mkdir()
owned=['src/trader_domain/risk_state.py',REL]
commands=[('pytest',[str(PYTHON),'-B','-m','pytest','-q','-p','no:cacheprovider',
                    '--basetemp='+str(OUT/'temp'/'pytest'),'--junitxml='+str(OUT/'results.xml'),*nodes]),
          ('ruff',[str(PYTHON),'-B','-m','ruff','check',*owned]),
          ('format',[str(PYTHON),'-B','-m','ruff','format','--check',*owned]),
          ('mypy',[str(PYTHON),'-B','-m','mypy','--strict',*owned])]
results=[]
for label,command in commands:
    with (OUT/(label+'.log')).open('w',encoding='utf-8') as log:
        run=subprocess.run(command,cwd=WT,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=180,check=False)
    results.append({'check':label,'exit':run.returncode,'command':command})
    print(label,run.returncode,flush=True)
cases=[]
for node in ET.parse(OUT/'results.xml').getroot().iter('testcase'):
    cases.append({'name':node.attrib['name'],'failed':node.find('failure') is not None,
                  'error':node.find('error') is not None,'skipped':node.find('skipped') is not None})
after=pins()
assert before==after
report={'status':'FOCUSED_GREEN' if all(x['exit']==0 for x in results) else 'STATIC_CLEANUP_RED',
        'checks':results,'targeted_case_count':len(cases),'cases':cases,
        'sources_unchanged':True,'source_pins':after,
        'owned_file_pins':{p:after[p] for p in owned},
        'preserved_functional_evidence':'../final-windows/result.json:64PASS0FAIL; source bytes match current, test cleanup mapping attached',
        'equivalence_proof':'equivalence-and-selection.json','no_full64_case_repeat':True,
        'full_linux_gate':'PENDING_ROOT_COORDINATION'}
(OUT/'result.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:v for k,v in report.items() if k not in {'checks','cases','source_pins'}},indent=2))
