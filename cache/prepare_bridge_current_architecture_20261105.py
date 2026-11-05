from pathlib import Path
import subprocess,sys,json,hashlib
root=Path('C:/Users/NSDAA/CRYPTO');tree=root/'.claude/worktrees/project-status-remaining-dd262f';label='P5-ENTRY-BRIDGE-CURRENT-17624'
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=tree,text=True).strip().startswith('17624b826')
assert subprocess.check_output(['git','diff','--name-only','a01080ddabf642c116a3dd4639b7a69e0232f9b1','HEAD'],cwd=tree,text=True).splitlines()==['docs/HANDOFF.md']
ready=json.loads((root/'.cache/p6-full-closure/p5-native-entry-admission-20261104/SOURCE_READY.json').read_text(encoding='utf-8'))
for name,row in ready['files'].items():assert hashlib.sha256((tree/name).read_bytes()).hexdigest()==row['sha256']
subprocess.run([sys.executable,'-I','-X','utf8',str(root/'.cache/continuation-20261024/freeze_committed_source.py'),str(tree),label],cwd=root,check=True)
archive=root/'.cache/continuation-20261024/linux-archives'/label;m=json.loads((archive/'manifest.json').read_text(encoding='utf-8'))
selectors=sorted(n for n in m['files'] if n.startswith('tests/architecture/') and Path(n).name.startswith('test_') and n.endswith('.py'));assert len(selectors)==11
(archive/'current-input-qualification.json').write_bytes(json.dumps({'source':m['head'],'delta_from_reviewed_a0108':['docs/HANDOFF.md'],'review':'dacb94a66bc9ea3c6a7967f4603ae077b818451f6969ae5f6b97cc3764026fbc','new_current_architecture':selectors,'native12_each_reuse':'only exact directBridge inputs per independent report','inherited_classifier_qualification':'current architecture then full gate required; no whole acceptance from same AST','status':'PREPARED_UNRUN_ROUTER_SLOT_RESERVED_BY_B2_26259_DOCKER_EXCLUSIVE_UID_59205'},indent=2).encode('utf-8'))
print(json.dumps({'source':m['head'],'archive':str(archive),'selectors':selectors,'status':'FROZEN_UNRUN'}))
