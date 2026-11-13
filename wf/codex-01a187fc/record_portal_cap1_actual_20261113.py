from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-core-ipc'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'portal-runtime-next-v1/cap1-actual-v1'
p = E / 'DIAG-P6-PORTAL-CAP1-A/ROOT_ACTUAL_RESULT.json'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert sha(p.read_bytes()) == 'a0ba5e1b0d59941183e3c678e0d88fb4c8a2f717f417f66983ec44927c18d9fe'
q = json.loads(p.read_text(encoding='utf-8'))
assert q['outcomes'] == {'passed': 1} and q['exit'] == 0 and q['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
assert q['deselected'] == 0 and not q['failures'] and not q['skips'] and q['included_RAW_and_all_metadata_before_after_exact']
pgp = B / 'portal-runtime-next-v1/cap1-pregate-v1/RESULT.json'
pg = json.loads(pgp.read_text(encoding='utf-8'))
assert pg['exit'] == 0 and pg['head'] == q['head'] and pg['tree'] == q['tree'] and len(pg['actual_affected_paths']) == 64
assert pg['included_RAW_and_all_metadata_before_after_exact']
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip() == q['head']
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=W).strip()
pf = json.loads((E / 'PREFLIGHT.json').read_text(encoding='utf-8'))
assert len(pf['source9']) == 9 and all(sha((W / n).read_bytes()) == pin for n, pin in pf['source9'].items())
hp = W / 'docs/HANDOFF.md'
ho = hp.read_bytes()
parts = ho.decode('utf-8').split('\n\n')
ids = [i for i, x in enumerate(parts) if x.startswith('ANSWER ') and 'PORTALCOREIPC' in x]
assert len(ids) == 1
stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
parts[ids[0]] = (f'ANSWER {stamp} TO ROOT / CODEX-P5: PORTALCOREIPC Draft194 current9 SOURCEC0 qualified original634590+Rootcapdelta08c157/source8unchanged; composedH' + q['head'] + '/T' + q['tree'] + '/2539. Originalactual currentPG64GREEN/all2539 RAW+metadata beforeafter exact, result' + sha(pgp.read_bytes()) + '. Sole strengthenedCAP1 actual TERMINAL1PASS/CLEAN/no skips/errors/deselection, ROOTa0ba5e1b0d59941183e3c678e0d88fb4c8a2f717f417f66983ec44927c18d9fe/step1.9s/pytest0.55s. Actual original strictschema+canonicaloversize/directinnercap/publicsanitizedrefusal+all128unchanged allreached; sourcecap23e3/static9fa259, no product/ABI/limit change. Earlier sourceH45 NEW74 stays73PASS1FAIL/CLEAN95c6/raw1dac, healthy1PASSd38c separate and73passing scopes retaineda78a; repaired1 separate diagnostic, NOTfresh74wholepass. Across retained receipts new75distinct checks completed, not one new75/fullacceptance. '
    'OrdinaryCurrent8fb dependency3 Coretest3a59/Native46118/MF86e3 exact; oldproducts/policy/deadlines/321hashes fixed, actualfailed3ONLY3PASS289e on8fb/currentPG54GREEN qualified, no transferoldGREEN towholePortal. Current NORMAL54 ACTUALLY RUNNING underGateexclusiveCurrentWGitHF onownfrozencopy/labelPRE-P6-STARTUP-CURRENT54-A; source8fb/2513, no Parentedits or repeatedpassedfocus. NEXT prepare exact originalnormalfullactual64 forPortal7a08, dispatch after Current54terminal and no unresolvedsameinputfailure; no diagnostic/base/delta/scopeoverride or legacyhandpicks. '
    'All9/effective6/currentanswers2b73 held, original legacy37/old129architecture/producer90 included in requiredaffected qualification. Actualsignins/Kimirenewal/captures/canaries/probes BLOCKEDuntilP7P8acceptance, no earlyask/fakeGREEN. Source9HOLD; parentRootPortalGitHF/index; HTTP5Draft195compileWIPb767/staticprooffinalpendingseparateW. NativeUID/cohort/HTTP/HTTPS/SSE/default/VERSIONdurablehistory/finalwholegates/integratedacceptance/verifiedmerge/release/deploy/full6 OPEN. Originalsync85499 currentlypending/no terminalreported; priorLOCK_HELD/no break/cachememorymirrorUNCONFIRMED untilactualsuccess. No P5app/IMAGE/.3 ownership change/Rootgrant/paid/LIVE/RouterOS/deploy action.')
lines = '\n\n'.join(parts).splitlines()
prefix = '| P6 private portal Core IPC consumer |'
ids = [i for i, s in enumerate(lines) if s.startswith(prefix)]
assert len(ids) == 1
lines[ids[0]] = prefix + ' RootCodex01a1d35d-6f16 / source9HOLD +RootGitHF / win-naji; [Draft194](https://github.com/prositesa/crypto/pull/194) | Composed7a08/T43e7/2539/PG64GREEN/sourceC0634590+08c157; cap1actual1PASS/CLEANa0ba after73PASS+healthy1 retained separately, no freshwhole74/75claim. Upstream3exact8fb/actual3PASS289e. NEXTrequiredNORMALactual64 afterCurrent54terminal/no unresolvedsharedinputfailure; native/default/HTTPHTTPS-SSE/VERSION/release/full6OPEN. |'
end = lines.index('## Now (current entries only)')
ids = [i for i, s in enumerate(lines[:end]) if s.startswith('- جُمعت مدخلات الإقلاع المصححة مع اختبار حد الحجم المقوّى')]
assert len(ids) == 1
lines[ids[0]] = '- نجح اختبار حد الحجم المقوّى فعلًا مع ثبات المصدر وبقاء جميع الصفوف، ونجح الفحص السابق للنسخة المجمعة. اكتملت ضوابط الربط الجديدة عبر إيصالاتها المحفوظة؛ فحص النطاق المتأثر الكامل والتأهيل الأصلي وبقية متطلبات٦ باقية.'
assert hp.read_bytes() == ho
hp.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
assert not subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=W).strip()
subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=W, check=True)
assert subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=W).strip() == b'docs/HANDOFF.md'
subprocess.run(['git', 'commit', '-m', 'docs(p6): record actual portal cap subject pass and current scope qualification'], cwd=W, check=True)
subprocess.run(['git', 'push', 'origin', 'codex/p6-portal-core-ipc'], cwd=W, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip()
assert subprocess.check_output(['git', 'ls-remote', 'origin', 'refs/heads/codex/p6-portal-core-ipc'], cwd=R).decode().split()[0] == head
(E / 'HF_RESULT.json').write_text(json.dumps({'commit': head, 'source_head': q['head'], 'ROOT': sha(p.read_bytes()), 'PG': sha(pgp.read_bytes()), 'normal64_not_started': True, 'Current54_running_independent': True}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('PORTAL_CAP1_ACTUAL_RECORDED', head)
