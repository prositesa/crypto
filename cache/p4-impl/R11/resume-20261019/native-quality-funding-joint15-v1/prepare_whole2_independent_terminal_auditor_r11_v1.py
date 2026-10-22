"""Prepare terminal-only derivative; no runtime or partial raw access."""
import ast
import difflib
import hashlib
import json
from pathlib import Path

BASE=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
source=BASE/'audit_combined_whole_independent_r11_v2.py'
assert sha(source)=='7727ee166a81510cfbe5657591f5d0176d48f60ddf9fa974252bff3e31fdae1e'
original=source.read_text(encoding='utf-8')
text=original
changes=[
 ('combined-whole-host-result.json','combined-whole2-host-result.json'),
 ('combined-whole-before.json','combined-whole2-before.json'),
 ('58be854910cec3741664edb41a4619621b1fb3ddd56367606f5528f4eefb1cbd','994a06110781dfc8c65a50fb5c095b777c56630fb0ab56cda2029fb2655480af'),
 ('354b3dbfcb4e97f192039cc430084387ddc533c2','ab15454a1b8ee8cf7cf2718aa0108f1792333c20'),
 ('combined-whole-host.stdout.txt','combined-whole2-host.stdout.txt'),
 ('combined-whole-host.stderr.txt','combined-whole2-host.stderr.txt'),
 ('run-0001','run-0002'),
 ('combined-whole-independent-completed-peer-r11-v2.json','combined-whole2-independent-completed-peer-r11-v1.json'),
 ('COMPLETED_COMBINED_WHOLE_INDEPENDENT_RAW_SOURCE_AUDIT','COMPLETED_COMBINED_WHOLE2_INDEPENDENT_RAW_SOURCE_AUDIT'),
]
for old,new in changes:
    assert old in text,old
    text=text.replace(old,new)
old='        assert sha(HERE/n)==freeze[key]==expected'
new='        assert sha(HERE/n)==expected  # Historical focused ancestors; current freeze binds245 below.'
assert text.count(old)==1
text=text.replace(old,new)
marker='    assert load(native_peer)["native172_pass"]'
insert='''
    repair=HERE/"venue-guard-repair-v1"
    root245=repair/"actual245-completed-root-audit-v1.json"
    peer245=repair/"actual-focused-independent-completed-peer-r11-v1.json"
    assert sha(root245)==freeze["focused245_root_sha256"]=="80d8e3444e5d317f7e1fc45f66a74b1c4c40696c2732529a2c2519aeb120e8ef"
    assert sha(peer245)==freeze["focused245_peer_sha256"]=="29a3159bb3457b3520dc8906d40bff1fff4fe93e5bef1da60191d695e6d8809f"
    assert load(peer245)["actual245_pass"] and not load(peer245)["whole_or_full_R11_acceptance"]
    packet3=repair/"packet.json"
    assert sha(packet3)=="f9eb9110cb077b1c36ff8b6e19c3ba53a0be8132a249b4bd475b4647f5965a6f"
    assert all(pins[n]==sha(ROOT/n)==h for n,h in load(packet3)["candidate_pins"].items())
    old_combined=ROOT/".cache/linux-gate/R11-QUALITY-FUNDING-CANONICAL/run-0001"
    old_red_peer=HERE/"combined-whole-RED-independent-completed-peer-r11-v3.json"
    old_raw_peer=HERE/"combined-whole-independent-completed-peer-r11-v2.json"
    assert sha(old_red_peer)=="516aaf9db310ff7254eb82a18de4ab9eaf1a654561ba61982cd47f21b52f7173"
    assert sha(old_raw_peer)=="fc106567a80f42fe418fdcd6f6b110c7eaa21e3be89abf0b84a45e07887ffd1e"
    assert load(old_red_peer)["gate_verdict"]=="RED" and not load(old_red_peer)["acceptance_eligible"]
    assert all(sha(old_combined/n)==h for n,h in load(old_raw_peer)["raw_pins"].items())
    assert sha(old_combined/"summary.json")==freeze["original_combined_RED_summary_sha256"]=="bcb8564ed3957dc321adc3ac15d20352b3086deee01557675fe94d3a013ca0d2"
    assert freeze["run"]=="run-0002"
'''
assert text.count(marker)==1
text=text.replace(marker,marker+insert)
old='''    expected_status=f"{summary['verdict']} {freeze['label']}: {len(summary['findings'])} finding(s) against the ledger; pytest-B {summary['counts']['pytest-B']}; pytest-A {summary['counts']['pytest-A']}; .cache/linux-gate/{freeze['label']}/run-0002"
    assert host_text.splitlines()[-1]==expected_status'''
new='''    legs_text="; ".join(f"{name} {dict(counts)}" for name,counts in summary["counts"].items())
    where=f".cache/linux-gate/{freeze['label']}/run-0002"
    if summary["verdict"]=="GREEN":
        expected_status=f"GREEN {freeze['label']}: ledger-exact ({len(ledger['pytest'])} pytest, {len(ledger['mypy'])} mypy, {len(ledger['skips'])} skip entries); {legs_text}; {where}"
    else:
        expected_status=f"RED {freeze['label']}: {len(summary['findings'])} finding(s) against the ledger; {legs_text}; {where}"
    assert host_text.splitlines()[-1]==expected_status'''
assert text.count(old)==1
text=text.replace(old,new)
ast.parse(text)
out=BASE/'audit_combined_whole2_independent_r11_v1.py'
assert not out.exists()
out.write_bytes(text.encode('utf-8'))
diff=''.join(difflib.unified_diff(original.splitlines(True),text.splitlines(True),fromfile=source.name,tofile=out.name))
(BASE/'whole2-independent-auditor-metadata-derivation.diff').write_bytes(diff.encode())
proof={'status':'PREPARED_TERMINAL_ONLY_NOT_EXECUTED_NO_PARTIAL_RAW_READ','source_auditor_sha256':sha(source),'new_auditor_sha256':sha(out),'fresh_freeze_sha256':sha(BASE/'combined-whole2-before.json'),'new_head':'ab15454a1b8ee8cf7cf2718aa0108f1792333c20','current_run':'run-0002','derivation_diff_sha256':sha(BASE/'whole2-independent-auditor-metadata-derivation.diff'),'changes':'Fresh filenames/head/freeze/run only; current245root+peer+candidate pins, immutable old combinedRED proof/raw pins retained; normal host status formatter matches source gate_main for BOTH GREEN and RED and preserves actual counts order rather than guessing completion order. All raw3 commands/image/locks/baseline/known8 failure fingerprints/115skips/6mypy/source980/SAME2/981 checks retained.','preparation_operations':'AST/hash/script write only, no imports/execute of this auditor, no tests/Docker/current partial logs or actual/HF/SAME2/Git/sync mutation.','execution_condition':'Only after explicit root terminal, run with exact root terminal host receipt SHA argument. Count actual whole outcomes, never forecast or individual successful IDs from q raw.','builder_sha256':sha(Path(__file__))}
target=BASE/'whole2-independent-terminal-auditor-preparation-r11-v1.json'
assert not target.exists()
target.write_bytes((json.dumps(proof,indent=2)+'\n').encode())
print(json.dumps({'auditor':str(out),'auditor_sha256':sha(out),'preparation_sha256':sha(target),'executed':False}))
