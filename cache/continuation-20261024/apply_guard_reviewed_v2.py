from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys
import tomllib
root=Path('C:/Users/NSDAA/CRYPTO');tree=root/'.claude/worktrees/codex-phase4-integration'
cache=root/'.cache/continuation-20261024';area=cache/'phase4-guard-dependency/source-review';proposal=area/'combined-repair-v2'
sha=lambda b:hashlib.sha256(b).hexdigest()
red=cache/'linux-archives/P4-GUARD-REGRESSION-RED/P4-GUARD-ORIGINAL-REGRESSION'
result=json.loads((red/'result.json').read_bytes())
assert result['exit']==1 and result['source_unchanged']
assert result['log_sha256']=='e88c2c8c603cf1a8849701d60173b5208e1d8414bbe86e9e8615124d8276de74'
log=(red/'run.log').read_text(encoding='utf-8');assert '23 failed, 10 passed' in log and 'ERROR collecting' not in log
assert sha((proposal/'kr4-independent-review.json').read_bytes())=='32dacd5b129a7ce6dd0ed5c4f70ae6f7e0ee10c18c3623ec32c3e9b5ef244c94'
review=json.loads((proposal/'review.json').read_bytes())
assert sha((proposal/'combined-minimal-repair.patch').read_bytes())==review['v2_patch_sha256']
assert not subprocess.check_output(['git','-c','core.fsmonitor=false','status','--porcelain=v1'],cwd=tree,text=True).strip()
for name,pins in review['changes'].items():
    current=tree/name;data=(proposal/Path(name).name).read_bytes()
    assert sha(current.read_bytes())==pins['original_sha256']
    assert sha(data)==pins['v2_proposal_sha256']
    ast.parse(data);current.write_bytes(data)
test=tree/'tests/safebox/test_guard_rules.py';text=test.read_text(encoding='utf-8')
assert sha(test.read_bytes())=='5600082d8788e4709457bec175b512ce009f2708fda5bf0be7930d39663dc770'
helpers=(proposal/'helper-tests-after-red.py').read_bytes();assert sha(helpers)=='7279338fbb47868d6a8ca968cb800f57dad6f3b35a63a478e50ba41d926e12b3'
controls=(area/'combined-repair/cancel-sentinel-controls.py').read_bytes();assert sha(controls)=='6e3bbf0af88ae76e9c9774db6528ab69caa2c955d0799769ceee9a390b8b294b'
text='from decimal import Inexact, localcontext\nfrom trader_safebox.guard.money import exact_decimal\n'+text
text+='\n\n'+helpers.decode()+'\n\n'+controls.decode()
ast.parse(text);test.write_text(text,encoding='utf-8',newline='\n')
manifest=tree/'src/trader_safebox/data/MANIFEST.toml';text=manifest.read_text(encoding='utf-8');rows=tomllib.loads(text)['file']
for name in [*review['changes'],'tests/safebox/test_guard_rules.py']:
    old=next(row['sha256'] for row in rows if row['path']==name);new=sha((tree/name).read_bytes())
    needle=f'path = "{name}"\nkind = "FILE"\nsha256 = "{old}"';assert text.count(needle)==1
    text=text.replace(needle,f'path = "{name}"\nkind = "FILE"\nsha256 = "{new}"',1)
manifest.write_text(text,encoding='utf-8',newline='\n')
subprocess.run([sys.executable,'-I',str(cache/'refresh_guard_test_manifest.py')],cwd=root,check=True)
out=area/'root-v2-application.json';assert not out.exists()
out.write_text(json.dumps({'status':'REVIEWED_V2_APPLIED_AFTER_ACTUAL_23_ASSERTION_FAILURES_NOT_YET_GREEN','original_red':result,'source_review_sha256':sha((proposal/'kr4-independent-review.json').read_bytes()),'new_helper_controls':12,'cancel_sentinel_controls':2,'new_frozen_edits':0,'checks_pending':True},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'applied_files':list(review['changes']),'controls_added':14,'requires_format_and_manifest_refresh':True}),flush=True)
