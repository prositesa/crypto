from pathlib import Path
import json,subprocess,sys
root=Path('C:/Users/NSDAA/CRYPTO');tree=root/'.claude/worktrees/bybit-margin-facts';parent=root/'.cache/continuation-20261024/linux-archives';label='P5-BYBIT-MARGIN-ARCH-77c9'
subprocess.run([sys.executable,'-I','-X','utf8',str(root/'.cache/continuation-20261024/freeze_committed_source.py'),str(tree),label],cwd=root,check=True)
archive=parent/label;m=json.loads((archive/'manifest.json').read_text(encoding='utf-8'));old=json.loads((parent/'P5-BYBIT-MARGIN-FIXTURES-f242/manifest.json').read_text(encoding='utf-8'));assert set(m['files'])==set(old['files']);delta=[p for p in m['files'] if m['files'][p]!=old['files'][p]];assert delta==['docs/HANDOFF.md'],delta
files=sorted(p for p in m['files'] if p.startswith('tests/architecture/') and Path(p).name.startswith('test_') and p.endswith('.py'));assert len(files)==11
(archive/'input-proof.json').write_bytes(json.dumps({'head':m['head'],'delta_from_fixture_source':delta,'all_production_tests_config_grants_plan_exact':True,'new_architecture_current_B2_import_graph':True,'only_native_router_no_competing_Docker':True,'selectors':files},indent=2).encode('utf-8'))
subprocess.run([sys.executable,'-I','-X','utf8',str(root/'.cache/continuation-20261024/run_existing_tree_router.py'),str(tree),str(archive),'P5-BYBIT-MARGIN-ARCH11-ARM',*files],cwd=root,check=True)
