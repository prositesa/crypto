from pathlib import Path
import ast,hashlib,json
R=Path(r'C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-current-status-startup'
B=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E=B/'root-remaining235-v1/failed3-mapping-repair-v1';assert not E.exists()
claim_path=B/'root-remaining235-v1/failed3-mapping-claim-v2/CLAIM.json';claim=json.loads(claim_path.read_text(encoding='utf-8'));print('CLAIM',json.dumps(claim,indent=2))
sha=lambda v:hashlib.sha256(v).hexdigest()
core='tests/unit/service/test_brain_current_status.py';native='tests/safebox/attestd/test_current_status_native_execution.py'
expected={core:'3a11d113259fb264501e48ca9c3b82ac7145b9dee97bb2c6b0e4203dc47b312b',native:'77c1f3653eb3ac68b98fa4dbad85bb77af035bb044000478dada17a4fefe09cc'}
raw={n:(W/n).read_bytes() for n in expected};assert {n:sha(v) for n,v in raw.items()}==expected
E.mkdir()
for n,data in raw.items():(E/(('CORE' if n==core else 'NATIVE')+'_BEFORE.py')).write_bytes(data)
after={}
text=raw[core].decode('utf-8');tree=ast.parse(text);fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='retire_current_from_native');old=ast.get_source_segment(text,fn)
old_doc='''    """Join original Runner codec/parser and Core consumer after measured cleanup.

    The caller's real HelperSession fixture owns native terminal/EOF/FD proof;
    these bytes and ordinary-UID/profile leaves do not prove production roles.
    """'''
new_doc='''    """Join original Runner output/refusal mapping and the Core consumer.

    The caller owns real fixture terminal/EOF/FD proof for output, or verifies
    no Root grant/descriptor for pre-start refusal. These bytes and ordinary
    UID/profile leaves do not prove production roles or authentication.
    """'''
assert old.count(old_doc)==1;new=old.replace(old_doc,new_doc,1)
old_hash='''    assert row["stdout_sha256"] == hashlib.sha256(stdout).hexdigest()
    assert row["stderr_sha256"] == hashlib.sha256(stderr).hexdigest()'''
new_hash='''    if row["type"] == "account.status.output":
        assert row["stdout_sha256"] == hashlib.sha256(stdout).hexdigest()
        assert row["stderr_sha256"] == hashlib.sha256(stderr).hexdigest()
    else:
        assert row["type"] == "account.status.refused"
        assert stdout == b""
        assert stderr == b""
        assert runner_current.read_output(row, []) == (stdout, stderr)'''
assert new.count(old_hash)==1;new=new.replace(old_hash,new_hash,1);assert text.count(old)==1;text=text.replace(old,new,1);ast.parse(text);after[core]=text.encode('utf-8')
text=raw[native].decode('utf-8');anchor='from trader_domain.clock import ManualClock\n';assert text.count(anchor)==1;text=text.replace(anchor,'from trader_domain.brain_wire import BrainReason\n'+anchor,1)
old_reason='                    assert report.reason.value == "CLI_ERROR"\n';new_reason='                    assert report.reason is BrainReason.CLI_ERROR\n';assert text.count(old_reason)==1;text=text.replace(old_reason,new_reason,1)
tree=ast.parse(text);fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='test_actual_core_preflight_denial_cancels_eligibility_without_root_launch');old=ast.get_source_segment(text,fn)
anchor='''                    assert report.signed_in is None
                    assert not value.runtime._current_status_pending'''
replacement='''                    assert report.signed_in is None
                    assert report.version_ok is None
                    assert report.auth_method is None
                    assert report.reason is BrainReason.CLI_ERROR
                    assert not value.runtime._current_status_pending'''
assert old.count(anchor)==1;new=old.replace(anchor,replacement,1);assert text.count(old)==1;text=text.replace(old,new,1);ast.parse(text);after[native]=text.encode('utf-8')
# Recheck both pins immediately before the authorized source2 writes.
assert {n:(W/n).read_bytes() for n in expected}==raw
for n,data in after.items():
 (W/n).write_bytes(data);(E/(('CORE' if n==core else 'NATIVE')+'_AFTER_INITIAL.py')).write_bytes(data)
record={'claim_commit':'797692fc3a15bff956e090a08d171e5b4a269713','claim_sha256':sha(claim_path.read_bytes()),'before':expected,'after':{n:sha(v) for n,v in after.items()},'scope':'existing bridge closed output/refused mapping only, strict enum oracle and3 preflight unknown-field assertions only'}
(E/'IMPLEMENTATION.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8',newline='\n');print(json.dumps(record,indent=2))