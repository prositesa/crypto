from pathlib import Path
import datetime
import hashlib
import json
import re
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-http-runtime'
BASE = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
B = BASE / 'portal-http-runtime-next-v1'
E = B / 'dependency-portal194-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
begin = json.loads((E / 'BEGIN.json').read_text(encoding='utf-8'))
parent, dep = begin['parent'], begin['dependency']
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip() == parent
assert subprocess.check_output(['git', 'rev-parse', 'MERGE_HEAD'], cwd=W).decode().strip() == dep
assert set(subprocess.check_output(['git', 'diff', '--name-only', '--diff-filter=U'], cwd=W).decode().splitlines()) == {'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'}
lp = W / 'docs/spec/mistakes-ledger.md'
lo = lp.read_bytes()
pattern = r'(?ms)^<<<<<<< [^\n]*\n(.*?)^=======\n(.*?)^>>>>>>> [^\n]*(?:\n|$)'
blocks = re.findall(pattern, lo.decode('utf-8'))
assert blocks
lt = re.sub(pattern, lambda m: m.group(1).rstrip() + '\n\n' + m.group(2).lstrip(), lo.decode('utf-8'))
assert all(x.strip() in lt for block in blocks for x in block if x.strip())
assert not re.search(r'(?m)^(<<<<<<< |=======|>>>>>>> )', lt)
lp.write_text(lt, encoding='utf-8', newline='\n')
own = (E / 'stage2/docs/HANDOFF.md').read_text(encoding='utf-8')
up = subprocess.check_output(['git', 'show', 'c1a55dee92ba120b790dc305589f942e3af4a4dd:docs/HANDOFF.md'], cwd=W).decode('utf-8')
parts, others = own.split('\n\n'), up.split('\n\n')
for marker in ('CURRENTSTARTUP', 'PORTALCOREIPC'):
    a = [i for i, p in enumerate(parts) if p.startswith('ANSWER ') and marker in p]
    b = [p for p in others if p.startswith('ANSWER ') and marker in p]
    assert len(a) == len(b) == 1
    parts[a[0]] = b[0]
a = [i for i, p in enumerate(parts) if p.startswith('ANSWER ') and 'PORTALHTTPRUNTIME CLAIM' in p]
assert len(a) == 1
stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
parts[a[0]] = (f'ANSWER {stamp} TO ROOT / CODEX-P5: PORTALHTTPRUNTIME Draft195 finalsource5 exact7320/SOURCE_C02ad647 composed by ordinaryPortal194 dependency0ab intoHTTP32922; no mainmerge/gateacceptance byjoin. All5 unchanged: security4cbbb/app53d826/init2cf/httpTest758ce/appTestdb879, exact2static7c8f+unchanged3qualified8c5e/prior5bda. Oneintegratedbatchclosedpriorfour+fallbackoperandfinding sourceONLY;26fn52cases ALLUNRUN, old50AST/payloadassertions/oldSecurityprefix/domain/old91 held. '
    'Upstream8 test/MF paths exactdep0ab: captest23e3, originalcurrentbridge3a59/native46118/MF86e3 pluscallerfixture4. NamedPortal9 unchangedCode8 andcapdelta08c157, C0634590; Current37 sourceinputs exceptreviewedPortalbrainfactory6613 match8e57. Actualupstreamfailed23PASS2049/CLEAN source8e57/all2513qualified, prior11764/old3notreplayed; originalnormal54ce905 remainsRED. ActualPortalcap1a0ba+healthy1d38c+73distinctpreserved; original74stays73P1F. FirstPortalNORMAL64 source0ab RUNNING underGateexclusivePortalW, no Source5/HTTPacceptance inferred. '
    'NEXT fullcomposedinputbridge source5/Portal9/current37/package+grant+doc/effective6pins, exact original scanner onnewapp/security (realconftest/cachednativeLinux/no productimports), Rootfinitearchitecture2 ONLYifactualfindings undernewclaim, observedcount2542sourceguard/newdefaultPG ->FIRSTgenuineactualASGIhealthy1 exacttest_original_paired_http_read_reaches_native_core_without_mutation beforeother51/affected. No default/runtime/UIDs enabledfromthissource; mandatorycore_path data, no callerpaired/authDTO/new routes/framework/P17rewrite. ParentHTTPGitHF/index/Rootarchitecture, source5HOLD. '
    'L12/sharedB11basicconsumers remainPhase6prereqs; exactP9readviewproducer/StageB13/P17fullshellReact ownership underremainingB11qualification, notblanketallB11asP6 orunsupportedreadwaiver. VERSIONfactproposal06171 productivebutdurableconsumption/orphan/nativeReadercohortUNRESOLVED/no sourceclaim. ActualnativeUID1002/1003/1001/roles/cohort/defaultIMAGE/HTTPS8443/certfingerprint/officialUvicornerrorlogexc_info+cause redaction/SSE/Arabiclocalassets/remainingownedreads+writes/authoritativebothlegs/finaltrain/IRacceptance/verifiedmerge/release/deploy/full6 OPEN. Currentanswers2b73 defersrealprovider signins/Kimirenewal/captures/canaries/probes untilP7P8acceptance/no earlyask/fakeGREEN. Latestoriginalsync7331LOCK_HELD/e03c/ignoredcachememorymirrorUNCONFIRMED/no lockbreak; source/docs ordinarypushed. No P5app/IMAGE/.3/Rootgrant/paid/LIVE/RouterOS/deploy action.')
lines = '\n\n'.join(parts).splitlines()
for prefix in ('| P6 genuine current-account STARTUP STATUS vertical |', '| P6 private portal Core IPC consumer |'):
    a = [i for i, s in enumerate(lines) if s.startswith(prefix)]
    b = [s for s in up.splitlines() if s.startswith(prefix)]
    assert len(a) == len(b) == 1
    lines[a[0]] = b[0]
prefix = '| P6 actual browser HTTP pairing and private read |'
a = [i for i, s in enumerate(lines) if s.startswith(prefix)]
assert len(a) == 1
lines[a[0]] = prefix + ' RootCodex01a1d35d-6f16 / source5HOLD +RootGitHF/architecture / win-naji; Draft195 | Final5unchanged7320/C02ad647/static2+reuse3PASS; ordinaryPortal0ab source9+Current37/cap/fixture4/MFjoined. Count2542;52UNRUN. NEXTactualoriginalscanner/inputbridge/Rootfinitearchitectureifneeded/defaultPG/actualASGIhealthy1. Native/cohort/defaultTLS/logger/SSE/remainingownedB11/P9readviews/assets/full6OPEN. |'
end = lines.index('## Now (current entries only)')
a = [i for i, s in enumerate(lines[:end]) if s.startswith('- أُغلقت المراجعة المصدرية لربط المتصفح كله')]
assert len(a) == 1
lines[a[0]] = '- أُغلقت مراجعة مصدر ربط المتصفح، وضُمّت مدخلات الإقلاع والاتصال المصححة دون تغيير ملفاته الخمسة. التالي تأهيل مدخلات النسخة وضوابطها ثم أول تشغيل سليم؛ الحالات٥٢ والتأهيل الأصلي والقبول الكامل باقيان.'
hp = W / 'docs/HANDOFF.md'
hp.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
source5 = json.loads((B / 'final52-source-preservation-v1/RESULT.json').read_text(encoding='utf-8'))['source5']
assert len(source5) == 5 and all(sha((W / n).read_bytes()) == row['sha256'] for n, row in source5.items())
portal = json.loads((BASE / 'portal-runtime-next-v1/dependency-current193-fixture4-v1/RESULT.json').read_text(encoding='utf-8'))
assert all(sha((W / n).read_bytes()) == pin for n, pin in portal['source9'].items())
paths = ['tests/unit/brain/test_adminwire.py', 'tests/unit/service/test_brain_current_status.py', 'tests/safebox/attestd/test_current_status_native_execution.py', 'src/trader_safebox/data/MANIFEST.toml', *portal['fixture4_exact']]
assert len(set(paths)) == 8
for n in paths:
    assert (W / n).read_bytes() == subprocess.check_output(['git', 'show', dep + ':' + n], cwd=W), n
subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'], cwd=W, check=True)
assert not subprocess.check_output(['git', 'diff', '--name-only', '--diff-filter=U'], cwd=W).strip()
assert set(subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=W).decode().splitlines()) == set(paths + ['docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'])
subprocess.run(['git', 'commit', '-m', 'merge(p6): qualify browser HTTP source with current portal IPC and startup fixtures'], cwd=W, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip()
tree = subprocess.check_output(['git', 'rev-parse', 'HEAD^{tree}'], cwd=W).decode().strip()
assert subprocess.check_output(['git', 'show', '-s', '--format=%P', head], cwd=W).decode().split() == [parent, dep]
names = subprocess.check_output(['git', 'ls-tree', '-r', '--name-only', head], cwd=W).decode().splitlines()
assert len(names) == 2542 and 'deploy/router/bootstrap.toml' not in names
assert all(sha(subprocess.check_output(['git', 'show', head + ':' + n], cwd=W)) == row['sha256'] for n, row in source5.items())
subprocess.run(['git', 'push', 'origin', 'codex/p6-portal-http-runtime'], cwd=W, check=True)
assert subprocess.check_output(['git', 'ls-remote', 'origin', 'refs/heads/codex/p6-portal-http-runtime'], cwd=R).decode().split()[0] == head
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=W).strip()
(E / 'RESULT.json').write_text(json.dumps({'head': head, 'tree': tree, 'count': len(names), 'parents': [parent, dep], 'source5': source5, 'source9': portal['source9'], 'dependency8_exact': paths, 'source5_unchanged_versus_finalC0': True, 'runtime52_UNRUN': True, 'next': 'composedinputbridge/originalscanner/architecture/defaultPG/actualhealthy1'}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('HTTP_PORTAL_DEPENDENCY_JOINED', head, tree, len(names))
