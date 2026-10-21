"""Adopt v3 only after reviewed source, Linux41 and actual staged CLI acceptance."""
import hashlib
import json
from pathlib import Path

root=Path(__file__).resolve().parent
expected={'install_verified_dsh.py':'b3e9398aa56b954a2d7563c6061f1c576f4f10618c75e385342dd5166b9079fa',
          'test_install_verified_dsh.py':'9cbf105ca107b86742ea9acf86c5a3debb81e4da46637b64d50bf8f205aec6f2'}
previous=json.loads((root/'adoption-receipt.json').read_text())['files']
assert json.loads((root/'independent-installer-review-v3.json').read_text())['status']=='CLEAR_SOURCE_ONLY_FOR_FIXED_STAGED_EXTENSION'
linux=json.loads((root/'installer-v3-linux-tests-receipt.json').read_text())
offline=json.loads((root/'installer-v3-offline-real-run2-receipt.json').read_text())
assert linux['exit']==offline['exit']==0
assert linux['source_before']==linux['source_after']==expected
assert offline['source_sha256']==expected['install_verified_dsh.py']
actual=json.loads((root/'installer-v3-offline-real-run2.stdout.txt').read_text())
assert actual['status']=='passed' and actual['no_downloader_injection'] and actual['HOME_unchanged']
for name,sha in expected.items():
    assert hashlib.sha256((root/name).read_bytes()).hexdigest()==previous[name], 'Preserve unexpected root edits'
    data=(root/'candidates-v3'/name).read_bytes()
    assert hashlib.sha256(data).hexdigest()==sha
    (root/name).write_bytes(data)
target=root/'adoption-v3-receipt.json'
assert not target.exists()
receipt={'status':'adopted v3','files':expected,'replaced_root_v2':previous,
         'source_review':'independent-installer-review-v3.json',
         'Linux41':'installer-v3-linux-tests-receipt.json',
         'actual_staged_CLI':'installer-v3-offline-real-run2-receipt.json',
         'original_INFRA_run1_preserved':True,'router_changed':False}
target.write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(receipt,indent=2))
