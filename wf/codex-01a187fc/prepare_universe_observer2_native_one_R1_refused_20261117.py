from pathlib import Path
import ast
import hashlib
import json

R=Path('C:/Users/NSDAA/CRYPTO');sha=lambda raw:hashlib.sha256(raw).hexdigest()
P=Path(r'\\?\C:\Users\NSDAA\CRYPTO\.cache\p6-full-closure\native-execution-prerequisites-20261107\native-paper-entry-preflight-v1\nonempty-recovery-v1\s0b-replay-index-v1\work-lifetime-refusal-v1\market-child\expiry-outcome\prewrite-stale-repair-v1\clock-publication-remedy-v1\genuine-native-paper-default-factory-r17-v1\default-bootstrap-b3-v1\constructive-birth4-v1\quote-statistics-route-preflight-v1\readiness-return-observer-r1-v1\integration-native-one-preparation-v1')
D=R/'.cache/p5-universe-observer2-native-one-preparation'
assert not D.exists();D.mkdir(parents=True)
old=(P/'run_native_readiness_one_r2.py').read_bytes();assert sha(old)=='15733c2bad7e0e33edf8c2b82e4ad2ce1e68a4977f41774cb74729c02bb67c2e'
changes={
'15243c1f0012013b944c98ff14d7f3f5068a897f7f6f9cab97f7e0eeca08db69':'8362a456b014b0d544c50f6ac7f5a95029b3f40717b39967fc01fa03441369eb',
'32c35d37e20aa65f77b188991d6f068df425f30860bfb0a7c48b361d8a04380f':'1815b5e098cdd06f366fc47486ffb7afb36c9cb89862f402e371571dc913aa0b',
'd59dc7b07595fb61c43cbe01edad8444882a2b0b5f6d2cebc8eaf5b58db30439':'357355aab2f2df6a37e8853f50ea9cfbb30324b332a0f31f90d7108eec767718',
'4fc437cca3f1b377eb72c50664fad46707d6faba36ed085a61f542bc78842a14':'6e1cd0b98520416c7d48082072debece4884dc4783744b0b42023261076fa2b6',
'p5-native-readiness-return-one-a':'p5-native-universe-producer-one-a',
'p5-native-readiness-return-one/DIAG-P5-NATIVE-READINESS-RETURN-ONE-A':'p5-native-universe-producer-one/DIAG-P5-NATIVE-UNIVERSE-PRODUCER-ONE-A',
'DIAG-P5-NATIVE-READINESS-RETURN-ONE-A':'DIAG-P5-NATIVE-UNIVERSE-PRODUCER-ONE-A',
'TEMPORARY_ORIGINAL_READINESS_RETURN_FIRST_FAILED_CASE_ONLY':'TEMPORARY_ORIGINAL_UNIVERSE_PRODUCERS_FIRST_FAILED_CASE_ONLY',
'49f9b222d815e2d73d678568405e8a00d524dad02566e80e0df7a4c75ee62c77':'5f93df728d89083791464040863dc425b081b461c64461e0f26eda7aa8592171',
'readiness output may be absent on PASS':'universe producer output may be absent on PASS',
}
text=old.decode('utf-8')
for before,after in changes.items():
    assert before in text,before;text=text.replace(before,after)
reverse=text
for before,after in reversed(list(changes.items())):reverse=reverse.replace(after,before)
assert reverse.encode()==old
run=D/'run_native_one.py';run.write_text(text,encoding='utf-8');compile(text,str(run),'exec')
old_archive=(P/'archive_native_readiness_one.py').read_bytes();assert sha(old_archive)=='3cf8c8fdee9e7c9d162b105291729ebaf99875ca9414dae7abba9254392800db'
arc=old_archive.decode('utf-8')
for before,after in list(changes.items())[4:7]:arc=arc.replace(before,after)
a=arc.index('def parse_readiness_line(');b=arc.index("result={'at':",a);old_block=arc[a:b]
block='''def parse_producer_line(line):
    prefix = "NATIVE_UNIVERSE_PRODUCERS "
    assert line.startswith(prefix) and len(line) <= 32768
    value = ast.literal_eval(line[len(prefix):])
    assert type(value) is tuple and len(value) == 10
    waits, snapshot, callback_errors, seen, overflow, invalid, restore_errors, restored, unattributed, rows = value
    assert all(type(x) is int and x >= 0 for x in (waits, callback_errors, restore_errors, unattributed))
    assert snapshot in ("NOT_CAPTURED", "MULTIPLE_WAITS", "INVALID_OWNER_OR_LOOKUP", "INVALID_CHILDREN", "INVALID_TASK_KIND", "CAPTURE_FAILED", "CAPTURED_ORIGINAL_CHILDREN")
    assert type(snapshot) is str and type(restored) is bool
    assert all(type(values) is tuple and len(values) == 4 and all(type(x) is int and x >= 0 for x in values) for values in (seen, overflow, invalid))
    assert type(rows) is tuple and len(rows) <= 32
    roles = ("READ_ONCE", "REST_FAILURE", "UPDATE", "JOB_HANDLED")
    exceptions = ("MarketRestError", "ValueError", "TypeError", "RuntimeError", "AssertionError", "CancelledError", "OTHER_EXCEPTION")
    faults = ("THROTTLED", "BANNED", "BUDGET_REFUSED", "TIMEOUT", "UNREACHABLE", "REJECTED", "SERVER_ERROR", "UNREADABLE", "UNKNOWN_FAULT")
    counts = [0, 0, 0, 0]
    for row in rows:
        assert type(row) is tuple and len(row) == 4
        role, event, owner, data = row
        assert type(role) is str and role in roles and type(event) is str and type(owner) is str and owner in ("PAPER", "UNATTRIBUTED")
        assert type(data) is tuple
        index = roles.index(role)
        counts[index] += 1
        if event != "RETURN":
            assert (role in ("READ_ONCE", "UPDATE") and event == "UNWIND") or (role == "JOB_HANDLED" and event == "HANDLED")
            assert len(data) == 1 and type(data[0]) is str and data[0] in exceptions
        elif role == "READ_ONCE":
            assert len(data) == 1 and (type(data[0]) is bool or data[0] == "INVALID_RETURN")
        elif role == "REST_FAILURE":
            assert (len(data) == 1 and data[0] in ("INVALID_ERROR", "INVALID_ERROR_DATA", "INVALID_ERROR_FIELDS", "OTHER_OPERATION")) or (len(data) == 6 and data[0] in ("USD_M", "COIN_M") and data[1] in faults and all(x is None or type(x) is int for x in data[2:]))
        else:
            assert role == "UPDATE" and ((len(data) == 1 and data[0] == "INVALID_UPDATE") or (len(data) == 2 and data[0] in ("USD_M", "COIN_M", "UNKNOWN_VENUE") and type(data[1]) is bool))
    assert all(counts[i] <= 8 and seen[i] - overflow[i] == counts[i] and invalid[i] <= seen[i] for i in range(4))
    assert unattributed == sum(row[2] == "UNATTRIBUTED" for row in rows)
    return {"wait_seen": waits, "snapshot": snapshot, "callback_errors": callback_errors, "seen": seen, "overflow": overflow, "invalid": invalid, "restoration_errors": restore_errors, "tool_restored": restored, "unattributed": unattributed, "rows": rows}

producer_packets = []
producer_errors = []
producer_marker_count = 0
native_log = (N/'ARCHIVED_router-pytest-A.log').read_text(encoding='utf-8') if 'router-pytest-A.log' in pins else ''
for line_number, line in enumerate(native_log.splitlines(), 1):
    if not line.startswith('NATIVE_UNIVERSE_PRODUCERS '):
        continue
    producer_marker_count += 1
    if len(producer_packets) >= 4:
        continue
    try:
        producer_packets.append({'log_line': line_number, **parse_producer_line(line)})
    except (SyntaxError, ValueError, TypeError, AssertionError) as error:
        if len(producer_errors) < 4:
            producer_errors.append({'log_line': line_number, 'type': type(error).__name__})

'''
arc=arc[:a]+block+arc[b:]
old_fields="'readiness_packets':readiness_packets,'readiness_parse_errors':readiness_errors,'readiness_marker_count':readiness_marker_count,'readiness_extra_markers':max(0,readiness_marker_count-4)"
new_fields="'producer_packets':producer_packets,'producer_parse_errors':producer_errors,'producer_marker_count':producer_marker_count,'producer_extra_markers':max(0,producer_marker_count-4)"
assert old_fields in arc;arc=arc.replace(old_fields,new_fields)
reverse_arc=arc.replace(block,old_block).replace(new_fields,old_fields)
for before,after in reversed(list(changes.items())[4:7]):reverse_arc=reverse_arc.replace(after,before)
assert reverse_arc.encode()==old_archive
archive=D/'archive_native_one.py';archive.write_text(arc,encoding='utf-8');tree=ast.parse(arc);compile(tree,str(archive),'exec')
fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='parse_producer_line');namespace={'ast':ast};exec(compile(ast.Module(body=[fn],type_ignores=[]),'<parser-only>','exec'),namespace)
parse=namespace['parse_producer_line']
sample=(1,'CAPTURED_ORIGINAL_CHILDREN',0,(1,1,0,0),(0,0,0,0),(0,0,0,0),0,True,0,(('REST_FAILURE','RETURN','PAPER',('USD_M','UNREADABLE',200,None,None,None)),('READ_ONCE','RETURN','PAPER',(False,))))
assert parse('NATIVE_UNIVERSE_PRODUCERS '+repr(sample))['seen']==(1,1,0,0)
assert parse("NATIVE_UNIVERSE_PRODUCERS (0, 'NOT_CAPTURED', 0, (0,0,0,0), (0,0,0,0), (0,0,0,0), 0, True, 0, ())")['rows']==()
try:parse('NATIVE_UNIVERSE_PRODUCERS __import__("os").getcwd()')
except ValueError:pass
else:raise AssertionError('nonliteral accepted')
receipt=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113/universe-observer2-test1-integration-20261117-v1/SOURCE_INTEGRATION.json';receipt_raw=receipt.read_bytes();assert sha(receipt_raw)=='723843fde98365613c851f6a3a27bf1181cb086fe0d91b1f66f8e3121b2bd292'
proof={'runner_path':str(run),'runner_sha256':sha(run.read_bytes()),'archive_path':str(archive),'archive_sha256':sha(archive.read_bytes()),'original_runner':sha(old),'original_archive':sha(old_archive),'whole_runner_inverse_fixed_pins_scope_only':True,'whole_archive_inverse_only_fixed_paths_and_bounded_marker_parser':True,'parser_controls':'PASS stdlib only; safe packet/empty/nonliteral refusal','integration_path':str(receipt),'integration_sha256':sha(receipt_raw),'one_selector':True,'maxfail':1,'runtime':'UNRUN','retirement':'8362 -> byteexact574 AFTER terminalarchive, already authorized conditional byRoot'}
(D/'RUNTIME_PREPARATION.json').write_text(json.dumps(proof,sort_keys=True,indent=2),encoding='utf-8')
print(json.dumps({**proof,'preparation_sha256':sha((D/'RUNTIME_PREPARATION.json').read_bytes())}))
