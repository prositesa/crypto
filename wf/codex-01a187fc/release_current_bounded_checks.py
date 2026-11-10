from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair/r2'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1'
pg6 = json.loads((B / 'current-pregate/RESULT.json').read_bytes())
pg5 = json.loads((Q / 'root-fields-517-pregate/RESULT.json').read_bytes())
assert all(p['exit'] == 0 and p['included_RAW_and_all_metadata_before_after_exact'] for p in (pg6, pg5))
raw_review = (Q / 'RECON_QUALITY_COPY_FIELDS_CLOSURE_REVIEW.json').read_bytes()
assert hashlib.sha256(raw_review).hexdigest() == '52e56ba047397918e0cc30ef341cf8b24e1868c1cb53d2ddf4bf96fc4fc823fe'
assert json.loads(raw_review)['status'] == 'CLOSED0_SOURCE_ONLY'
sel6 = [
 'tests/unit/deploy/test_si9_route_b_controls.py::test_step4_state_name_pins_equal_the_measured_original_sets',
 'tests/unit/deploy/test_si9_route_b_controls.py::test_step4_clean_exec_serves_same_state_under_owned_descriptor_pressure',
 'tests/unit/scaffold/test_linux_gate_precondition.py::test_control_module_top_level_is_definitions_only',
 'tests/unit/scaffold/test_linux_si9_root_control.py::test_route_b_oracle_pin_covers_the_complete_native_source_and_its_assertions',
 'tests/unit/scaffold/test_linux_si9_root_control.py::test_route_b_oracle_loads_only_its_closed_namespace_builtins_and_pinned_names',
 'tests/unit/scaffold/test_linux_si9_root_control.py::test_route_b_tables_equal_every_harness_pin_and_refuse_each_change',
]
sel5 = [item['selector'] for item in json.loads((Q / 'UID_QUALITY_FIELDS_FROZEN.json').read_bytes())['selectors']]
assert len(sel5) == 12
for path, value in [(B / 'ROOT_BOUNDED_SELECTORS.json', sel6), (Q / 'ROOT_FIELDS517_SELECTORS.json', sel5)]:
    assert not path.exists()
    path.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
hf = R / 'docs/HANDOFF.md'
raw = hf.read_bytes()
lines = raw.decode('utf-8').replace('\r\n', '\n').splitlines(keepends=True)
hits = [i for i, line in enumerate(lines) if line.startswith('ANSWER ') and 'Bothcurrent63affectedlegs actualCOMPLETE' in line]
assert len(hits) == 1
lines[hits[0]] = f'ANSWER {stamp} TO ROOT: Current Source qualification TERMINAL both defaultcanonical3da9PG EXIT0/CLEAN/publicRAW+allGitmetadata held: P6c4cfe124 2512/2512,63actualToolpaths; QUALITY517176914 2563/2564,207actualToolpaths/protectedNAMEphysicalUNREAD_UNQUALIFIED. SAME independent qualitybatch finding QUALITY-COPY-HELPER-01 CLOSED0_SOURCE_ONLY report52e56ba0 exactonefieldswitness+2controls/old20held. RootRELEASES exact22quality and exact6P6 changed/failed companion controls as bounded DIAGNOSTIC_NOT_QUALIFYING through unchanged845wrapper, OWNnewdetachedfrozen Ws, literalAST/noreservedrequest/publicRAWbeforeafter. Old6a24 A/B each7386P3F1skip remainRED; no7386repeat or wholequalification. Actualnative after local diagnostics, no imagebuild until currentinputproof; prepared6a24driver unused/supersededbyc4, old52a tar retained. E11S9 bridge samelease ongoing; noServicecallsite/effect/midnightcredit. NoClaudeinboxpoll, no useract/productionchanges, full5/6OPEN.\n'
states = {
 'P6 SI9 authenticated initialization and recovery': 'Rootrepairc4cfe124/defaultcanonicalPG0/all2512RAWheld/current63toolpaths. Exactfailed3+changedtable/oracle3 bounded diagnostic localA released ownfrozenW; native follows actualresult. Original6a24 A/B7386P3F1skip each retainedRED. Currentimage/R8/KIT/nativeRootroles/release/full6OPEN.',
 'P5 PRICE native target integration': 'Quality517/defaultcanonicalPG0/public2563+metadata2564/protectedphysicalUNQUALIFIED; SAMEbatch finding CLOSED0_SOURCE_ONLY52e56ba0. Root exact22 bounded diagnostic localA released ownfrozenW, then native/changedfailedPAPERcase. No performance/TCP/acceptedorder claim; full5OPEN.'
}
for title, state in states.items():
    hits = [i for i, line in enumerate(lines) if line.startswith('| ' + title + ' |')]
    assert len(hits) == 1
    lines[hits[0]] = f'| {title} | Root01a187fc / win-naji | {state} |\n'
hits = [i for i, line in enumerate(lines) if line.startswith('- إصلاح النسخ المتكرر اجتاز الفحص السابق')]
assert len(hits) == 1
lines[hits[0]] = '- إصلاح النسخ المتكرر اجتاز الفحص الساكن الحالي، وأُغلقت ملاحظة المراجعة على المصدر المحدد. يبدأ التحقق التنفيذي من الحالات٢٢؛ لا تحسن أداء مثبت ولا أمر تجريبي مقبول بعد، والتشغيل الكامل باقي.\n'
assert hf.read_bytes() == raw
hf.write_text(''.join(lines), encoding='utf-8', newline='\n')
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
for args in [['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Release bounded checks on both qualified repaired sources'], ['push', 'origin', 'main']]:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env, check=True)
print('CURRENT_PG_AND_REVIEW_RECORDED_BOUNDED_CHECKS_RELEASED')
