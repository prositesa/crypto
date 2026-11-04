import ast,hashlib,json,pathlib,re,subprocess
B=pathlib.Path('C:/Users/NSDAA/CRYPTO');W=B/'.claude/worktrees/wf_9d669769-6a3-9';O=pathlib.Path(__file__).parent
def git(root,*args):return subprocess.check_output(['git','-C',str(root),*args]).decode('utf-8').strip()
ready=O/'SOURCE_READY.json';assert hashlib.sha256(ready.read_bytes()).hexdigest()=='0a747b5a62a4d34e375225fb860bb3797cae0b0445efe92645c843492f167acf'
d=json.loads(ready.read_text(encoding='utf-8'));assert not git(W,'status','--porcelain')
changed=git(W,'diff','--name-only',d['input_commit'],'HEAD').splitlines();assert set(changed)<={'docs/HANDOFF.md','docs/spec/readme-answers.md'},changed
for path,pin in d['files'].items():
    assert hashlib.sha256((W/path).read_bytes()).hexdigest()==pin['before_sha256'],path
    assert hashlib.sha256((O/'files'/path).read_bytes()).hexdigest()==pin['after_sha256'],path
    if pin['changed']:(W/path).write_bytes((O/'files'/path).read_bytes())
selectors=[v['selector'] for v in json.loads((O/'selectors-failed15.json').read_text(encoding='utf-8'))]
report=json.loads((B/'.cache/p6-current-main84-affected1/P6-MAIN84-CURRENT-ARM-router-result.json').read_text(encoding='utf-8'))['summary']['steps']['pytest-B']['report']
assert len(selectors)==15 and set(selectors)=={v['id'] for v in report['failures']}
for row in json.loads((O/'scope-and-input-proof.json').read_text(encoding='utf-8'))['old_functions_assertions_decorators']:
    assert row['all_original_assertions_and_parametrizations_exact'] and row['other_old_top_level_defs_identical']
s=(B/'docs/HANDOFF.md').read_text(encoding='utf-8');lines=s.splitlines()
for i,line in enumerate(lines):
    if line.startswith('- **P6 current ARM failed15 setup/source fixture repair CLAIM'):
        lines[i]='- **P6 current failed15 setup fixture repair CURRENT (ROOT01a187fc / win-naji):** Pairedc3df2426P15F/rawARMaaa5+x868fb9 retained. AdoptedSOURCE_READY0a747b/3testfiles276precoord; startuprecovery+sharedfixturebytesheld, ALLoldasserts/params/payloads/ProviderStatusReportconstructors/deadlinesheld. ExistingtypedInstallationSnapshot DATA bridge and realAdmin currentstatus receipt prerequisites replace legacysetup; no productionguard/source69change/kernelapproval. Exactfrozeninput+lockedRuff/mypychecksreused byCAS/no redundantreplay. NEXTfrozenactualFAILED15only onbothplatforms, impactedpassinghelpercallers/currentinputSAMEreview/fullgates/size/factory/P0; no wholeREDupgrade.'
    elif line.startswith('| P6 current ARM failed15 fixture repair |'):
        lines[i]='| P6 current ARM failed15 fixture repair | ROOT01a187fc / win-naji; PR48/source0a747b adoption | Exact3test276diff/startup/sharedfixtureheld/allassertspayloadsparamsdeadlinesheld/Ruff+mypyinputsheld. Paired2426P15F preserved; actualfailed15/currenthelperimpacts/review/gates/phaseOPEN. |'
    elif line.startswith('- ROOT current2026-11-04:'):
        lines[i]=line+' P6paired2426P15F retained/fixture0a747b adopted/no productionguardchange/failed15nativeNEXT.'
text='\n'.join(lines)+'\n';paths=[p for p,v in d['files'].items() if v['changed']]
for root in (W,B):
    (root/'docs/HANDOFF.md').write_bytes(text.encode('utf-8'));git(root,'add','docs/HANDOFF.md',*(paths if root==W else []));git(root,'commit','-m','test: satisfy current installation and sign in receipt prerequisites' if root==W else 'docs: adopt source bound Phase6 failed fixture repair')
head=git(W,'rev-parse','HEAD');(O/'ROOT-ADOPTION-PROOF.json').write_text(json.dumps({'head':head,'before_nonprocedural_source_exact':d['input_commit'],'changed_paths':paths,'all_assertions_parameters_deadlines_preserved':True,'no_production_guard_changes':True,'static_reuse':'exact shadow-source/config/dependency and locked runtime paths held','failed_selectors_exact_original15':True,'native_unrun':True,'whole_phase_closed':False},indent=2),encoding='utf-8');print(head,flush=True)
t=B/'.cache/p6-main84-failed15-repair1';wrapper=B/'.cache/p6-full-closure/frozen_native.py';subprocess.run(['C:/Python314/python.exe','-I','-B',str(wrapper),'freeze',str(W),str(t)],check=True)
original=wrapper.read_text(encoding='utf-8');start=original.index('                # The sole parameter-id use');end=original.index('            scope=matches[0].body',start)
replacement='''                assert selector in EXPECTED_FAILED_SELECTORS, selector
                values = []
                for decorator in matches[0].decorator_list:
                    if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == 'parametrize' and len(decorator.args) >= 2:
                        values.extend(ast.literal_eval(decorator.args[1]))
                assert any(type(value) in (str, bool, int) and str(value) == selected[2] for value in values), selector
'''
code=original[:start]+replacement+original[end:];code=code.replace("IMAGE = 'trader-linux-test:c4c2f8cdce5c'","IMAGE = 'trader-linux-test:c4c2f8cdce5c'\nEXPECTED_FAILED_SELECTORS = "+repr(selectors))
q=O/'frozen_failed15_native.py';q.write_text(code,encoding='utf-8')
def functions(text):return {n.name:ast.dump(n) for n in ast.parse(text).body if isinstance(n,ast.FunctionDef)}
old,new=functions(original),functions(code);assert all(new[n]==v for n,v in old.items() if n!='preflight')
(O/'ROOT-FAILED15-WRAPPER-PROOF.json').write_text(json.dumps({'old_sha256':hashlib.sha256(wrapper.read_bytes()).hexdigest(),'new_sha256':hashlib.sha256(q.read_bytes()).hexdigest(),'all_functions_except_literal_preflight_AST_exact':True,'only_known_original15_literal_param_ids_allowed':True,'gate_command_policy_budget_binding_unchanged':True},indent=2),encoding='utf-8')
subprocess.run(['C:/Python314/python.exe','-I','-B',str(q),'pytest',str(t),'P6-MAIN84-FAILED15-REPAIR-X86','B',*selectors],check=True)
