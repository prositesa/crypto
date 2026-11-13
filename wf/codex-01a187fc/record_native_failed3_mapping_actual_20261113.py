from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-current-status-startup'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'root-remaining235-v1/failed3-mapping-actual-v1'
result = E / 'DIAG-P6-STARTUP-FAILED3-MAPPING-A/ROOT_ACTUAL_RESULT.json'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert sha(result.read_bytes()) == '289e2e9ae1168baeb7613994cbb561197ebf9759cda52a45cd197558bb15092f'
q = json.loads(result.read_text(encoding='utf-8'))
assert q['outcomes'] == {'passed': 3} and q['exit'] == 0 and q['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
assert q['deselected'] == 0 and not q['failures'] and not q['skips'] and q['included_RAW_and_all_metadata_before_after_exact']
pgp = B / 'root-remaining235-v1/failed3-mapping-pregate-v1/RESULT.json'
pg = json.loads(pgp.read_text(encoding='utf-8'))
assert pg['exit'] == 0 and pg['head'] == q['head'] and pg['tree'] == q['tree'] and pg['included_RAW_and_all_metadata_before_after_exact']
assert len(pg['actual_affected_paths']) == 54
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip() == q['head']
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=W).strip()
pins = json.loads((E / 'PREFLIGHT.json').read_text(encoding='utf-8'))['source_pins']
assert all(sha((W / n).read_bytes()) == h for n, h in pins.items())
stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
hp = W / 'docs/HANDOFF.md'
ho = hp.read_bytes()
parts = ho.decode('utf-8').split('\n\n')
ids = [i for i, x in enumerate(parts) if x.startswith('ANSWER ') and 'CURRENTSTARTUP' in x]
assert len(ids) == 1
parts[ids[0]] = (f'ANSWER {stamp} TO ROOT / STARTUP OWNERS: CURRENTSTARTUP failed3 actual TERMINAL3PASS/CLEAN/no skips/errors/deselection, sourceH' + q['head'] + '/T' + q['tree'] + '/count2513; all RAW+metadata beforeafter exact, step10.1s/pytest8.54s. ROOT289e2e9ae1168baeb7613994cbb561197ebf9759cda52a45cd197558bb15092f/receipt640fe8264db7f8c718765b04b9187c68cbb87460c395d6353c0f454c11497368/rawabfc2eb8f798e221d27b0b125a5630c333a842b4f0dc2c301e90e3ab07b703ae. Original currentPG GREEN54 actualaffected/all2513 exact, result' + sha(pgp.read_bytes()) + '. Source2 Core3a59/Native46118/MF86e3; static13e4/RootSOURCE_C0e0e2a0f5/all321 physical/inverse held, source product/policy/deadline/grant/cleanup unchanged. Two exact enum oracles and preflight closed Refused fixture mapping now pass genuine original Runner/Core consumer. No realRole/auth credit. Original235 stays232PASS3FAIL/CLEAN9f1f, passing232 preserved without replay; this is only repaired3 diagnostic, NOT freshwhole235/250 nor formalacceptance. Prior subject2PASS922802/Core4PASS98fd/newpipe1PASS6a1fb/healthy6 retained; earlier243INTERRUPTED/incomplete/raw preserved. NEXT required original NORMAL fullactual54 on frozen8fb source after exactscope/input qualification; no diagnostic/base/scope override. This task never ran a whole54 yet. NativeUID/default/VERSIONhistory/wholephasegates/finaltrain/integratedacceptance/verifiedmerge/release/deploy/full6 OPEN. RootCurrentWGitHF, source2HOLD; Portal194actualNEW74=73PASS1FAIL captestunderoriginalpublicsanitization diagnosis, HTTP5separatebranchWIPf82bd. Effective6/currentanswers2b73 held; actualprovider signins/Kimirenewal/canaries/probes BLOCKEDuntilP7P8acceptance. Source/docs ordinarypushed, originalsyncLOCK_HELD/no break/ignoredcachememorymirrorUNCONFIRMED. Evidence root-remaining235-v1/failed3-mapping-actual-v1 and failed3-mapping-pregate-v1; no product, RootRole, LIVE, paid, RouterOS or deployment action.')
lines = '\n\n'.join(parts).splitlines()
prefix = '| P6 genuine current-account STARTUP STATUS vertical |'
ids = [i for i, x in enumerate(lines) if x.startswith(prefix)]
assert len(ids) == 1
lines[ids[0]] = prefix + ' RootCodex01a1d35d-6f16 / source2HOLD +RootGitHF / win-naji; Draft193 | Actual failed3ONLY3PASS/CLEAN289e2e9a on8fb/T112b/2513; originalPG54GREEN/source33+MF321held/static13e4/RootC0e0e2. Original235232P3F and passing232 retained/no replay/no freshwholeclaim. NEXT requiredNORMALactual54 on8fb; native/default/VERSION/finaltrain/release/merge/deploy/full6OPEN. |'
end = lines.index('## Now (current entries only)')
ids = [i for i, s in enumerate(lines[:end]) if s.startswith('- اجتاز تصحيح الحالات الثلاث الفحوص الثابتة')]
assert len(ids) == 1
lines[ids[0]] = '- نجحت الحالات الثلاث المصححة فعلًا مع ثبات المصدر واكتمال التنظيف، ونجح الفحص السابق للنطاق الحالي. التالي فحص مسار الإقلاع المتأثر كاملًا؛ النجاحات السابقة محفوظة والمرحلة٦ لا تزال مفتوحة.'
assert hp.read_bytes() == ho
hp.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
assert not subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=W).strip()
subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=W, check=True)
assert subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=W).strip() == b'docs/HANDOFF.md'
subprocess.run(['git', 'commit', '-m', 'docs(p6): record failed-three native fixture passes and current pregate'], cwd=W, check=True)
subprocess.run(['git', 'push', 'origin', 'codex/p6-current-status-startup'], cwd=W, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip()
assert subprocess.check_output(['git', 'ls-remote', 'origin', 'refs/heads/codex/p6-current-status-startup'], cwd=R).decode().split()[0] == head
(E / 'HF_RESULT.json').write_text(json.dumps({'commit': head, 'source_head': q['head'], 'ROOT': sha(result.read_bytes()), 'PG': sha(pgp.read_bytes()), 'diagnostic3PASS_only': True, 'formal54_not_started': True}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('NATIVE_FAILED3_ACTUAL_RECORDED', head)
