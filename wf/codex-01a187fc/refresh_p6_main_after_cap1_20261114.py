from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'main-current-pointers-v4'
assert not E.exists()
def git(*args):
    return subprocess.check_output(['git', *args], cwd=R).decode('utf-8').strip()
assert git('branch', '--show-current') == 'main' and not git('status', '--porcelain')
head0 = git('rev-parse', 'HEAD')
hp = R / 'docs/HANDOFF.md'
raw = hp.read_bytes()
parts = raw.decode('utf-8').split('\n\n')
stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
facts = {
    'CURRENTSTARTUP POINTER ONLY': 'Draft193/codex/p6-current-status-startup exactsource8fb909673c07d0307fdc737ac0e1b7f829c3f4c5/T112b93c81300ecf6ed35425dfb44ea42fcd4ebe5/2513. Fixture2 Core3a59/Native46118/MF86e3 all321/RootC0e0e2/static13e4 held; originalPG54GREEN and actual repaired3ONLY3PASS/CLEAN289e2e9a, source/raw beforeafter exact. Old235232PASS3FAIL9f1f and interrupted243 retained historical, passing232 not replayed/no fresh235claim. Required NORMAL original845 fullactual54 ACTUALLYRUNNING PRE-P6-STARTUP-CURRENT54-A via383826, source8fb/PGdefault mergebase0f945/54equalpaths/314AST inputs, GateexclusiveCurrentWGitHF/index/no source changes; dispatchHF7debf19c/pree0f34bc8. No diagnostic/base/delta/scope override, terminalPENDING. CurrentWhole54/native/default/VERSION/release/finaltrain/verifiedmerge/deploy/full6 OPEN.',
    'PORTALCOREIPC POINTER': 'Draft194/codex/p6-portal-core-ipc exactcomposedsource7a08b3c7d5d1ad04e203bd7efbd21879ee5401da/T43e7f2990286d959baa25114b066d77be3753f54/2539, docsdf91ae94. Finalsource9C0634590 originalproduct8 unchanged +RootcapdeltaC008c157 sourcecap23e3/static9fa259; ordinaryCurrent8fb test2/MF86e3 exact and upstream3actualPASS289e qualified. Original currentPG64GREEN/all2539 exact; actual cap1PASS/CLEANa0ba5e1b proves strictschema/canonicaloversize/originalinnercap/publicsanitizedrefusal/all128rows held. Prior NEW74 stays73P1F95c6, passing73a78a +healthy1d38c separatelyretained/notreplayed, no freshwhole74/75GREEN. Required originalNORMALfullactual64 adapter8e448/selectorfullPG64/byteinverse proof74c389 PREPARED_NOTDISPATCHED; waitsCurrent54terminal and disposition of any sharedinputfailure. NativeUID/cohort/HTTP/HTTPS/SSE/default/VERSIONhistory/finalwholegates/IRacceptance/verifiedmerge/release/deploy/full6 OPEN. Source9HOLD/RootPortalWGitHF.',
    'PORTALHTTPRUNTIME POINTER': 'Draft195 https://github.com/prositesa/crypto/pull/195 OPEN/DRAFT/noautoMerge, codex/p6-portal-http-runtime/currentWIPb767f324642c305e94166d2fcc412ccfc47848ec. ExistingL12/B11+AM6/FN2/current2b73 qualifieddf1898ee/claimdced beforeedit. Sameauthor5ACTIVE, only security additivepaired_read/NEWapp/__init__/newhttp_reads+app tests; checkpoint002ae37 immutable5 index-only committed without replacing live author bytes. CompileONLY WIP, originalstatic001Ruff17/Mypy2/format2 and laterstaticfailures preserved; finalstatic5/inverse/census/sourcefreeze/oneintegratedreview/actualASGIhealthy+affected/Rootfinitearchitecture2 PENDING. Same original custody/Security/Pair/Core, actualsend currentcookie, noGETmutation/newframework/package/P17rewrite/defaultlistener/authgrant. Dependency194 newcap/fixture join stillrequired later onthissourcebranch. Native1002/1003/RootTLS/defaultIMAGE/SSE/VERSION/fullgates/release/full6 OPEN. ParentGitHF/index, author5 only; original canonicalcache/sharedmemory stays here.',
}
for key, fact in facts.items():
    ids = [i for i, x in enumerate(parts) if x.startswith('ANSWER ') and key in x]
    assert len(ids) == 1, key
    parts[ids[0]] = f'ANSWER {stamp} TO ROOT / CODEX-P5: {key}; sameRootCodex01a1d35d-6f16/win-naji. ' + fact + ' Effective6/currentanswers2b73 held; realprovider signins/Kimirenewal/captures/canaries/probes BLOCKEDuntilP7P8acceptance, no earlyask/fakeGREEN. Originalsync85499 TERMINALexit1LOCK_HELD, no lockbreak; ordinarytrackedsource/docs pushed, ignoredcache/sharedmemorymirrorUNCONFIRMED. SelectedGitHubreference evidence retained/no scopefreeze; no native/paid/LIVE/RouterOS/deploy action.'
lines = '\n\n'.join(parts).splitlines()
rows = {
    '| P6 genuine current-account STARTUP STATUS vertical |': ' RootCodex01a1d35d-6f16 / GateexclusiveCurrentWGitHF +Root / win-naji; [Draft193](https://github.com/prositesa/crypto/pull/193) | POINTER actualfailed3PASS289e/currentPG54GREEN on8fb/source33+321held; originalNORMALfullactual54 RUNNING PRE-P6-STARTUP-CURRENT54-A/pree0f34/claim7de. Old235232P3F+old243interrupted retained/no replay. Native/default/VERSION/release/full6OPEN. |',
    '| P6 private portal Core IPC consumer |': ' RootCodex01a1d35d-6f16 / source9HOLD +Root / win-naji; [Draft194](https://github.com/prositesa/crypto/pull/194) | POINTER7a08/2539/PG64GREEN/C0634590+08c157; cap1PASSa0ba+old73+healthy1 distinctretained. Fixedupstream8fb3PASSqualified. Normal64 prepared8e448 NOTdispatched untilCurrent54terminal/sharedfailuredisposition. Native/default/HTTPHTTPS-SSE/VERSION/release/full6OPEN. |',
    '| P6 actual browser HTTP pairing and private read |': ' RootCodex01a1d35d-6f16 / transportauthor5ACTIVE +Root / win-naji; [Draft195](https://github.com/prositesa/crypto/pull/195) | POINTER WIP5b767/checkpointae37 compileONLY; liveauthorstatic/inverse/census/freeze active, initialstaticR17M2F2 failuresretained. Oneintegratedreview/actualASGI/architecture2/native/TLS/default/SSE/full6 PENDING/notready/noautoMerge. |',
}
for prefix, suffix in rows.items():
    ids = [i for i, s in enumerate(lines) if s.startswith(prefix)]
    assert len(ids) == 1
    lines[ids[0]] = prefix + suffix
end = lines.index('## Now (current entries only)')
for prefix, value in (
    ('- انتهت الحالات المتبقية بـ٢٣٢ نجاحًا و٣ إخفاقات؛', '- نجحت الحالات الثلاث المصححة فعلًا مع ثبات المصدر، وبدأ فحص نطاق مسار الإقلاع المتأثر كاملًا. النتائج القديمة محفوظة دون إعادة الناجح؛ التأهيل على الراوتر والقبول الكامل للمرحلة٦ باقيان.'),
    ('- نجحت القراءة الأصلية الأولى بين البوابة وCore،', '- نجح اختبار الحجم المقوّى، مع حفظ٧٣ نجاحًا والقراءة الأصلية السليمة منفصلين؛ فحص نطاق ربط البوابة الكامل ينتظر نتيجة مسار الإقلاع. تنفيذ المتصفح محفوظ غير مكتمل في مسودة١٩٥ وفحوصه مستمرة؛ HTTPS والتحديثات المباشرة والإصدار والقبول الكامل باقية.'),
):
    ids = [i for i, s in enumerate(lines[:end]) if s.startswith(prefix)]
    assert len(ids) == 1, prefix
    lines[ids[0]] = value
assert hp.read_bytes() == raw and git('rev-parse', 'HEAD') == head0
assert not git('diff', '--cached', '--name-only')
hp.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=R, check=True)
assert git('diff', '--cached', '--name-only') == 'docs/HANDOFF.md'
subprocess.run(['git', 'commit', '-m', 'docs(p6): refresh actual fixed controls running acceptance and HTTP draft status'], cwd=R, check=True)
subprocess.run(['git', 'push', 'origin', 'main'], cwd=R, check=True)
head = git('rev-parse', 'HEAD')
assert git('ls-remote', 'origin', 'refs/heads/main').split()[0] == head
E.mkdir()
(E / 'BEFORE_HANDOFF.md').write_bytes(raw)
(E / 'RESULT.json').write_text(json.dumps({'main': head, 'previous_main': head0, 'HF_only': True, 'source_worktrees_untouched': True, 'other_owner_sections_preserved': True, 'original_sync_85499': {'exit': 1, 'status': 'LOCK_HELD', 'lock_broken': False}, 'ignored_mirror': 'UNCONFIRMED'}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('CURRENT_MAIN_POINTERS_V4_PUSHED', head)
