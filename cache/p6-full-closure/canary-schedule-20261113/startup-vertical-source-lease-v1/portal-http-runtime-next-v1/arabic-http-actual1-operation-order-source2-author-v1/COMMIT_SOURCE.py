from pathlib import Path
import hashlib
import json
import subprocess
from datetime import datetime, timezone

W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-portal-arabic-assets')
E = Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1/arabic-http-actual1-operation-order-source2-author-v1')
def git(*args):
    return subprocess.run(['git', *args], cwd=W, capture_output=True, check=True).stdout.decode('utf-8').strip()
proofraw = (E/'f1/SOURCE_PROOF.json').read_bytes()
assert hashlib.sha256(proofraw).hexdigest() == 'abfabfd39b5bb1ed71db277058b4304513fa6d6182c968a2d515c6bd27f451de'
proof = json.loads(proofraw)
assert git('rev-parse','HEAD') == 'e1111ef8823f82b8884b145ad31afc16c83b39bd'
assert git('branch','--show-current') == 'codex/p6-portal-arabic-assets'
expected = ['AGENTS.md', 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md', 'src/trader_dash/app.py', 'tests/architecture/test_tripwires.py']
assert git('diff','--name-only').splitlines() == expected
assert not git('diff','--cached','--name-only')
for path, sha in (proof['source2'] | proof['held_source2'] | proof['docs2_after']).items():
    assert hashlib.sha256((W/path).read_bytes()).hexdigest() == sha, path
hfproof = json.loads((E/'f1/HANDOFF_UPDATE.json').read_text(encoding='utf-8'))
assert hashlib.sha256((W/'docs/HANDOFF.md').read_bytes()).hexdigest() == hfproof['after']
git('diff','--check')
git('add','--',*expected)
assert git('diff','--cached','--name-only').splitlines() == expected
git('commit','-m','fix(portal): order original operation captures after dependencies')
head = git('rev-parse','HEAD')
tree = git('rev-parse','HEAD^{tree}')
assert not git('status','--porcelain')
git('push','origin','HEAD:refs/heads/codex/p6-portal-arabic-assets')
remote = git('ls-remote','origin','refs/heads/codex/p6-portal-arabic-assets').split()[0]
assert remote == head
receipt = {'at':datetime.now(timezone.utc).isoformat(),'source_head':head,'source_tree':tree,'remote_verified':remote,'physical_clean':True,'source2':proof['source2'],'held2':proof['held_source2'],'docs2_same_fix':proof['docs2_after'],'own_HF_sha256':hfproof['after'],'commit_scope':expected,'runtime':'UNRUN: source-only; prior actualFIRST1 RED retained; remaining102/newARCH6 UNRUN'}
(E/'f1/SOURCE_COMMIT.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(receipt,ensure_ascii=False,indent=2))
