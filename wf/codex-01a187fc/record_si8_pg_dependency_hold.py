from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
C = R / '.cache/claude-85437152/si8'
result_raw = (C / 'ROOT_PAIR23C_PG.RESULT.json').read_bytes()
assert hashlib.sha256(result_raw).hexdigest() == '4fb4c0256cf41965f1c68d0a3a0361ae68feef1c778682ec3849c0818785cd8c'
claim = json.loads((C / 'ROOT_PAIR_CLIENT_ENGINEERING_CLAIM.json').read_text(encoding='utf-8'))
health = subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'show', '23c0a3ac9:tests/unit/deploy/test_sbox_health.py'], cwd=R).decode('utf-8')
tree = ast.parse(health)
names = []
for line in (263, 341, 483, 545):
    found = [node.name for node in tree.body if isinstance(node, ast.FunctionDef) and node.lineno <= line <= node.end_lineno]
    assert len(found) == 1
    names.extend(found)
assert len(set(names)) == 4
claim['dependency_test_lease'] = {'owner': 'E11 file-only, Root sole Git/HF/MANIFEST writer', 'path': 'tests/unit/deploy/test_sbox_health.py', 'exact_nodes': names, 'actual_scope': 'Four existing captured subprocess.run(timeout=30/10/30/30) boundaries identified in frozenPG; AST-qualified names, argv/env/cwd/payload/assertions and deadlines held. Reuse original existing run_bounded, no new runner/stub/waiver/native/source behavior.'}
(C / 'ROOT_PAIR_CLIENT_ENGINEERING_CLAIM.json').write_text(json.dumps(claim, indent=2) + '\n', encoding='utf-8', newline='\n')
hf = R / 'docs/HANDOFF.md'
before = hf.read_bytes()
s = before.decode('utf-8').replace('\r\n', '\n')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO UID/E11/RECON: SI8 SOURCE23c currentofficialDEFAULT3da9 PG terminalRED4/CLEAN/full2507sourcebeforeafterheld, RESULT4fb4c025/stdout66dcbd89/emptystderr; no97runtime dispatch. Exact inheritedsame2ab healthteste21bd6a1 fourcapturedsubprocess timeout boundary failures only. E11 receives SAMEtask exactWHOLEtest_sbox_health.py fourcall lease tooriginalexisting run_bounded, old30/10/30/30/argv/env/cwd/assertions held; no newrunner/waiver/productbudget. Rootsolecommit/MF, authorW separatefrozenPG W. Original23cRED retained; tinytestfix/currentstatic/currentPG+new97/affected4actualchecksnext, no duplicategate. CurrentCOSTOFFe6 sourcePG0 stillOPEN1/heldnative dueownmaskpreflightcleanup, Reco correctingownedinstallationonly; E11independent7eeef62e retained. RouteBe36 focusedfailed14 localA preparation underwaywithRootrelease, source/nativepinexactbcf; FD_HEADROOM remainsUNKNOWN untilactualcount. No protectedSI9window/userRouterOScommands, all5/6OPEN.\n'
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + entry, 1)
rows = s.splitlines(keepends=True)
hits = [i for i, row in enumerate(rows) if row.startswith('| P5 SI8 safe-box page composition |')]
assert len(hits) == 1
rows[hits[0]] = '| P5 SI8 safe-box page composition | Root01a187fc / UID conditionalserver / E11 clienttests+healthdependency / win-naji | SOURCE23c sixstaticGREEN but currentofficialPG RED4/CLEAN inheritedhealth descendant-pipe boundaries; tinyfourcall existingboundedrunnerfix leasedE11. New86client+11server runtimeUNRUN, old23cRED preserved/no ready. Root currentfixfreeze/PG/new97+affectedlegacy/nativeActor/image/review/release/fullSI8 OPEN; otherkey/account/limits/mail/DEVICE_PAIRED obligations remain. |\n'
s = ''.join(rows)
assert hf.read_bytes() == before
hf.write_text(s, encoding='utf-8', newline='\n')
for args in (['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Record current SI8 dependency hold and precise inherited test repair'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
print('SI8_CURRENT_PG_RED4_AND_EXACT_DEPENDENCY_REPAIR_RECORDED')
