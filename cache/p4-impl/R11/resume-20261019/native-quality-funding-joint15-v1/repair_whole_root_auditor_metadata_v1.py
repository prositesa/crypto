"""Preserve a metadata-only auditor stop; adapt to the normal CLI's concise stdout."""
import hashlib
import json
from pathlib import Path

here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
path = here / 'audit_combined_whole_root.py'
old = path.read_bytes()
backup = here / 'audit_combined_whole_root-original-host-payload-assumption.py'
assert not backup.exists()
backup.write_bytes(old)
needle = b"assert collections.Counter(map(canon,stdout_reports))==collections.Counter(map(canon,raw_reports.values()))"
assert old.count(needle) == 1
replacement = b"""# The ordinary host CLI prints progress and counts, not the three inner payloads.
assert not stdout_reports
assert 'started tools' in stdout and 'started pytest-A' in stdout and 'started pytest-B' in stdout
assert (summary['verdict']+' '+freeze['label']+':') in stdout
assert summary['counts']['pytest-A'] == raw_reports['pytest-A']['steps']['pytest-A']['report']['outcomes']
assert summary['counts']['pytest-B'] == raw_reports['pytest-B']['steps']['pytest-B']['report']['outcomes']"""
path.write_bytes(old.replace(needle, replacement))
receipt = here / 'whole-root-auditor-metadata-stop-and-repair-v1.json'
assert not receipt.exists()
receipt.write_text(json.dumps({'status':'METADATA_AUDITOR_ASSUMPTION_STOP_PRESERVED_AND_REPAIRED','original_auditor_sha256':sha(backup),'repaired_auditor_sha256':sha(path),'stopped_at':'line51 host stdout payload equality','actual_host_payload_markers':0,'reason':'Normal authoritative CLI has concise status/counts stdout; complete inner payloads are in the three raw logs.','product_source_gate_ledger_locks_reports_or_expected_verdict_changed':False,'product_whole_gate_result':'RED retained'},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'receipt':str(receipt),'sha256':sha(receipt)}))
