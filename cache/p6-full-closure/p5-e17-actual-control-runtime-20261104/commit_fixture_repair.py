import ast,hashlib,json,pathlib,subprocess
B=pathlib.Path('C:/Users/NSDAA/CRYPTO');W=pathlib.Path('C:/Users/NSDAA/.codex/worktrees/p5-audit-close/CRYPTO');O=pathlib.Path(__file__).parent
assert json.loads((O/'STATIC-ACTUAL-FIRST-FAILURE-REPAIR.json').read_text(encoding='utf-8'))=={'ruff':0,'format':0,'mypy':0}
def git(root,*args):return subprocess.check_output(['git','-C',str(root),*args]).decode('utf-8').strip()
assert git(W,'branch','--show-current')=='codex/p5-control-runtime'
path='tests/unit/service/test_control_runtime.py';before=ast.parse(git(W,'show','03bc2e2602b6a318d6d22b95c2d528fa83b7c738:'+path));after=ast.parse((W/path).read_text(encoding='utf-8'));name='test_closed_actual_writer_cannot_grant_even_on_borrowed_authority'
def funcs(tree):return {n.name:ast.dump(n) for n in tree.body if isinstance(n,ast.FunctionDef) and n.name!=name}
assert funcs(before)==funcs(after)
original=next(n for n in before.body if isinstance(n,ast.FunctionDef) and n.name==name);new=next(n for n in after.body if isinstance(n,ast.FunctionDef) and n.name==name)
old_asserts=[ast.dump(n) for n in ast.walk(original) if isinstance(n,ast.Assert)];new_asserts=[ast.dump(n) for n in ast.walk(new) if isinstance(n,ast.Assert)];assert all(n in new_asserts for n in old_asserts)
old_raises=[ast.dump(n) for n in ast.walk(original) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='raises'];new_raises=[ast.dump(n) for n in ast.walk(new) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='raises'];assert all(n in new_raises for n in old_raises)
s=(B/'docs/HANDOFF.md').read_text(encoding='utf-8');lines=s.splitlines()
for i,line in enumerate(lines):
    if line.startswith('- **P5 E17 actual control owner composition CURRENT'):
        lines[i]='- **P5 E17 actual control owner composition CURRENT (ROOT01a187fc / win-naji):** Source03bc/2044ZIP06dc firstARM409PASS1FAIL17464b/sourcepackcleanupheld; onefixtureclosedStore rejectsatCONSENT_VOIDED beforeoriginalAUDIT_FAILED target. Productionunchanged; RoottestnowfirstdeniesactualauditINSERTwithTEMPtrigger/readablehistory and retainsAUDIT_FAILED assertion, thenclosesStore/addsCONSENT_VOIDED/no-LVA assertions plusoriginalgetterclosedoracles. AllotherfunctionsASTexact/originalasserts+raisesretained; changedteststatic3GREEN. NEXTONLYfailedcase native/retain409/inputbridge/SAMEreview/finalCORE/gates/actualappbinding+quiescence; fullphaseOPEN.'
    elif line.startswith('| P5 E17 actual control owner composition |'):
        lines[i]='| P5 E17 actual control owner composition | ROOT01a187fc / win-naji; codex/p5-control-runtime | FirstARM409P1F17464b held; fixtureprecisesrealwrite-failureAUDIT_FAILED thenclosed-historyCONSENT_VOIDED/alloriginaloraclesretained/staticGREEN. ONLYfailedcase native/409bridge/SAMEreview/gates/actualappbindingOPEN. |'
    elif line.startswith('- ROOT current2026-11-04:'):
        lines[i]=line.replace('ControlRuntime03bc/new10+architecture pending.', 'ControlRuntime03bcARM409P1F17464b/fixturecompanionONLYfailedcaseNEXT.')
text='\n'.join(lines)+'\n'
for root in (W,B):
    (root/'docs/HANDOFF.md').write_bytes(text.encode('utf-8'));git(root,'add','docs/HANDOFF.md',*([path] if root==W else []));git(root,'commit','-m','test: distinguish denied audit writes from unavailable control history' if root==W else 'docs: preserve control runtime first pass and exact fixture failure')
head=git(W,'rev-parse','HEAD');(O/'FIRST-FAILURE-REPAIR-COMMITTED.json').write_text(json.dumps({'head':head,'prior':'03bc2e2602b6a318d6d22b95c2d528fa83b7c738','only_changed_test_function':name,'all_other_test_function_AST_exact':True,'all_original_assert_and_raises_AST_retained':True,'additional_real_failure_stage':'TEMP SQLite trigger denies INSERT while history readable; fully closed writer additionally checked','production_unchanged':True,'original409P1F_not_upgraded':True,'native_after_unrun':True},indent=2),encoding='utf-8');print(head,flush=True)
t=B/'.cache/p5-control-runtime-fixture2';subprocess.run(['C:/Python314/python.exe','-I','-B',str(B/'.cache/p6-full-closure/frozen_native.py'),'freeze',str(W),str(t)],check=True)
subprocess.run(['C:/Python314/python.exe','-I','-B',str(B/'.cache/p6-full-closure/frozen_native.py'),'pytest',str(t),'P5-CONTROL-RUNTIME-FAILED1-REPAIR-X86','B',path+'::'+name],check=True)
