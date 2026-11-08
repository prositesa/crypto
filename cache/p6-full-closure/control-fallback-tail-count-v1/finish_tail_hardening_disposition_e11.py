from __future__ import annotations

import ast
import hashlib
import json
import subprocess
from pathlib import Path

r = Path('C:/Users/NSDAA/CRYPTO')
w = r / '.claude/worktrees/p6-control-native-tail'
q = r / '.cache/p6-full-closure/control-fallback-tail-count-v1'
source = '2363d3cdc34a4724311baa555ceaf9832b866207'
base = 'b2d8e0bb5e6dafebdaacfe31cecbd3b26fbb7263'
frontier_path = q / 'HARDENING_CURRENT_IMPORT_FRONTIER_E11.json'
frontier = json.loads(frontier_path.read_text(encoding='utf-8'))
assert frontier['source'] == source and frontier['closure_modules'] == 736
assert frontier['changed_vs_b2_and_c7'] == ['src/trader/sys/service/control_fallback_codec.py']
codec = 'src/trader/sys/service/control_fallback_codec.py'
old = ast.parse(subprocess.check_output(['git', '-C', str(w), 'show', f'{base}:{codec}']).decode('utf-8'))
new = ast.parse((w / codec).read_text(encoding='utf-8'))
h3 = ast.parse((w / 'tests/hardening/h3/test_write_paths.py').read_text(encoding='utf-8'))
sets = {}
for node in h3.body:
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id in {'FACTORY_NAMES', 'TRANSPORT_NAMES'}:
        assert isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name) and node.value.func.id == 'frozenset'
        sets[node.target.id] = sorted(ast.literal_eval(node.value.args[0]))


def references(tree: ast.AST, names: list[str]) -> list[str]:
    out = []
    for node in ast.walk(tree):
        match = isinstance(node, ast.Name) and node.id in names
        match |= isinstance(node, ast.Attribute) and node.attr in names
        match |= isinstance(node, ast.ImportFrom) and any(a.name in names for a in node.names)
        match |= isinstance(node, ast.Import) and any(a.name.rsplit('.', 1)[-1] in names for a in node.names)
        if match:
            out.append(ast.dump(node, include_attributes=False))
    return sorted(out)


footprints = {}
for label, names in sets.items():
    a, b = references(old, names), references(new, names)
    assert a == b == []
    footprints[label] = {'names': names, 'before': a, 'after': b, 'equal': True}
def security_footprint(tree: ast.AST):
    live = []
    builders = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and isinstance(node.value, ast.Constant) and node.value.value is True:
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any((n.attr if isinstance(n, ast.Attribute) else getattr(n, 'id', '')) in {'live_authorized', '_live_authorized'} for n in targets):
                live.append(ast.dump(node, include_attributes=False))
        if isinstance(node, ast.FunctionDef) and node.name == 'build_golive_package':
            builders.append(ast.dump(node, include_attributes=False))
    return {'live_flag_true_assignments': live, 'golive_builder_definitions': builders}
assert security_footprint(old) == security_footprint(new) == {'live_flag_true_assignments': [], 'golive_builder_definitions': []}
old_literals = [n.value for n in ast.walk(old) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
new_literals = [n.value for n in ast.walk(new) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
assert old_literals == new_literals
control_rows = []
catalogues = {}
for path in sorted((w / 'tests/hardening/h5/rows').glob('*.json')):
    data = path.read_bytes()
    value = json.loads(data.decode('utf-8'))
    rows = value if isinstance(value, list) else value.get('rows', [])
    assert not any(s in data.decode('utf-8') for s in ('control_fallback_codec', 'any(data[end:])'))
    catalogues[path.relative_to(w).as_posix()] = {'sha256': hashlib.sha256(data).hexdigest(), 'rows': len(rows)}
    for row in rows:
        if isinstance(row, dict) and 'trader.sys.control' in str(row.get('module')):
            control_rows.append({'id': row.get('id'), 'module': row.get('module'), 'kind': row.get('kind'), 'killing': row.get('killing')})
assert len(catalogues) == 8 and len(control_rows) == 15
result = {
    'status': 'CLOSED0_H1_H5_INPUT_RUNTIME_CALLEE_DISPOSITION_QUALIFIED_NO_SPECIFIC_REPLAY',
    'reviewer': '/root/e11_takeover independent bounded source review extension',
    'source': source,
    'relative_to': [base, 'c7dcde111b50107ad165f474618c384b33471b14'],
    'frontier': {'path': str(frontier_path), 'sha256': hashlib.sha256(frontier_path.read_bytes()).hexdigest(), 'root_modules': 51, 'closure_modules': 736, 'topology_paths_exact_prior': True, 'only_changed_closure_module': codec, 'other735_current_blob_inputs_exact_b2_and_c7': True, 'ALL_hardening_py_json_fixture_inputs_exact_b2_and_c7': True},
    'findings': [],
    'specific_H1_H5_runtime_callee_or_digest_pinned_paths_affected': [],
    'per_family_runtime_disposition': {
        'H1': 'Potentialimport via test_instances/test_mutations -> emergency_entry -> app -> safety_boot ->codec. emergency_entry53 imports JsonLog underTYPE_CHECKING; actualH1 paths use WriterInstanceLock, EmergencyModePorts/FakeStepJournal and test_instances._ports. Actualmarker is fixture data; no ControlFiles/ControlRuntime/SafetyRuntime creation or codec invocation. Allactualcallees/fixtures byteexact.',
        'H2': 'Potentialimport via test_emergency_store -> integrationtest_emergency_entry (Immediate) ->app, or test_mutations ->emergency_entry. Actualtest_emergency_store112-148 constructs EmergencyModePorts marker=RecordingFallback(), not realControlFallback. Its writer/config fixtures and actual emergency algorithms unchanged; reflection/compiler operands target originalobjects, notcodec. No decode called.',
        'H3': 'Potentialimport through test_write_paths/service_app and its gate_adversary/secret_canary consumers. service_app used for JsonLog; run_emergency calls original emergency_entry.main ->build_ports166-178 marker=LogMarker(log), notControlFiles. Composedadmin case613-640 instantiates separate AdminApi/AdminPorts withDATAports, not production safetycomposition. TripwireAuthorityState signature/store tests inspect or mutate Authority source/signature; no nativefallback decoded. Actualglobal AST scanner footprints below remainequal.',
        'H4': 'No potentialcodec import reach from anyH4root in conservativecurrentclosure. RealH4 dynamic compilers target recon/protection/venue functions/fixtures, allbyteexact; no added import or new codec dependency.',
        'H5': 'Potentialimport via patient_kills->test_engine->test_app->service_app->safety_boot. Actualpatient killers call only originalengine_rig/ExecEngine scenarios; no production safety factory or filesystemfallback created. ALL8catalogue inputs exact, no codec target/operand/filename/digest pin. Fifteen controlmodule rows inspected: CF02/03/04 AuthorityState killers use tests.unit.control.support.authority ->RecordingFallback; CF06/emergencyDB/H1M11 use _ports/RecordingFallback orFakeStepJournal; H3M15/M21/M22/G2 are unchanged static/syntactic checks; package/livegate/action fixtures likewise use DATAcontrol sources. Existing mutationanchors andtargetsource digests remain exact. No hardeningcase invokes the changedpredicate.',
    },
    'global_AST_scanner_disposition': {
        'H3_transport_factory_references_calls': footprints,
        'H3_live_flag_and_package_builder_global_src_scans': {'before': security_footprint(old), 'after': security_footprint(new), 'equal': True},
        'all_AST_string_literals_exact': True,
        'scoped_scans': 'test_live_unreachable112-120 scans Store SQL/Python, CONTROL imports and Authority/admin_wiring durableflags; no changedfile there.123-127 inspects AuthorityState ctor/signature/imports (exact). E16_MODULES172-180 covers CONTROL directory+execution.emergency, notservicecodec; bytesunchanged. SourcePackage/sharedscanner files andallgrants/config/canonicalRow inputs remain exact via735closure+solemoduleinverse.',
        'no_source_digest_exemption': 'No matchingcodec targetorhashpin in catalogue. CurrentwholeGit/image/artifact identities MUST change/rebuild normally; this doesnotreuse oldsource/image hashes asnewacceptance.',
    },
    'catalogue_inputs': catalogues,
    'control_catalogue_rows_actual_killer_frontier': control_rows,
    'actual_native_production_affected_paths_outside_H1_H5': ['ControlFiles.read ->original os.pread bytes->codec.decode', 'safety_boot._read_companions ->original os.pread bytes->codec.decode'],
    'required_checks_not_waived': 'Root current4control modules genuinelyaffected and currentPG188 remainsstaticONLY. WholeTrain7/currentall-owner/requiredhardening/fullgate/nativeARM/default500/16MiB2048row/build/deploy/phaseacceptance remainOPEN until actual normalqualification. No1325replay needed solelyfor cumulativePG350file note; no blanketwaiver/nativeH1-H5PASS/mergeACK isgiven.',
    'executions': 'No product/test imports, functions, native/Docker/router orhostbenchmarks; AST/Gitblob/JSON source-only.',
    'shared_inbox_ACK': 'NOT_TOUCHED; RootaloneACKs aftercanonicalresponse',
}
p = q / 'HARDENING_RUNTIME_SCANNER_CATALOGUE_DISPOSITION_E11.json'
p.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
assert subprocess.check_output(['git', '-C', str(w), 'rev-parse', 'HEAD'], encoding='utf-8').strip() == source
assert not subprocess.check_output(['git', '-C', str(w), 'status', '--porcelain'], encoding='utf-8').strip()
print(json.dumps({'path': str(p), 'sha256': hashlib.sha256(p.read_bytes()).hexdigest(), 'control_rows': len(control_rows), 'H1_H5_specific_replay': []}, indent=2))
