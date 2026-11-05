from pathlib import Path
import subprocess,sys,json
root=Path('C:/Users/NSDAA/CRYPTO');tree=root/'.claude/worktrees/project-status-remaining-dd262f';archive=root/'.cache/continuation-20261024/linux-archives/P5-ENTRY-BRIDGE-CURRENT-17624'
proof=json.loads((archive/'current-input-qualification.json').read_text(encoding='utf-8'));assert proof['status'].startswith('PREPARED_UNRUN')
subprocess.run([sys.executable,'-I','-X','utf8',str(root/'.cache/continuation-20261024/run_existing_tree_router.py'),str(tree),str(archive),'P5-ENTRY-BRIDGE-ARCH11-ARM',*proof['new_current_architecture']],cwd=root,check=True)
