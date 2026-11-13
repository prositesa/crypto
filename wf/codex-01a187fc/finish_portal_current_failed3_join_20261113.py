from pathlib import Path
import datetime
import hashlib
import json
import re
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-core-ipc'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'portal-runtime-next-v1/dependency-current193-failed3-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
begin = json.loads((E / 'BEGIN.json').read_text(encoding='utf-8'))
dep, parent = begin['dependency'], begin['parent']
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip() == parent
assert subprocess.check_output(['git', 'rev-parse', 'MERGE_HEAD'], cwd=W).decode().strip() == dep
assert set(subprocess.check_output(['git', 'diff', '--name-only', '--diff-filter=U'], cwd=W).decode().splitlines()) == {'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'}
pattern = r'(?ms)^<<<<<<< [^\n]*\n(.*?)^=======\n(.*?)^>>>>>>> [^\n]*(?:\n|$)'
lp = W / 'docs/spec/mistakes-ledger.md'
lo = lp.read_bytes()
blocks = re.findall(pattern, lo.decode('utf-8'))
assert blocks
lt = re.sub(pattern, lambda m: m.group(1).rstrip() + '\n\n' + m.group(2).lstrip(), lo.decode('utf-8'))
assert all(x.strip() in lt for block in blocks for x in block if x.strip())
assert not re.search(r'(?m)^(<<<<<<< |=======|>>>>>>> )', lt)
assert lp.read_bytes() == lo
lp.write_text(lt, encoding='utf-8', newline='\n')
own = (E / 'stage2/docs/HANDOFF.md').read_text(encoding='utf-8')
up = subprocess.check_output(['git', 'show', 'd0c012ea26e7cfab77dd3ddec6bfd8d3f7a41103:docs/HANDOFF.md'], cwd=W).decode('utf-8')
parts, other = own.split('\n\n'), up.split('\n\n')
a = [i for i, x in enumerate(parts) if x.startswith('ANSWER ') and 'CURRENTSTARTUP' in x]
b = [x for x in other if x.startswith('ANSWER ') and 'CURRENTSTARTUP' in x]
assert len(a) == len(b) == 1
parts[a[0]] = b[0]
a = [i for i, x in enumerate(parts) if x.startswith('ANSWER ') and 'PORTALCOREIPC' in x]
assert len(a) == 1
stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
parts[a[0]] = (f'ANSWER {stamp} TO ROOT / CODEX-P5: PORTALCOREIPC Draft194 current9 composed via ordinary Current193 dependency8fb after captest2d8d; no mainmerge/transferofoldGREEN. Product8 unchanged vs finalreview634590, solecaptest23e3 reviewedRootC008c1574e/static1PASS9fa259/frozen857fe36; original128rows/3x4096payload/same strictadapter/canonicaloversize/directinnercap/publicsanitizedrefusal/allrowsheld. Legacy37/other73/old129arch exact. Actual sourceH45c3 originalPG64GREEN +healthy1PASSd38c, NEW74 stays73PASS1FAIL/CLEAN95c6/raw1dac; passing73 scopea78a/healthy1 separatelyretained/notreplayed, no freshwhole74 claim. Cap1 actualUNRUN pendingnewPG. '
    'Dependency3 exact from Current8fb: Coretest3a59/Native46118/MF86e3, source33product/policy/deadlines unchanged, MF321physicalallheld/inverse and RootC0e0e2; originalPG54GREEN +actualfailed3ONLY3PASS/CLEAN289e verifiedon8fb/all2513exact. Original235232P3F/raw329b and interrupted243 preserved; passing232notreplayed/no freshwhole235. Currentformal54 stillunderGateowner onitsownfrozencopy; no interactionwithits WGitHF/source. '
    'Inputs were changed testfixture helper/oracle and MFhashonly, not Portalproduction; exactCallerScope currenthelperonlytwoNativefunctions and actual3receipt reused, architecture/importgraph qualification required before fullgate. NEXT newexactPGoncomposed2539 ->ONLYcap1; then original normal fullactualaffected scope afterGREEN/currentinputqualification, never handpicked/defaultemptychecks. Product8/source9originalbatch634590 +capdelta08c157 closedsourceonly, gates/runtimeboundariesstillrequired. '
    'Existing HTTP7/Pair4/Core2 tables/rootfactory6613/effective6/currentanswers2b73 fixed; actualsignins/Kimirenewal/captures/canaries/probesBLOCKEDuntilP7P8acceptance. HTTP5new195WIPseparatebranch/sourceowneractive, no P17rewrite/newpackage/Rootgrant. NativeUID/cohort/HTTPS/SSE/default/VERSIONhistory/release/finaltrain/verifiedmerge/deploy/full6 OPEN. RootPortalWGitHF/index; source9HOLD. Source/docsordinarypushed/originalsyncLOCK_HELD/ignoredcachememorymirrorUNCONFIRMED.')
lines = '\n\n'.join(parts).splitlines()
prefix = '| P6 genuine current-account STARTUP STATUS vertical |'
a = [i for i, s in enumerate(lines) if s.startswith(prefix)]
b = [s for s in up.splitlines() if s.startswith(prefix)]
assert len(a) == len(b) == 1
lines[a[0]] = b[0]
prefix = '| P6 private portal Core IPC consumer |'
a = [i for i, s in enumerate(lines) if s.startswith(prefix)]
assert len(a) == 1
lines[a[0]] = prefix + ' RootCodex01a1d35d-6f16 / source9HOLD +RootGitHF / win-naji; Draft194 | Composed ordinaryCurrent8fb test2/MF86e3 +captest23e3/sourceC008c157/static9fa259. Product8/effective6 unchanged; upstream3actualPASS289e qualified, old73+healthy1 retained; NEXTnewPG2539/failedcap1ONLY ->normalactualscopeifGREEN. Native/default/HTTPHTTPS-SSE/VERSION/release/full6OPEN. |'
end = lines.index('## Now (current entries only)')
a = [i for i, s in enumerate(lines[:end]) if s.startswith('- اجتاز اختبار حد الحجم المقوّى')]
assert len(a) == 1
lines[a[0]] = '- جُمعت مدخلات الإقلاع المصححة مع اختبار حد الحجم المقوّى في فرع البوابة، مع ثبات المنتج ومراجعاته. نجحت حالات الإقلاع الثلاث على مصدرها؛ التالي فحص النسخة المجمعة ثم اختبار الحجم وحده. القبول الشامل للمرحلة٦ ما زال مفتوحًا.'
hp = W / 'docs/HANDOFF.md'
hp.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
dep_paths = ['src/trader_safebox/data/MANIFEST.toml', 'tests/safebox/attestd/test_current_status_native_execution.py', 'tests/unit/service/test_brain_current_status.py']
for name in dep_paths:
    assert (W / name).read_bytes() == subprocess.check_output(['git', 'show', dep + ':' + name], cwd=W), name
nine = json.loads((B / 'portal-runtime-next-v1/dependency-current193-subject-v1/RESULT.json').read_text(encoding='utf-8'))['source9']
nine['tests/unit/brain/test_adminwire.py'] = '23e3d05726ee91c2fb1a90dd7ad7382c33bd36ecf8815c625f5d1a971e6e4f35'
assert len(nine) == 9 and all(sha((W / n).read_bytes()) == pin for n, pin in nine.items())
assert sha((W / 'docs/spec/readme-answers.md').read_bytes()) == '2b73d03415792ea820ba78bce760670c613b1d5f2e96fd3010482438cc49e2b9'
subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'], cwd=W, check=True)
assert not subprocess.check_output(['git', 'diff', '--name-only', '--diff-filter=U'], cwd=W).strip()
assert set(subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=W).decode().splitlines()) == set(dep_paths + ['docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'])
subprocess.run(['git', 'commit', '-m', 'merge(p6): qualify portal IPC with repaired current-status fixture schemas'], cwd=W, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip()
tree = subprocess.check_output(['git', 'rev-parse', 'HEAD^{tree}'], cwd=W).decode().strip()
assert subprocess.check_output(['git', 'show', '-s', '--format=%P', head], cwd=W).decode().split() == [parent, dep]
names = subprocess.check_output(['git', 'ls-tree', '-r', '--name-only', head], cwd=W).decode().splitlines()
assert len(names) == 2539 and 'deploy/router/bootstrap.toml' not in names
assert all(sha(subprocess.check_output(['git', 'show', head + ':' + n], cwd=W)) == pin for n, pin in nine.items())
subprocess.run(['git', 'push', 'origin', 'codex/p6-portal-core-ipc'], cwd=W, check=True)
assert subprocess.check_output(['git', 'ls-remote', 'origin', 'refs/heads/codex/p6-portal-core-ipc'], cwd=R).decode().split()[0] == head
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=W).strip()
(E / 'RESULT.json').write_text(json.dumps({'head': head, 'tree': tree, 'count': len(names), 'parents': [parent, dep], 'source9': nine, 'dependency3_exact': dep_paths, 'product8_unchanged': True, 'upstream_actual3PASS': '289e2e9a', 'source_review': ['634590cd', '08c1574e', 'e0e2a0f5'], 'runtime_cap1': 'UNRUN', 'next': 'originalPG/cap1ONLY'}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('PORTAL_CURRENT_FAILED3_JOINED', head, tree, len(names))
