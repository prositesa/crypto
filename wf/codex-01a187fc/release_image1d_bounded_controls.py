from pathlib import Path
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair/r2/image-data-rebind'
pg = json.loads((B / 'root-current-pregate/RESULT.json').read_bytes())
assert pg['exit'] == 0 and pg['included_RAW_and_all_metadata_before_after_exact'] and pg['physical_included_count'] == 2512
assert pg['head'] == '1d1d08a8f9aa0c4bda2a0d2bba749451450e63ea' and len(pg['actual_affected_paths']) == 63
selectors = ['tests/unit/deploy/test_si9_route_b_controls.py', 'tests/unit/scaffold/test_linux_si9_root_control.py']
path = B / 'ROOT_1D_BINDING_SELECTORS.json'
assert not path.exists()
path.write_text(json.dumps(selectors, indent=2) + '\n', encoding='utf-8')
hf = R / 'docs/HANDOFF.md'
raw = hf.read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
old = 'RootNOWcurrentDEFAULTPG ownrun-p6-image1d-pg/all2512RAW, UIDuniquegovernedcacheKIT/table successor preparationongoing no moretrackededit.'
assert text.count(old) == 1
text = text.replace(old, 'Current1dDEFAULTPG TERMINAL0/CLEAN/all2512RAWbeforeafterexact/actual63Toolpaths. RootRELEASES boundedDIAGNOSTIC localA WHOLEtwoexistingchanged-inputbindingmodules (RouteBglobalR8/size/formatallfixtureflows andcontrolscriptoracle importers) OWNrun-p6-image1d-diag-a, no7386replay/wholequalification. Actualresults then requirednative/Rootrolecomposition remainseparate. UIDuniquegovernedcacheKIT/table successor preparationongoing no moretrackededit; existing2adcmechanism/driver910ae held, onlycurrentconstants/PINS/source/table/actualrecord+censusreferences, sourceGitblobarchive notfalsedetachedidentity/Rootdriverstillrequiresactualdetached1d. No operatorACK/window/transport.', 1)
lines = text.splitlines(keepends=True)
hits = [i for i, line in enumerate(lines) if line.startswith('| P6 SI9 authenticated initialization and recovery |')]
assert len(hits) == 1
lines[hits[0]] = '| P6 SI9 authenticated initialization and recovery | Root01a187fc / UID unique KIT draft / win-naji | ImageDATA1d currentDEFAULTPG0/CLEAN/all2512RAWheld/63actualToolpaths. BoundedlocalA twofullchanged-inputbindingmodules released OWNfrozenW;27native135asserts/194imagepayloadinputsheld. Builtimagec4/9d92/S1actual23PASS retained. UniquegovernedKITdraft constants-only preparation; actualRootroles/operatorreview/wholegates/merge/deploy/full6OPEN. |\n'
assert hf.read_bytes() == raw
hf.write_text(''.join(lines), encoding='utf-8', newline='\n')
for args in [['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Verify current image data controls after default source checks pass'], ['push', 'origin', 'main']]:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=dict(os.environ, GIT_OPTIONAL_LOCKS='0'), check=True)
