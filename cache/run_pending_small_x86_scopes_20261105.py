from pathlib import Path
import subprocess,sys,json
root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/continuation-20261024/linux-archives';runner=root/'.cache/continuation-20261024/run_pinned_linux.py'
scopes=[
 ('P5-READER-SNAPSHOT-A-REMEDY','P5-READER-A-NEW44-OLD-X86',['tests/unit/store/test_reader_abort_snapshot.py','tests/unit/store/test_reader.py']),
 ('P5-AUDIT-ABORT-B-FIRST','P5-AUDIT-B-NEW14-OLD-X86',['tests/unit/store/test_audit_abort.py','tests/unit/store/test_e4_audit.py']),
 ('P5-STREAM-LIFETIME-f9c92','P5-STREAM-LIFETIME-NEW9-OLD3-X86',['tests/unit/adapters/test_stream_delivery_lifetime.py','tests/unit/adapters/binance/test_user_stream.py','tests/unit/adapters/bybit/test_user_stream.py','tests/unit/adapters/okx/test_user_stream.py']),
 ('P5-CODEC-ROW-WITNESS-9351','P5-CODEC-ROW-WITNESS-NEW1-X86',['tests/unit/service/test_control_fallback_codec.py::test_canonical_row_payload_damage_is_refused_under_unchanged_native_head'])]
for archive,label,selectors in scopes:
 print(json.dumps({'starting':label,'mode':'FIRST_X86_UNCOLLECTED_SCOPE_ONLY'}),flush=True)
 subprocess.run([sys.executable,'-I','-X','utf8',str(runner),str(base/archive),label,*selectors],cwd=root,check=True)
 print(json.dumps({'completed':label}),flush=True)
