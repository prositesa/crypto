from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-core-ipc'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'portal-runtime-next-v1/dependency-current193-fixture4-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
begin = json.loads((E / 'BEGIN.json').read_text(encoding='utf-8'))
parent, dep = begin['parent'], begin['dependency']
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip() == parent
assert subprocess.check_output(['git', 'rev-parse', 'MERGE_HEAD'], cwd=W).decode().strip() == dep
assert subprocess.check_output(['git', 'diff', '--name-only', '--diff-filter=U'], cwd=W).strip() == b'docs/HANDOFF.md'
own = (E / 'stage2/docs/HANDOFF.md').read_text(encoding='utf-8')
up = subprocess.check_output(['git', 'show', dep + ':docs/HANDOFF.md'], cwd=W).decode('utf-8')
parts, others = own.split('\n\n'), up.split('\n\n')
a = [i for i, p in enumerate(parts) if p.startswith('ANSWER ') and 'CURRENTSTARTUP' in p]
b = [p for p in others if p.startswith('ANSWER ') and 'CURRENTSTARTUP' in p]
assert len(a) == len(b) == 1
parts[a[0]] = b[0]
a = [i for i, p in enumerate(parts) if p.startswith('ANSWER ') and 'PORTALCOREIPC' in p]
assert len(a) == 1
stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
parts[a[0]] = (f'ANSWER {stamp} TO ROOT / CODEX-P5: PORTALCOREIPC Draft194 ordinaryjoinedCurrent37 bbe787/source8e57 afteractualfailed23PASS, fourcallerfixtureinputs only/newproductNONE. All9 namedPortal sourcepins unchanged vs7a08: originalsourcebatchC0634590 +capdelta08c157, oldCore2/HTTP7/Pair4/rootfactory6613/clientccc57/producer3b66 unchanged. ProductiveprivatePortal healthy1PASSd38c/remaining73PASS95c6/cap1PASSa0ba keptseparate, original74 stays73P1F/notfresh75whole. '
    'Dependency4 exactproduction/pack/recovery/IR18 testfixture bindings, oldbusinesssource+AST/39fn69cases/allparametrize/actualUID+FD checks unchanged. Source33currentproduction/policy/MF86e3/all321 unchanged; fourcallers notinMF. Actualupstream source8e57 exactfailed23DIAGNOSTIC23PASS/CLEAN20.8s/ROOT2049e6f84312d1013f8ab304413540fe67618e63b01cab70ed1fb1bb4a969abf, all2513rawmetadataheld; old3PASS and11764notreplayed. Originalnormal54 source8fbce905 remainsRED23F11764P, focusedrepair notwholeupgrade. Thisjoinhasno acceptancecreditbyitself; changedfixture/importinputs explicitlyqualified bysource4C0f3c6+real23receipt and requireaffectedarchitecture/defaultGraphchecks. '
    'NEXT neworiginalPGoncomposed2539/source9+dependency37; verifyactualscope/current54coverage/package+grant+docpins, then FIRST originalNORMAL fullactual64 via8e448 exactPGarray (no diagnostic/base/delta/scopeoverride). Existingprepared64proof74c389 belongedold7a08, mustbindnewH/T/PG beforedispatch. No earlierGREENtransfer/normal64startedyet. ParentallPortalGitHF/index, source9HOLD; CurrentW nootherjobs. HTTP195source5cdfstaticPASS/50UNRUN/3sourcefindingsclosed+safeoperandrepair2cb27 separateW; no HTTPprod/nativecohort/default readiness. '
    'Effective6/currentanswers2b73 held; realprovider signins/Kimirenewal/captures/canaries/probes BLOCKEDP7P8acceptance, no earlyask/fakeGREEN. VERSIONfactscontract06171 productivebutfullconsumption/orphan/nativeReadercohortUNRESOLVED/no sourceclaim. ActualUID/cohort/HTTP/HTTPS/SSE/Arabiclocalassets/fullB11reads+writes/defaultIMAGE/release/finalwholegates/integratedacceptance/verifiedmerge/deploy/full6 OPEN. Latestoriginalsync7331LOCK_HELD/e03c/mirrorUNCONFIRMED/no lockbreak; source/docs ordinarypushed. No P5app/IMAGE/.3/paid/LIVE/RouterOS/deploy action.')
lines = '\n\n'.join(parts).splitlines()
prefix = '| P6 genuine current-account STARTUP STATUS vertical |'
a = [i for i, s in enumerate(lines) if s.startswith(prefix)]
b = [s for s in up.splitlines() if s.startswith(prefix)]
assert len(a) == len(b) == 1
lines[a[0]] = b[0]
prefix = '| P6 private portal Core IPC consumer |'
a = [i for i, s in enumerate(lines) if s.startswith(prefix)]
assert len(a) == 1
lines[a[0]] = prefix + ' RootCodex01a1d35d-6f16 / source9HOLD +RootGitHF / win-naji; Draft194 | OrdinaryCurrent37fixture4joinedafter23PASS2049; allPortal9unchangedC0634590+08c157, oldhealthy1/73/cap1receiptsheld. Original54 staysREDce905/no11764replay. NEXTnewPG2539/package+grant+inputs→firstNORMALactual64oncomposedsource; native/default/HTTPHTTPS-SSE/fullB11/UI/VERSION/release/full6OPEN. |'
end = lines.index('## Now (current entries only)')
a = [i for i, s in enumerate(lines[:end]) if s.startswith('- نجح اختبار حد الحجم المقوّى فعلًا')]
assert len(a) == 1
lines[a[0]] = '- دُمجت تهيئة الإقلاع المصححة بعد نجاح الحالات٢٣ مع نسخة ربط البوابة، وبقيت ملفات الربط التسعة ثابتة. التالي الفحص السابق للنسخة المجمعة ثم نطاق الربط الكامل لأول مرة؛ النتائج السابقة محفوظة والمرحلة٦ مفتوحة.'
hp = W / 'docs/HANDOFF.md'
hp.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
source = json.loads((B / 'root-startup-formal54-v1/failed23-fixture-preservation-v1/RESULT.json').read_text(encoding='utf-8'))
four = list(json.loads((B / 'root-startup-formal54-v1/failed23-fixture-repair-v1/CHECKPOINT.json').read_text(encoding='utf-8'))['sources'])
for name in four:
    assert (W / name).read_bytes() == subprocess.check_output(['git', 'show', dep + ':' + name], cwd=W)
for name, pin in source['source_pins'].items():
    if name != 'src/trader/sys/service/brain.py':
        assert sha((W / name).read_bytes()) == pin, name
nine = json.loads((B / 'portal-runtime-next-v1/dependency-current193-failed3-v1/RESULT.json').read_text(encoding='utf-8'))['source9']
assert all(sha((W / name).read_bytes()) == pin for name, pin in nine.items())
ledger = (W / 'docs/spec/mistakes-ledger.md').read_text(encoding='utf-8')
assert 'new startup recovery lacked complete caller fixture qualification' in ledger and 'envelope-cap test expected an internal message' in ledger
assert not any(x in ledger for x in ('<<<<<<< ', '=======\n', '>>>>>>> '))
subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=W, check=True)
assert not subprocess.check_output(['git', 'diff', '--name-only', '--diff-filter=U'], cwd=W).strip()
assert set(subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=W).decode().splitlines()) == set(four + ['docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'])
subprocess.run(['git', 'commit', '-m', 'merge(p6): qualify portal IPC with complete startup caller fixture inputs'], cwd=W, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip()
tree = subprocess.check_output(['git', 'rev-parse', 'HEAD^{tree}'], cwd=W).decode().strip()
assert subprocess.check_output(['git', 'show', '-s', '--format=%P', head], cwd=W).decode().split() == [parent, dep]
names = subprocess.check_output(['git', 'ls-tree', '-r', '--name-only', head], cwd=W).decode().splitlines()
assert len(names) == 2539 and 'deploy/router/bootstrap.toml' not in names
assert all(sha(subprocess.check_output(['git', 'show', head + ':' + name], cwd=W)) == pin for name, pin in nine.items())
subprocess.run(['git', 'push', 'origin', 'codex/p6-portal-core-ipc'], cwd=W, check=True)
assert subprocess.check_output(['git', 'ls-remote', 'origin', 'refs/heads/codex/p6-portal-core-ipc'], cwd=R).decode().split()[0] == head
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=W).strip()
(E / 'RESULT.json').write_text(json.dumps({'head': head, 'tree': tree, 'count': len(names), 'parents': [parent, dep], 'source9': nine, 'source37_original_except_declared_brain_factory_hunk': True, 'fixture4_exact': four, 'upstream_actual23PASS': '2049e6f8', 'all9_unchanged_vs_prior_qualification': True, 'normal64_UNRUN': True, 'next': 'neworiginalPG/completeactualscope64only'}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('PORTAL_CURRENT_FIXTURE4_JOINED', head, tree, len(names))
