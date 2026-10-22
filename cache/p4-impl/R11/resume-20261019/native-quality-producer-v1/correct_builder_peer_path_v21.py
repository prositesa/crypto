"""Metadata selector correction only; preserve every preimage before preparation."""
from pathlib import Path
import hashlib
import json

HERE = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
path = HERE/'prepare_matrix76_harness_v21.py'
backup = HERE/'prepare_matrix76_harness_v21.before-peer-path-fix.py'
assert not backup.exists()
backup.write_bytes(path.read_bytes())
text = path.read_text(encoding='utf-8')
old = "peer = HERE.parent/'native-quality-source20-test21-independent-peer-r11-v1.json'"
new = "peer = HERE/'native-quality-source20-test21-independent-peer-r11-v1.json'"
assert text.count(old) == 1
path.write_bytes(text.replace(old,new).encode())
assert path.read_bytes() == backup.read_bytes().replace(old.encode(),new.encode())
continuity = HERE/'source20-test21-continuity-worker-01a16039.json'
before = HERE/'source20-test21-continuity-worker-01a16039.before-peer-path-fix.json'
assert not before.exists()
before.write_bytes(continuity.read_bytes())
value = json.loads(continuity.read_bytes())
assert value['source_test_peer'] == '../native-quality-source20-test21-independent-peer-r11-v1.json'
value['source_test_peer'] = 'native-quality-source20-test21-independent-peer-r11-v1.json'
continuity.write_bytes((json.dumps(value,indent=2)+'\n').encode())
receipt = HERE/'matrix76-builder-peer-path-correction.json'
assert not receipt.exists()
receipt.write_bytes((json.dumps({'status':'METADATA_PATH_ONLY_CORRECTION_BEFORE_ANY_PREPARATION_OR_RUN',
    'helper_before_sha256':sha(backup),'helper_after_sha256':sha(path),
    'literal_single_replacement_only':True,'candidate_source_tests_unchanged':True,
    'continuity_preimage_sha256':sha(before),'continuity_corrected_sha256':sha(continuity),
},indent=2)+'\n').encode())
print(json.dumps({'receipt':str(receipt),'sha256':sha(receipt),'helper_sha256':sha(path)}))
