"""Static CACHE preparation only; never imports target code or contacts a target."""
from pathlib import Path
import ast
import hashlib
import json
import difflib

C = Path('C:/Users/NSDAA/CRYPTO')
A = Path(__file__).resolve().parent
P7 = A.parent / 'p7-test2-ttl-held-custody-20261125'
P6 = C / '.cache/integration/p6-core-portal-held-custody-01a20b61/v5-two-pid-provenance-read'

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def definitions(raw):
    return {x.name:x for x in ast.parse(raw).body if isinstance(x,(ast.FunctionDef,ast.ClassDef))}

def shape(node):
    return ast.dump(node,include_attributes=False)

def segment(raw,node):
    return ast.get_source_segment(raw,node)

p7raw = (P7 / 'native_readonly_probe.py').read_text(encoding='utf-8')
p6raw = (P6 / 'native_readonly_probe.py').read_text(encoding='utf-8')
assert sha((P7 / 'native_readonly_probe.py').read_bytes()) == '364175c3330a08c80804552c7c0f10f411aba5f341fa91eba0d7e7693ff56a41'
assert sha((P6 / 'native_readonly_probe.py').read_bytes()) == '96e21169cfb1418945243c0a53e3b3b56c677833d8cda97ca67e643d6d1d96d8'
p7defs, p6defs = definitions(p7raw), definitions(p6raw)
generic = ('numeric_process','_fd_snapshot','_bounded_proc_read','_tcp_associations','provenance_metadata')
dependencies = ('ObservationRefusedError','require','identity','canonical','close_all','proc_numbers','pidfd_number','process_from_held','active')
for name in dependencies:
    assert shape(p7defs[name]) == shape(p6defs[name]), name
fixed = segment(p6raw,p6defs['fixed_provenance'])
fixed = fixed.replace('rejected5645_birth32703047', 'rejected6404_birth33203044')
fixed = fixed.replace('provenance_metadata(5645, 32703047, alive=alive)', 'provenance_metadata(6404, 33203044, alive=alive)')
fixed = fixed.replace('        "prior_parent69_birth_only": 1952192,\n', '')
assert '5645' not in fixed and '1952192' not in fixed and '32703047' not in fixed
helpers = '\n\n\n'.join(segment(p6raw,p6defs[name]) for name in generic) + '\n\n\n' + fixed
raw = p7raw.replace('if TYPE_CHECKING:\n', 'if TYPE_CHECKING:\n    from collections.abc import Callable\n', 1)
raw = raw.replace('PRIVATE_MODE = 0o700\n', 'PRIVATE_MODE = 0o700\nTCP_TABLE_BYTES = 262144\nTCP_MIN_COLUMNS = 10\nEXE_LINK_BYTES = 4096\n', 1)
capture_marker = 'def capture() -> dict[str, Any]:'
assert raw.count(capture_marker) == 1
raw = raw.replace(capture_marker, helpers + '\n\n\n' + capture_marker, 1)
old = '        lock = runner_lock()\n'
new = '''        lock = runner_lock()
        old_namespace = body.get("namespaces", {})
        same_context = (
            boot == body.get("boot_id")
            and namespace["mandatory"] == old_namespace.get("mandatory")
            and namespace["time_interface"]["state"]
            == old_namespace.get("time_interface_state_only")
        )
        provenance = (
            fixed_provenance(lambda: active(timer))
            if same_context
            else {
                "state": "UNOBSERVED_RECORDED_BOOT_NAMESPACE_CHANGED",
                "classification_or_cleanup_authorized": False,
            }
        )
'''
assert raw.count(old)==1
raw=raw.replace(old,new,1)
old = '            "root_process_ownership": "UNASSESSED_NO_ABSENCE_OR_DISPOSITION_CLAIM",\n'
new = old + '            "fixed_two_pid_provenance": provenance,\n            "public_executable_binary_location_may_be_read": True,\n            "argv_env_cwd_privateFDtarget_payload_read": False,\n'
assert raw.count(old)==1
raw=raw.replace(old,new,1)
ast.parse(raw)
(A / 'native_readonly_probe.py').write_text(raw,encoding='utf-8',newline='\n')
(A / 'original_namespace_source.txt').write_bytes((P7 / 'original_namespace_source.txt').read_bytes())
host = (P7 / 'capture_once.py').read_text(encoding='utf-8')
host = host.replace('READ-P7-TEST2-TTL-28065DCD-20261125','READ-P7-TEST2-ROOT6404-28065DCD-20261125')
ast.parse(host)
(A / 'capture_once.py').write_text(host,encoding='utf-8',newline='\n')
newdefs=definitions(raw)
for name in generic:
    assert shape(newdefs[name]) == shape(p6defs[name]), name
for name,node in p7defs.items():
    if name!='capture':
        assert shape(newdefs[name]) == shape(node), name
hostdefs=definitions(host)
assert all(shape(hostdefs[name])==shape(node) for name,node in definitions((P7/'capture_once.py').read_text(encoding='utf-8')).items())
assert 'DIAG-P6-' not in raw and '66488808' not in raw and '23074372' not in raw
program = 'from __future__ import annotations\n'.encode() + (A/'original_namespace_source.txt').read_bytes() + b'\n' + raw.replace('from __future__ import annotations\n','',1).encode()
compile(program,'NATIVE_PROGRAM.py.txt','exec')
(A/'NATIVE_PROGRAM.py.txt').write_bytes(program)
diff=''.join(difflib.unified_diff(p7raw.splitlines(True),raw.splitlines(True),fromfile='P7.reviewed364175',tofile='P7.fixed6404.readonly'))
(A/'SOURCE_DELTA.patch').write_text(diff,encoding='utf-8',newline='\n')
proof={
    'purpose':'P7_FIXED6404_PUBLIC_READ_PREPARATION_NOT_EXECUTED',
    'source_head':'73768959738008a3ae79e310128c6d67f3198fbf',
    'target':'test2',
    'P7_base_probe_sha256':sha((P7/'native_readonly_probe.py').read_bytes()),
    'P6_generic_probe_sha256':sha((P6/'native_readonly_probe.py').read_bytes()),
    'P6_generic_helpers_AST_identical':list(generic),
    'P6_helper_dependencies_AST_identical_to_P7':list(dependencies),
    'P7_existing_definitions_AST_identical_except_capture':[name for name in p7defs if name!='capture'],
    'host_all_function_class_AST_unchanged':True,
    'host_only_changed_constant':'fresh fixed LABEL',
    'fixed_projection_delta':'6404 expected33203044 plus69 fresh birth; no P6 PID/birth facts retained',
    'capture_delta':'sameboot/ns-gated fixed provenance before original final held/named/2s active check; original P7 scope retained',
    'mechanics_new':False,
    'network_Linux_native_or_effect_executed':False,
    'original_linux_control_result_sha256':sha((P6/'CONTROL-RESULT.json').read_bytes()),
    'original_linux_control_archive_sha256':'deb67e9dc21a108286353e051e1781ec4a7353dd7448f55edf19f60c932f8400',
    'Linux_reuse_scope':'unchanged helpers/dependencies only; genuine own UID child O_PATH/exe+LISTEN22022; not native Root/classification/phase',
    'original_P6_v5_review_sha256':sha((P6/'independent-workflow-review.json').read_bytes()),
    'original_P7_first_read_review_sha256':sha((P7/'independent-workflow-review.json').read_bytes()),
    'privacy':'exe link reveals only binary filesystem location; no argv/env/cwd/private FD targets/content or socket payload; addresses discarded; no ownership classification',
}
(A/'REUSE_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'native_probe_sha256':sha((A/'native_readonly_probe.py').read_bytes()),'host_sha256':sha((A/'capture_once.py').read_bytes()),'native_program_sha256':sha(program),'native_program_bytes':len(program),'proof_sha256':sha((A/'REUSE_PROOF.json').read_bytes())}))
