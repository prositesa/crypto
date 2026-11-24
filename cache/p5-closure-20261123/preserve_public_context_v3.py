"""Preserve owned coordination/tools and retire only the two finished static scratch caches."""
import hashlib
import json
import os
from pathlib import Path
import shutil

root=Path(__file__).resolve().parents[2]
canonical=Path('C:/Users/NSDAA/CRYPTO')
area=canonical/'.cache/integration/public-market-20261124'
names=['resolve_deribit_delivery.py','record_deribit_review_fixes.py','record_public_round.py','public_release_receipts.py','check_public_release_receipts.py','finalize_public_candidate.py','record_public_pregate_repair.py','record_public_seed.py','prepare_public_deploy.py','preserve_public_context_v3.py','review/public-market-deribit-startup-review-0665.json','review/public-market-final-review-e7b1.json']
files={}
for name in names:
    relative=Path('.cache/p5-closure-20261123')/name
    source=root/relative
    destination=canonical/relative
    assert source.resolve().is_relative_to(root.resolve()) and destination.resolve().is_relative_to(canonical.resolve())
    assert not source.is_symlink() and not destination.is_symlink()
    body=source.read_bytes()
    destination.parent.mkdir(parents=True,exist_ok=True)
    if destination.exists():
        assert destination.read_bytes()==body,relative
    else:
        destination.write_bytes(body)
    assert destination.read_bytes()==body
    files[relative.as_posix()]=hashlib.sha256(body).hexdigest()
receipt=area/'preserved-root-public-context-v3.json'
assert not receipt.exists()
receipt.write_text(json.dumps(files,indent=2),encoding='utf-8')
preparation={'grade':'TOOL_REPORTED_STATIC_PREPARATION_ONLY_NOT_A_FROZEN_RECEIPT','strict_mypy': [{'code_equivalent_commit':'1581ee9a1d03357f61d6bd90af4a431b48e3439c','files':3,'exit':0,'stdout':'Success: no issues found in 3 source files'},{'source_commit':'7e65a727467d440d66de4b11488e5c9830211ecc','files':2,'exit':0,'stdout':'Success: no issues found in 2 source files'}],'full_pregate_required':True,'cleaned_scratch':[]}
def on_error(error):
    raise error
for name in ['mypy-public-static-repair-e7b1','mypy-public-seed-20261124']:
    cache=canonical/'.cache'/name
    assert cache.resolve()==Path('C:/Users/NSDAA/CRYPTO/.cache')/name
    assert cache.resolve().parent==(canonical/'.cache').resolve()
    assert cache.is_dir() and not cache.is_symlink() and not cache.is_junction()
    count=0
    for directory,dirs,names_now in os.walk(cache,followlinks=False,onerror=on_error):
        for entry in [*dirs,*names_now]:
            path=Path(directory)/entry
            assert not path.is_symlink() and not path.is_junction()
        count+=len(names_now)
    preparation['cleaned_scratch'].append({'path':str(cache),'derived_files':count,'verified_containment':True})
    (area/'reported-static-preparation-and-scratch.json').write_text(json.dumps(preparation,indent=2),encoding='utf-8')
    shutil.rmtree(cache)
    assert not cache.exists()
print('Preserved',len(files),'owned files; retired two verified completed static caches')
