"""Preserve v1 metadata stop and adapt ONLY normal host-output binding; no gate rerun."""
import difflib
import hashlib
import json
from pathlib import Path

base = Path(__file__).resolve().parent
old = base/'audit_combined_whole_independent_r11_v1.py'
raw = old.read_bytes()
sha = lambda b:hashlib.sha256(b).hexdigest()
assert sha(raw) == 'c2bbae62c2cdb5843b251a9d027c29a74b01416d95239e774da990ae04605afb'
stop = {'status':'AUDITOR_METADATA_ASSUMPTION_STOP_NOT_PRODUCT_FAILURE','original_auditor_sha256':sha(raw),'executed_once_after_root_terminal':True,'host_receipt_sha256':'24bdaf10e799aa5a0be7bd3b6c5be2aa4dba29c6e98187dba7c228b8779eb64a','exception':'AssertionError at v1 line100: Counter host LINUX-GATE-RESULT markers expected equal raw3 payloads; normal host stdout contains starts/status/summary, markers are only in original logs. No result JSON was written.','actual_product_verdict':'RED; new VEN-1 separately reported, not affected by this audit metadata stop','repair_scope':'Derivative v2 changes normal host-output assertions and output filename only; preserves raw3 marker/command/summary bindings and all source/freeze checks; original v1 and terminal raws immutable.'}
stop_path=base/'combined-whole-independent-v1-metadata-stop.json'
assert not stop_path.exists()
stop_path.write_bytes((json.dumps(stop,indent=2)+'\n').encode())
text=raw.decode()
before='    assert Counter(map(canon,printed))==Counter(map(canon,reports.values()))'
after='''    assert printed==[]  # Normal host wrapper prints statuses; raw3 retain original payloads.
    host_text=host_stdout.read_text(encoding="utf-8")
    assert host_text.splitlines()[0]==f"gate {freeze['label']}: image {summary['image']['tag']}, logs .cache/linux-gate/{freeze['label']}/run-0001"
    assert {line for line in host_text.splitlines() if line.startswith("started ")}=={"started tools","started pytest-A","started pytest-B"}
    for finding in summary["findings"]:
        assert host_text.count("  - "+finding)==1
    for note in summary["notes"]:
        assert host_text.count("  note: "+note)==1
    expected_status=f"{summary['verdict']} {freeze['label']}: {len(summary['findings'])} finding(s) against the ledger; pytest-B {summary['counts']['pytest-B']}; pytest-A {summary['counts']['pytest-A']}; .cache/linux-gate/{freeze['label']}/run-0001"
    assert host_text.splitlines()[-1]==expected_status'''
assert text.count(before)==1
text=text.replace(before,after)
before_name='target=HERE/"combined-whole-independent-completed-peer-r11-v1.json"'
after_name='target=HERE/"combined-whole-independent-completed-peer-r11-v2.json"'
assert text.count(before_name)==1
text=text.replace(before_name,after_name)
assert text.replace(after,before).replace(after_name,before_name)==raw.decode()
new=base/'audit_combined_whole_independent_r11_v2.py'
assert not new.exists()
new.write_bytes(text.encode())
diff=''.join(difflib.unified_diff(raw.decode().splitlines(True),text.splitlines(True),fromfile=old.name,tofile=new.name))
(base/'combined-whole-independent-auditor-v2-metadata-only.diff').write_bytes(diff.encode())
print(json.dumps({'new_auditor_sha256':sha(new.read_bytes()),'stop_sha256':sha(stop_path.read_bytes()),'metadata_only_inverse_exact':True}))
