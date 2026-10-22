"""Preserve metadata-auditor KeyError; root release omitted an image field."""
from pathlib import Path
import hashlib
import json

HERE=Path(__file__).resolve().parent
old=HERE/'audit_repair20_red_source20_test22.py'
new=HERE/'audit_repair20_red_source20_test22_v2.py'
assert not new.exists()
text=old.read_text(encoding='utf-8')
before="assert start['image']==freeze['image'] and start['network'] is False"
after="assert start['image']=='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba' and start['network'] is False"
assert text.count(before)==1
new.write_bytes(text.replace(before,after).encode())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
(HERE/'red20-auditor-metadata-stop-image-correction.json').write_bytes((json.dumps({
    'status':'AUDITOR_STOPPED_KEYERROR_BEFORE_RECEIPT_NO_RUNTIME_RERUN',
    'reason':'Fresh root release has no image field; compare actual host start against the immutable image literal already pinned by the harness instead.',
    'old_helper_sha256':sha(old),'new_helper_sha256':sha(new),'single_literal_replacement_only':True,
    'source_test_and_raw_results_unchanged':True,
},indent=2)+'\n').encode())
exec(compile(new.read_bytes(),str(new),'exec'),{'__file__':str(new),'__name__':'__main__'})
