"""Emit only claimed/preimage-matched reviewed cache candidates for apply_patch."""
import difflib
import hashlib
import json
import re
import sys
from pathlib import Path

root=Path('C:/Users/NSDAA/CRYPTO')
here=Path(__file__).resolve().parent
claimed=json.loads((here/'actual-elevenpath-claim-before-code.json').read_text())['paths']
group=sys.argv[1]
specs=[]
if group=='domain':
    frozen=json.loads((here/'domain-candidates-static-v2.json').read_text())
    for name,row in frozen['files'].items():
        specs.append(('src/trader_domain/'+name,here/'domain-candidates-v2/trader_domain'/name,row['candidate']['sha256']))
elif group=='app':
    frozen=json.loads((here/'app-candidates-freeze-v7.json').read_text())
    for relative,sha in frozen['candidates'].items():
        specs.append(('src/'+relative,here/'app-candidates-v7'/relative,sha))
elif group=='tests':
    specs=[
        ('tests/unit/risk/test_paper_fee_model.py',here/'test-candidates/tests/unit/risk/test_paper_fee_model.py','bc9124765d6abe852899e0fda4f98ac780cf14b923f8f59ceaf189df90b8c332'),
        ('tests/unit/ctl/test_paper_fee_wiring.py',here/'test-candidates/tests/unit/ctl/test_paper_fee_wiring.py','f8a3021d84b9c69d825c8f21d6b1125b0b53e06aa1d74dbf524e3e13cf1730d5'),
        ('tests/unit/risk/test_owned_account_source.py',here/'test-candidates/tests/unit/risk/test_owned_account_source.py','96912676111af2210ac193c9f33438434036fcd14c12f63b223d85a93ff80661'),
        ('tests/unit/ctl/test_stage_a_wiring.py',here/'test-candidates/tests/unit/ctl/test_stage_a_wiring.py','9d881ed2f729aa12629a3bc7ad91441f69b93e943eacff40bd3d844611df2376'),
    ]
else:
    raise ValueError('unknown bounded patch group')
patch=['*** Begin Patch']
pins={}
for relative,candidate,sha in specs:
    assert relative in claimed
    target=root/relative
    actual=hashlib.sha256(target.read_bytes()).hexdigest() if target.exists() else None
    assert actual==claimed[relative],(relative,actual,claimed[relative])
    assert hashlib.sha256(candidate.read_bytes()).hexdigest()==sha,(str(candidate),hashlib.sha256(candidate.read_bytes()).hexdigest())
    after=candidate.read_text(encoding='utf-8')
    if target.exists():
        patch.append('*** Update File: '+relative)
        delta=list(difflib.unified_diff(target.read_text(encoding='utf-8').splitlines(),after.splitlines(),n=3))[2:]
        patch.extend('@@' if re.match(r'^@@ -\d',line) else line for line in delta)
    else:
        patch.append('*** Add File: '+relative)
        patch.extend('+'+line for line in after.splitlines())
    pins[relative]=hashlib.sha256(after.encode()).hexdigest()
patch.append('*** End Patch')
print(json.dumps({'patch':'\n'.join(patch)+'\n','normalized_source_pins':pins}))
