from pathlib import Path
import json
import subprocess
import sys
root=Path('C:/Users/NSDAA/CRYPTO');tree=root/'.claude/worktrees/financial-read-wait'
parent=root/'.cache/continuation-20261024/linux-archives';old=parent/'P5-FINANCIAL-SNAPSHOT-ARCH-9c7'
failure=json.loads((old/'directory-selector-preflight-failure.json').read_text(encoding='utf-8'))
assert failure['native_invoked'] is False
files=failure['only_next_selector_correction'];assert len(files)==11
label='P5-FINANCIAL-SNAPSHOT-ARCH-FILES-93ae'
subprocess.run([sys.executable,'-I',str(root/'.cache/continuation-20261024/freeze_committed_source.py'),str(tree),label],cwd=root,check=True)
archive=parent/label;before=json.loads((old/'manifest.json').read_text(encoding='utf-8'));after=json.loads((archive/'manifest.json').read_text(encoding='utf-8'))
delta=[p for p in before['files'] if before['files'][p]!=after['files'][p]];assert delta==['docs/HANDOFF.md'],delta
assert set(before['files'])==set(after['files'])
(archive/'source-input-qualification.json').write_bytes(json.dumps({'head':after['head'],'earlier_x86_head':before['head'],'delta_only_coordination':delta,'original_router_failure':'file-only selector preflight / no native run','corrected_only':files,'source_test_package_grant_plan_config_exact':True},indent=2).encode('utf-8'))
subprocess.run([sys.executable,'-I',str(root/'.cache/continuation-20261024/run_existing_tree_router.py'),str(tree),str(archive),'P5-FINANCIAL-SNAPSHOT-ARCH11-ARM',*files],cwd=root,check=True)
