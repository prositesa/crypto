from pathlib import Path
import subprocess,sys,json
root=Path('C:/Users/NSDAA/CRYPTO');tree=root/'.claude/worktrees/snapshot-replay-scope';archive=root/'.cache/continuation-20261024/linux-archives/P5-SNAPSHOT-CURRENT-13c33';m=json.loads((archive/'manifest.json').read_text(encoding='utf-8'))
selectors=sorted(n for n in m['files'] if n.startswith('tests/architecture/') and Path(n).name.startswith('test_') and n.endswith('.py'));assert len(selectors)==11
subprocess.run([sys.executable,'-I','-X','utf8',str(root/'.cache/continuation-20261024/run_existing_tree_router.py'),str(tree),str(archive),'P5-SNAPSHOT-CURRENT-ARCH11-ARM',*selectors],cwd=root,check=True)
