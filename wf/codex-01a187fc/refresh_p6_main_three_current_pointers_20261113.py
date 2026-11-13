from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'main-current-pointers-v3'
assert not E.exists()
def git(*args):
    return subprocess.check_output(['git', *args], cwd=R).decode('utf-8').strip()
assert git('branch', '--show-current') == 'main'
assert not git('status', '--porcelain')
head0 = git('rev-parse', 'HEAD')
p = R / 'docs/HANDOFF.md'
raw = p.read_bytes()
parts = raw.decode('utf-8').split('\n\n')
stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
current = ('Actual REMAINING235 diagnostic on H0c6a/T9d88/count2513 TERMINAL3FAIL232PASS/CLEAN, ROOT9f1f8f2db4d3e99d317829d35dda5d7306b2ec13cc08ca7167a569a3056be2a5, raw329b9994; allsource beforeafter exact. '
           'Passing232 scope custody67ccad64 is source-bound derived membership, not invented original positive nodeIDs. Original uncompleted243/oldfailures preserved. '
           'Sameowner beforeeditclaim797692fc3a/source2 Coretest3a11helper+Native77c1oracle ACTIVE: authoritative exact PROV.CLI_ERROR enum and original Runner Refused/no-output schema, no product/Root/grant/deadline change, fake output/terminal/cleanup or swallowed retained debt. '
           'RootGitHF/MF single existing FILE row; source2 static/inverse/Rootreview/freeze/currentPG then ONLY failed3. Formal54/native/default/VERSION/release/verifiedmerge/deploy/fullPhase6 OPEN. '
           'Existing actual subject2PASS922802c0/Corefailed4PASS98fd/newpipe1PASS6a1fb/healthy6 preserved without replay. Source/docs ordinary pushed; ignoredcache/sharedmemory mirrorUNCONFIRMED/originalsyncLOCK_HELD/no break.')
portal = ('Exact frozen9 H45c3b662e4a51bcb9f3d79473f03eef01546c124/Tc8f9526d05a6b4526722b7cc410c15c07a9ba094/count2539, latestdocs727b845; ordinary186/190/187/current1930c6a joined. '
          'Final integrated SOURCE_C0/open0 review634590cd8ee821ccdeef0a650200624d1f8ffc925ae0c98e063ee70b8b8e62e6, originalscanner finiteCore2 and guardflowrepair included, old37+129funcs held. '
          'Original actual PG64 GREEN/all2539 held; genuine nativeCore/Admin/Projection/client firsthealthy1 PASS/CLEANd38c88349e6bcdf7a06e9e2c50cb4b345df5296f593ded002b3bbaef50e2b725. '
          'NEW74 actualDIAGNOSTIC dispatched unchanged4ce1/original845 on ownfrozenp6-portal-new74, preflight282d2e99/selectors3c758e52/19fn74; legacy37/healthy1/upstream3 not replayed. '
          'Normal64 STOP pending upstreamactual3 repair/qualification/ordinaryjoin/freshPG. Source9HOLD; no wholeaffected/nativeUID/HTTP/HTTPS/SSE/default/finaltrain/merge/release/deploy/full6 acceptance. '
          'Mandatory effective6/currentanswers2b73 held; actualsignins/Kimirenewal/probes BLOCKED P7/P8 acceptance, no earlyask/fakeGREEN. Selected external references retained; no blanketfreeze or newpackageadoption. '
          'VERSION384d classifier withdrawn b50c; durableactualaccepted+retired predecessor contract706 partial/unimplemented. RootPortalWGitHF; no P5app/IMAGE/.3 edits.')
for marker, title, body in (
    ('CURRENTSTARTUP POINTER ONLY', 'CURRENTSTARTUP POINTER ONLY DraftPR193/codex/p6-current-status-startup', current),
    ('PORTALCOREIPC ', 'PORTALCOREIPC POINTER DraftPR194/codex/p6-portal-core-ipc', portal),
):
    ids = [i for i, x in enumerate(parts) if x.startswith('ANSWER ') and marker in x]
    assert len(ids) == 1, marker
    parts[ids[0]] = f'ANSWER {stamp} TO ROOT / CODEX-P5: {title}; sameRootCodex01a1d35d-6f16/win-naji. ' + body
t = '\n\n'.join(parts)
assert 'PORTALHTTPRUNTIME POINTER' not in t
marker = '## Now (current entries only)\n'
assert t.count(marker) == 1
http = (f'ANSWER {stamp} TO ROOT / CODEX-P5: PORTALHTTPRUNTIME POINTER CLAIMdced34ab89a3e486cf2cf26b04613403f428738a/codex/p6-portal-http-runtime, temporaryclaimedW .claude/worktrees/p6-portal-http-runtime; canonicalcache/sharedmemory stays originalCRYPTO. '
        'Existing L12/B11+AM6/FN2/current2b73/qualificationdf1898ee; actualowner RootCodex01a1d35d-6f16/win-naji +transportauthor5 ACTIVE. '
        'Only additive security.paired_read, NEWapp.py, truthful__init__, NEWhttp_reads/app tests. Existing initial_pair POST +ONE protectedGET, original sameDeviceCustody/Security/Pair/Core/current actualASGI send and noGETmutation. '
        'RootGitHF/index exclusive/architecture2reservedHOLD, frozenPortal9/old91/domainkernels/write/bootstrap/rotation/revoke/product paths fixed. No newframework/package/defaultlistener/authsource/Rootpermission/P17rewrite. '
        'Native1002/1003/TLS/default/IMAGE/SSE/VERSION/finalgates/IR/verifiedmerge/release/deploy/full6 OPEN. ActualsigninsuntilP7/P8BLOCKED. Next exact5 sourcecheckpoint/static/healthyfirstcontrols ->Rootreview/freeze/actualLinux. '
        'Branchclaim ordinarypushed/remoteverified, originalsyncLOCK_HELD/mirrorUNCONFIRMED; no other worktree source edits.')
t = t.replace(marker, marker + '\n' + http + '\n', 1)
lines = t.splitlines()
rows = {
    '| P6 genuine current-account STARTUP STATUS vertical |': '| P6 genuine current-account STARTUP STATUS vertical | RootCodex01a1d35d-6f16 / source2SafeBoxauthor +Root / win-naji; [Draft#193](https://github.com/prositesa/crypto/pull/193) | POINTERONLY Actual235=232PASS3FAIL/CLEAN9f1f8; claim797692fc exacttestmapping2 ACTIVE/no productchange. Preserve232; source/static/review/MF/currentPG/failed3ONLY NEXT. Formal54/native/default/VERSION/release/finaltrain/full6OPEN. |',
    '| P6 private portal Core IPC consumer |': '| P6 private portal Core IPC consumer | RootCodex01a1d35d-6f16 / frozenauthor9 +GateNEW74 +Root / win-naji; [Draft#194](https://github.com/prositesa/crypto/pull/194) | POINTERONLY H45c3/Tc8/2539/source9C0634590/actualPG64GREEN; healthy1PASSd38c. New74 diagnosticACTUALRUNNING19fn74/282d2e99, no passingreplay; normal64blockedupstream3. Native/default/HTTPHTTPS-SSE/release/full6OPEN. |',
}
for prefix, value in rows.items():
    ids = [i for i, s in enumerate(lines) if s.startswith(prefix)]
    assert len(ids) == 1
    lines[ids[0]] = value
newrow = '| P6 actual browser HTTP pairing and private read |'
assert not any(s.startswith(newrow) for s in lines)
idx = next(i for i, s in enumerate(lines) if s.startswith('| P6 private portal Core IPC consumer |'))
lines.insert(idx + 1, newrow + ' RootCodex01a1d35d-6f16 / transportauthor5 +Root / win-naji; codex/p6-portal-http-runtime | CLAIMdced34ab BEFORE SOURCE/qualifieddf1898ee/effective6/current2b73; source5ACTIVE in isolateddependentW, Rootarchitecture2HOLD. Exact original ASGI pairedGET+existingbootstrap; static/healthyfirst/review/gates/native/TLS/default/SSE/full6OPEN. |')
end = lines.index('## Now (current entries only)')
for prefix, value in (
    ('- نجحت الحالات الأربع المصححة وضابط تنظيف الأنبوب.', '- انتهت الحالات المتبقية بـ٢٣٢ نجاحًا و٣ إخفاقات؛ حُجز تصحيح مساعد الرد المرفوض وتوقع تعداد الخطأ في ملفَي الاختبار الأصليين دون تغيير المنتج. يُعاد الفاشل وحده بعد التحقق، والفحوص الشاملة والمرحلة٦ مفتوحة.'),
    ('- ربط البوابة محفوظ في مسودة١٩٤؛', '- نجحت القراءة الأصلية الأولى بين البوابة وCore، وأُغلقت المراجعة المصدرية للملفات التسعة؛ بدأ فحص٧٤ حالة جديدة. بدأ ربط المتصفح والاقتران في فرعه المحدد؛ HTTPS والتحديثات المباشرة والإصدار والتأهيل الأصلي والقبول الكامل باقية.'),
):
    ids = [i for i, s in enumerate(lines[:end]) if s.startswith(prefix)]
    assert len(ids) == 1, prefix
    lines[ids[0]] = value
assert p.read_bytes() == raw and git('rev-parse', 'HEAD') == head0
assert not git('diff', '--cached', '--name-only')
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=R, check=True)
assert git('diff', '--cached', '--name-only') == 'docs/HANDOFF.md'
subprocess.run(['git', 'commit', '-m', 'docs(p6): record actual startup failures portal read and HTTP runtime ownership'], cwd=R, check=True)
subprocess.run(['git', 'push', 'origin', 'main'], cwd=R, check=True)
head = git('rev-parse', 'HEAD')
assert git('ls-remote', 'origin', 'refs/heads/main').split()[0] == head
E.mkdir()
(E / 'BEFORE_HANDOFF.md').write_bytes(raw)
(E / 'RESULT.json').write_text(json.dumps({'previous_main': head0, 'main': head, 'HF_only': True, 'other_owner_sections_preserved': True, 'source_or_other_worktree_edits': False}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('CURRENT_MAIN_THREE_POINTERS_PUSHED', head)
