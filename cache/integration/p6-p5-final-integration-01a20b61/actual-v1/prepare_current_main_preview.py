import json,os,re,subprocess
from pathlib import Path
A=Path(__file__).resolve().parent/'current-main-preview';A.mkdir(exist_ok=False)
R=Path('C:/Users/NSDAA/CRYPTO');M='ccf08ed81bc201191ff03377b89ea63e86254cf2';H='5a9cec63fcb1e350f2da8f4b7c16cbc987d63a44'
(A/'objects').mkdir()
E=dict(os.environ,GIT_OBJECT_DIRECTORY=str(A/'objects'),GIT_ALTERNATE_OBJECT_DIRECTORIES=str(R/'.git/objects'),GIT_OPTIONAL_LOCKS='0')
def git(*args):return subprocess.run(['git',*args],cwd=R,env=E,capture_output=True)
delta=git('diff','--name-only','5c80b9acb91472a7a33c56f11387b0f9dcaad969',M,'--','.',':(exclude)docs/**').stdout.decode().splitlines()
expected=['deploy/router/start-public-market.sh','scripts/public_liquidation_recorder.py','scripts/public_market_history.py','tests/unit/scaffold/test_public_liquidation_recorder.py','tests/unit/scaffold/test_public_market_history.py','tests/unit/scaffold/test_public_market_reconcile.py','tests/unit/scaffold/test_public_market_startup.py']
assert delta==expected,delta
assert not git('diff','--name-only','5a45ee2835ab5def9cc311811740999d0b890b4e',M,'--','.',':(exclude)docs/**').stdout.strip()
r=git('merge-tree','--write-tree','--messages',H,M)
assert r.returncode in (0,1),(r.returncode,r.stderr)
(A/'stdout.txt').write_bytes(r.stdout);(A/'stderr.txt').write_bytes(r.stderr)
tree=r.stdout.decode().splitlines()[0]
conflicts=sorted(set(m.group(1) for m in re.finditer(r'^CONFLICT .* in (.+)$',r.stdout.decode(),re.M)))
assert all(x.startswith('docs/') for x in conflicts),conflicts
for path in expected:
 assert git('rev-parse',f'{tree}:{path}').stdout==git('rev-parse',f'{M}:{path}').stdout,path
record={'head':H,'current_main':M,'main_source_exact5a45':True,'preview_tree':tree,'exit':r.returncode,'conflicts':conflicts,'public7_exactMain':expected,'foreign_source_conflicts':[],'actual_source_write':False}
(A/'PREVIEW.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print(json.dumps(record))
