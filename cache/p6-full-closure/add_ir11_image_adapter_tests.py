from pathlib import Path
import ast, hashlib, json, subprocess
root=Path('C:/Users/NSDAA/CRYPTO'); repo=root/'.claude/worktrees/wf_9d669769-6a3-9'; e=root/'.cache/p6-full-closure/installed-projection-v1/ir11-image-adapter'; e.mkdir()
h=repo/'docs/HANDOFF.md'; lines=h.read_text(encoding='utf-8').splitlines(); note=' IR11 additional same-chain claim: actual supervisor_image.BrainRelease.sv also incorrectly uses numeric-first100 _RELEASE_VERSION, while loadera30 slot is alnum/hyphen64. ROOT TEST-ONLY lease test_brain_image.py two producer-shaped valid/invalid functions; production supervisor_image READONLY pending actual baseline. Future minimal repair adds separate SAFEBOX_SLOT only forsv, preserving _RELEASE_VERSION programversion consumer at587. No signed approval inferred from constructing DATArecord.'
for prefix in ('- **P6 integrated startup CURRENT CLAIM','| P6 parallel IMAGE installed-provider projection |'):
 i=next(i for i,l in enumerate(lines) if l.startswith(prefix)); lines[i]=lines[i].rstrip(' |')+' '+note+(' |' if prefix.startswith('|') else '')
h.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
for a in (['git','add','docs/HANDOFF.md'],['git','commit','-m','docs(p6): claim the signed slot grammar proof at the IMAGE adapter'],['git','push','origin','claude/p6-attestd-runkinds']): subprocess.run(a,cwd=repo,check=True)
test=repo/'tests/unit/deploy/test_brain_image.py'; old=test.read_text(encoding='utf-8'); assert 'test_brain_release_data_preserves_actual_loader_slot_grammar' not in old
(e/'test-before.py').write_text(old,encoding='utf-8',newline='\n')
new=old+'''


@pytest.mark.parametrize("sv", ["offline-fixture-1", "sv-1", "a" * 64, "1" * 64])
def test_brain_release_data_preserves_actual_loader_slot_grammar(sv: str) -> None:
    """Producer grammar DATA only; a constructed record never verifies an export."""
    from deploy.router import brain_release as release_owner

    assert release_owner._VERSION.fullmatch(sv) is not None
    result = image.BrainRelease(Path("/opt/brain-sb") / sv, sv, 1, "a" * 64, "b" * 64)
    assert result.sv == sv


@pytest.mark.parametrize("sv", ["../escape", "nested/slot", "space slot", "1" * 65, ""])
def test_brain_release_data_refuses_slots_the_actual_loader_refuses(sv: str) -> None:
    from deploy.router import brain_release as release_owner

    assert release_owner._VERSION.fullmatch(sv) is None
    with pytest.raises(image.ImageError):
        image.BrainRelease(Path("/opt/brain-sb") / sv, sv, 1, "a" * 64, "b" * 64)
'''
oldnodes=[ast.dump(n) for n in ast.parse(old).body]; newnodes=[ast.dump(n) for n in ast.parse(new).body]; assert newnodes[:len(oldnodes)]==oldnodes
test.write_text(new,encoding='utf-8',newline='\n'); checks=[]
for args in (('check','--no-cache'),('format','--check')):
 d=subprocess.run([str(root/'.venv/Scripts/python.exe'),'-m','ruff',*args,str(test)],cwd=repo,capture_output=True,text=True,encoding='utf-8'); checks.append({'args':args,'exit':d.returncode,'stdout':d.stdout,'stderr':d.stderr}); (e/'static.json').write_text(json.dumps(checks,indent=2)+'\n',encoding='utf-8',newline='\n'); assert d.returncode==0,(d.stdout,d.stderr)
lines=h.read_text(encoding='utf-8').splitlines(); i=next(i for i,l in enumerate(lines) if l.startswith('- **P6 integrated startup CURRENT CLAIM')); lines[i]+=' IR11 IMAGE two new functions/9 literal DATA cases now authored, all old moduleAST exact; sourceheld11d6625f. NativeUNRUN, source remains unchanged.'
h.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
(e/'test-only-ready.json').write_text(json.dumps({'test_sha256':hashlib.sha256(test.read_bytes()).hexdigest(),'all_old_module_AST_exact':True,'source_unchanged':True,'selectors':['tests/unit/deploy/test_brain_image.py::test_brain_release_data_preserves_actual_loader_slot_grammar','tests/unit/deploy/test_brain_image.py::test_brain_release_data_refuses_slots_the_actual_loader_refuses'],'native_status':'UNRUN','cases_literal':9},indent=2)+'\n',encoding='utf-8',newline='\n')
for a in (['git','add','tests/unit/deploy/test_brain_image.py','docs/HANDOFF.md'],['git','commit','-m','test(p6): bind IMAGE release DATA to the actual signed slot grammar'],['git','push','origin','claude/p6-attestd-runkinds']): subprocess.run(a,cwd=repo,check=True)
