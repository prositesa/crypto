from pathlib import Path
import json,subprocess,sys
R=Path('C:/Users/NSDAA/CRYPTO');E=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer/claimed-unknown-notstarted-preflight-20261106';F=R/'.cache/p6-full-closure/claimed-root12-20261106'
m=json.loads((F/'manifest.json').read_text(encoding='utf-8'));assert m['head']=='580b163f8ad3a955d667a9855fd3ac12f7b8d71c' and m['file_count']==2345 and m['all_git_blobs_match']
nodes=(E/'candidate-v1/ORDINARY_SELECTORS.txt').read_text(encoding='utf-8').splitlines();nodes=[n for n in nodes if n];assert len(nodes)==7 and all(n.startswith('tests/') and '::test_' in n for n in nodes)
subprocess.run([sys.executable,'-I','-B','-X','utf8',str(R/'.cache/p6-full-closure/frozen_native.py'),'pytest',str(F),'P6-CLAIMED-NOTSTARTED-FIRST37-X86-20261106','A',*nodes],cwd=R,check=True)
