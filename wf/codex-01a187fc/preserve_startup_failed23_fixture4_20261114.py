from pathlib import Path
import ast
import copy
import datetime
import hashlib
import json
import subprocess
import tomllib

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-current-status-startup'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
C = B / 'root-startup-formal54-v1/failed23-fixture-repair-v1'
E = B / 'root-startup-formal54-v1/failed23-fixture-preservation-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert not E.exists()
raw = (C / 'CHECKPOINT.json').read_bytes()
assert sha(raw) == '715d87716fe5a982bebf1685a1f8998e9e76055b01befd706b693d40b72e3e73'
q = json.loads(raw)
assert sha((C / 'PROOF.json').read_bytes()) == q['proof_sha256']
proof = json.loads((C / 'PROOF.json').read_text(encoding='utf-8'))
assert sha((C / 'static-002/RESULT.json').read_bytes()) == q['static_sha256']
assert q['testfunctions'] == 39 and q['literal_cases'] == 69 and q['selected_actual_failed_cases'] == 23
for name, pin in proof['all40_dependencies_before_after'].items():
    assert name != 'deploy/router/bootstrap.toml' and sha((W / name).read_bytes()) == pin, name
business = {}
for name, hashes in q['sources'].items():
    old = (C / 'before' / name).read_bytes()
    new = (W / name).read_bytes()
    assert sha(old) == hashes['before_sha256'] and sha(new) == hashes['sha256']
    a, b = ast.parse(old.decode('utf-8')), ast.parse(new.decode('utf-8'))
    da = {n.name: n for n in a.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    db = {n.name: n for n in b.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    assert da.keys() == db.keys()
    for key, before_node in da.items():
        after_node = db[key]
        assert ast.dump(ast.Module(body=before_node.body, type_ignores=[])) == ast.dump(ast.Module(body=after_node.body, type_ignores=[]))
        before_lines, after_lines = old.decode('utf-8').splitlines(keepends=True), new.decode('utf-8').splitlines(keepends=True)
        before_body = ''.join(before_lines[before_node.body[0].lineno - 1:before_node.end_lineno])
        after_body = ''.join(after_lines[after_node.body[0].lineno - 1:after_node.end_lineno])
        assert before_body == after_body, (name, key)
        business[name + '::' + key] = sha(before_body.encode('utf-8'))
mfraw = (W / 'src/trader_safebox/data/MANIFEST.toml').read_bytes()
assert sha(mfraw) == '86e3a47375fc141a3f00968ac1954b815e15b494018123481e848f47dc6a8c38'
mf = tomllib.loads(mfraw.decode('utf-8'))
assert len(mf['file']) == 321 and not set(q['sources']).intersection(row['path'] for row in mf['file'])
assert all(sha((W / row['path']).read_bytes()) == row['sha256'] for row in mf['file'])
stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
review = {'utc': stamp, 'reviewer': 'Root independent of source4 author; source diagnosis independently cross-checked by Gate', 'status': 'SOURCE_ONLY_C0_EXISTING_OPT_IN_STATUS_PREREQUISITE', 'checkpoint': sha(raw), 'sources': q['sources'], 'business_body_bytes_independently_equal': business, 'business_AST_and_all_parameterization_preserved': True, 'scope': 'Only4callerimports and10opt-in marks. Production/recovery keepbasefiles and canonical existingstatus_files; IR18 existingaliasselected; Pack selfcontainedowned_status_files avoids fixture/module files collision.', 'no_product_or_shared_fixture_or_MF_change': True, 'native_proof_limit': 'Actual tester UID/GID/FD/inode/fsync DATA preserved, no Core1001/root/mount/IMAGE/CLI credit.', 'prior_pass3_reuse': 'Reader/publisher cuts and PackTrue fail before the new STATUS recovery is consumed; original test bodies and parameters unchanged. Selected23 excludes these3.', 'original_normal54': 'RED23FAIL11764PASS/CLEANce905 retained; diagnostic23UNRUN, no whole upgrade', 'next': 'new originalPG/source37 then only actualfailed23 via qualifiedtyped profile'}
rp = B / 'integrated-review-v1/DELTA_STARTUP_FAILED23_FIXTURE_REVIEW.json'
assert not rp.exists()
rp.write_text(json.dumps(review, indent=2) + '\n', encoding='utf-8', newline='\n')
rsha = sha(rp.read_bytes())
lp = W / 'docs/spec/mistakes-ledger.md'
lo = lp.read_bytes()
heading = '### 2026-11-14 Codex / Phase6: new startup recovery lacked complete caller fixture qualification'
assert heading not in lo.decode('utf-8')
entry = ('\n\n' + heading + '\n\nThe original normal affected54 on8fb completed11764PASS23FAIL/CLEAN, ROOTce905/raw452861. All23 reached factory recover_statuses before the intended subject. Its unchanged native checks require a status child, but older opted-in file profiles provided only calls/login. The pre-expensive-gate dependency qualification did not cover every caller fixture closure. Unchanged test bodies do not imply unchanged prerequisites when factory behavior changes. The public error suppresses its cause, so no measured inner FileNotFoundError is invented.\n\nBefore-edit claimcc1b9/actualdiagnosisaf9/Gate independent source cross-check select four caller files only. Production/recovery import existing status_files and opt in five/two functions; three IR18 functions request their existing complete alias. Pack uses the self-contained existing owned_status_files under the same fixture alias because its files name is a product module. Ten marks/import-only deltas, all function/helper/class business source+AST/assertions/parameterization held;39functions69cases. Source33/sharedfixtureimplementations/MF321 and native UID/mode/FD/fsync/product checks remain exact. Static002cd94 PASS4; prior import-sort refusal4eaf and proof-helper refusal91bc retained. Root source-only review' + rsha + '. Failed23 only next; exacttyped dispatcher excludes earlier reader/publisher/PackTrue passes and all11764passes are preserved. Original normal54 remainsRED even if focused23 laterPASS; full/native/default/release/merge/Phase6 acceptance remainOPEN. Claim-v1 summary matcher safely refused before tracked writes; v2 is the publishedcc1b9 claim.\n')
assert lp.read_bytes() == lo
lp.write_text(lo.decode('utf-8').rstrip() + entry, encoding='utf-8', newline='\n')
hp = W / 'docs/HANDOFF.md'
ho = hp.read_bytes()
parts = ho.decode('utf-8').split('\n\n')
ids = [i for i, p in enumerate(parts) if p.startswith('ANSWER ') and 'CURRENTSTARTUP' in p]
assert len(ids) == 1
parts[ids[0]] = (f'ANSWER {stamp} TO ROOT / STARTUP OWNERS: CURRENTSTARTUP source37=unchanged33+testfixture4 PRESERVED; exactCP715d8771/static4PASScd94/proof21fa/RootSOURCE_C0' + rsha + '. Newfour caller fixture imports/10optin marks only, allbusinesssource/AST/assertions/parametrize/sharedfixtureimplementations/product/policy/nativeUID/mode/FD/fsync/deadlines unchanged. Packselfcontainedowned_status_files avoidsfilesmodule collision; production/recovery canonicalstatus_files retainsbasefiles; IR18 usesexistingcompletealias. MF86e3 untouched/all321physical/noneoftest4listed. Beforeeditcc1b9 actualclaim-v2 pathcorrected, af9 diagnosis+Gate independentcrosscheck: originalfactory641 requiresstatuschild butrawprofileonlycalls/login; all23targetsunreached, no measuredinnerexception invented. '
    'Original NORMALactual54 onsource8fb/T112b/count2513 staysRED23FAIL11764PASS/CLEAN2683.5s/ROOTce905a36de74754fe89ce1159fdadce881ef7f6daa8680927ab6bd28f221c1a4/receipt8c6e23b7/raw452861c9. No originalpositiveIDlist; actualcount+failedIDs/fullscope preserved, no syntheticpositiveIDs. Newsource4 runtimeUNRUN, not whole-gate cure. NEXT exact committedH/T/defaultoriginalPG ->onlyactual23 via Gatequalifiedtyped2profiles, excludingearlierReader/Publisher/PackTrue3PASS and11764remainingpasses. Failed3oldermappingPASS289e/subject2PASS9228/Core4PASS98fd/newpipe1/healthy6retained separately; old243interrupted retained. '
    'CurrentGitHF/index parentRoot, source4HOLD; Gateonlyignoredworkflowtypedpreparation untilrelease. Portal194source9/cap1PASSa0ba/PG64GREEN preserved, normal64STOP untilsharedfailurequalification/ordinaryjoin oftest4+newPG; no acceptancebymergeability. HTTP195source5repair926 active separateW, partialprod2WIP968f/4openfindings requirefinalstatic+causalcontrols+deltaIR. VERSION productivefactscontract06171 readablebutfulltriggerdurableconsumption/orphanrule/nativeReadercohortUNRESOLVED/no sourceclaim. NativeUID/default/HTTPS/SSE/fullB11UI/writes/readers/fullwholegates/finaltrain/IRacceptance/verifiedmerge/release/deploy/full6 OPEN. Effective6/currentanswers2b73 held, realprovider signins/Kimirenewal/canaries/captures/probes BLOCKEDuntilP7P8acceptance. Latestoriginalsync7331TERMINALLOCK_HELD/e03c/no lockbreak/cachememorymirrorUNCONFIRMED; source/docs ordinarypushed. No P5app/IMAGE/.3/Rootgrant/LIVE/paid/RouterOS/deploy action.')
lines = '\n\n'.join(parts).splitlines()
prefix = '| P6 genuine current-account STARTUP STATUS vertical |'
ids = [i for i, s in enumerate(lines) if s.startswith(prefix)]
assert len(ids) == 1
lines[ids[0]] = prefix + ' RootCodex01a1d35d-6f16 / fixture4HOLD +Gatetypedprep +RootGitHF / win-naji; Draft193 | Source37unchanged33+callerfixture4 CP715d/static4cd94/RootC0' + rsha[:8] + '/MF321held PRESERVED; originalnormal54 stays23F11764P/CLEANce905. Runtime23UNRUN; nextnewPG/exactfailed23/excludeearlier3/no11764replay. Normal64STOP/native/default/VERSION/release/full6OPEN. |'
end = lines.index('## Now (current entries only)')
ids = [i for i, s in enumerate(lines[:end]) if s.startswith('- انتهى النطاق المتأثر بـ١١٧٦٤ نجاحًا و٢٣ إخفاقًا عند تجهيز')]
assert len(ids) == 1
lines[ids[0]] = '- اجتاز استكمال تهيئةSTATUS في ملفات الاختبار الأربعة الفحوص الثابتة ومراجعة المصدر؛ جميع أجسام الاختبارات وشروط المنتج محفوظة. التالي فحص النسخة ثم الحالات٢٣ الفاشلة فقط؛ نتيجة النطاق الكامل الأصلية١١٧٦٤ نجاحًا و٢٣ إخفاقًا تبقى محفوظة وغير مقبولة.'
assert hp.read_bytes() == ho
hp.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
names = [*q['sources'], 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md']
assert not subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=W).strip()
assert set(subprocess.check_output(['git', 'diff', '--name-only'], cwd=W).decode().splitlines()) == set(names)
subprocess.run(['git', 'add', '--', *names], cwd=W, check=True)
assert set(subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=W).decode().splitlines()) == set(names)
subprocess.run(['git', 'commit', '-m', 'test(p6): provision existing STATUS fixture for production factory callers'], cwd=W, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip()
tree = subprocess.check_output(['git', 'rev-parse', 'HEAD^{tree}'], cwd=W).decode().strip()
subprocess.run(['git', 'push', 'origin', 'codex/p6-current-status-startup'], cwd=W, check=True)
assert subprocess.check_output(['git', 'ls-remote', 'origin', 'refs/heads/codex/p6-current-status-startup'], cwd=R).decode().split()[0] == head
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=W).strip()
E.mkdir()
pins = dict(proof['source33_original_exact_before_after'])
pins.update({n: row['sha256'] for n, row in q['sources'].items()})
assert len(pins) == 37
(E / 'RESULT.json').write_text(json.dumps({'head': head, 'tree': tree, 'count': 2513, 'source_pins': pins, 'Root_review': rsha, 'MF': sha(mfraw), 'all321physical': True, 'runtime23_UNRUN': True, 'original_normal54_RED_preserved': True, 'next': 'originalPG/qualifiedfailed23only'}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('STARTUP_FAILED23_FIXTURE4_PRESERVED', head, tree, rsha)
