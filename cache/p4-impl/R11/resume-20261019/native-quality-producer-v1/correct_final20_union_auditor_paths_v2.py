"""Preserve terminal-auditor metadata path stop; do not repeat any test."""
from pathlib import Path
import hashlib
import json

HERE=Path(__file__).resolve().parent
old=HERE/'audit_final20_union76_source20_test24.py'
new=HERE/'audit_final20_union76_source20_test24_v2.py'
assert not new.exists()
text=old.read_text(encoding='utf-8')
assert text.count('source20_test22')==2
new.write_bytes(text.replace('source20_test22','source20_test24').encode())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
stop=HERE/'final20-union-auditor-metadata-path-stop-correction.json'
assert not stop.exists()
stop.write_bytes((json.dumps({
    'status':'AUDITOR_FILENOTFOUND_STOP_BEFORE_RECEIPT_NO_RUNTIME_RERUN',
    'old_helper_sha256':sha(old),'new_helper_sha256':sha(new),
    'two_host_inner_filename_literals_corrected_only':True,
    'runtime_and_source_bytes_unchanged':True,
},indent=2)+'\n').encode())
exec(compile(new.read_bytes(),str(new),'exec'),{'__file__':str(new),'__name__':'__main__'})
