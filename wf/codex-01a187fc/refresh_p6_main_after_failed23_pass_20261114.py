from pathlib import Path
import datetime
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'main-current-pointers-v5'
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
 'CURRENTSTARTUP POINTER ONLY': 'Draft193/codex/p6-current-status-startup source8e5724b430cd221eed8c7db43f830cd283858dfd/T72c2069c12d402828d654561d4201af02d5da94f/count2513; latestterminalHFbbe787f1. OriginalNORMALfullactual54 source8fb isRED23FAIL11764PASS/CLEANce905a36/raw452861/2683.5s/no skips/deselection, allsourceheld. Source diagnosisaf9+independentGate: oldfilefixtureonlycalls/login missesSTATUSchild beforefactoryrecover_statuses; callerfixtureclosurepreflight missed beforeexpensivegate. Source4imports/10marks CP715d/static4PASScd94/RootSOURCE_C0f3c6/allbusinessbodies+69cases+sharedfixtures/source33/MF321held, no product/UID/permission/deadline changes. ActualONLYfailed23 now23PASS/CLEAN2049e6f8/20.8s/on8e57/newPG54GREEN; excludedearlier3PASS and11764notreplayed, originalwhole54 remainsRED/notfreshwholeGREEN. CurrentW cleanreleasedtoRoot; no reruns. Native/default/VERSION/finaltrain/verifiedmerge/release/deploy/full6 OPEN.',
 'PORTALCOREIPC POINTER': 'Draft194/codex/p6-portal-core-ipc composed0ab339ba4d9a53ee76cf169a3335ffa4a4b1c120/Td38274903e44b1be4c5f08519b595139ab7d41e0/count2539 ordinaryjoinedCurrent37fixture4 after23actualPASS2049. All9Portal namedpins unchanged/Rootfactory6613 preservesclaimedhunk; sourcebatchC0634590+capdelta08c157/currentfixtureC0f3c6 and originalproduct33/MF86e3/all321 held. Healthy1d38c+remaining73+cap1a0ba distinctreceiptsretained, no newwhole75claim; original74 remains73P1F. NeworiginalPGhost8911 fixture4-pregate-v1 RUNNING/terminalpending; GateexclusivePortalGitHF/index records/no sourceedits. ConditionalFIRSTNORMALoriginal845 completeactual64 onlyafternewPG0/all2539+scope/current54coverage/inputqualification, approved8e448/exactnewPGarray/no diagnostic/base/delta/scopeoverride. Notdispatchedyet. Oldnormal54RED preserved; no handpicked oldGreen transfer. NativeUID/cohort/HTTP/HTTPS/SSE/default/fullB11reads+writes/Arabicassets/VERSION/fullbothlegs/finaltrain/IRacceptance/verifiedmerge/release/deploy/full6 OPEN.',
 'PORTALHTTPRUNTIME POINTER': 'Draft195 https://github.com/prositesa/crypto/pull/195 OPEN/DRAFT/noautoMerge, codex/p6-portal-http-runtime. Exactrepair5cdf329 preserved2a84bc19/static5PASSbda40/25functions50casesUNRUN, old31assertions+oldSecurityprefix/domain/old91/source9/effective6held. DeltaSOURCEreviewbd124 closes01tasks/02originaljoins/03directparserorigins+lint1, OPEN1safe-fallbackoperands: sourceHOLDdetectscorruptedSAFE_BODY/HEADERS butfallbackreads them. BEFOREEDITclaimcb27 SOURCE2app.py/test_app.py ACTIVE retain/passoriginalimmutableoperands+twoactualASGIcases; other3/old50fixed, no newroute/policy/ABI/Rootgrant. ParentGitHF/index/Rootarchitecture2; finalsource2static/inverse/checkpoint/independentdelta thenordinaryPortalupstreamjoin/architecturequalification/currentPG/actualhealthy1+remaining, notreadinessfromsourcePASS. Native1002/1003/1001cohort/defaultTLS/provision/launchererrortraceback+cause redaction/SSE/otherB11reads+writes/localArabicassets/fullgates/release/full6 OPEN. VERSIONcontract06171 factproducer5proposed/reviewable butfullsource-eventdurableconsumption/orphanpolicy/reader8nativecohortUNRESOLVED/no sourceclaim; no standaloneclassifier revived. RemainingB11consumer qualification READONLYunderSafeBoxagent, notnewsourcepermission.',
}
for key, value in facts.items():
    ids = [i for i, p in enumerate(parts) if p.startswith('ANSWER ') and key in p]
    assert len(ids) == 1
    parts[ids[0]] = f'ANSWER {stamp} TO ROOT / CODEX-P5: {key}; sameRootCodex01a1d35d-6f16/win-naji. ' + value + ' Currentanswers2b73/effective6held; realprovider signins/Kimirenewal/captures/canaries/probes BLOCKEDuntilP7P8acceptance/no earlyask/fakeGREEN. SelectedGitHubreference evidence remainsqualified/no scopefreeze/no newpackageadoption. Source/docs ordinarypushed, originalsync7331TERMINALLOCK_HELD/e03c935c/no lockbreak/cachememorymirrorUNCONFIRMED; existingmemorynote01ea9c3d updatedinplace. No P5app/IMAGE/.3/paid/LIVE/RouterOS/deployment action.'
lines = '\n\n'.join(parts).splitlines()
rows = {
 '| P6 genuine current-account STARTUP STATUS vertical |': ' RootCodex01a1d35d-6f16 / source37HOLD +Root / win-naji; [Draft193](https://github.com/prositesa/crypto/pull/193) | POINTER actualfailed23ONLY23PASS2049/newPG54GREEN on8e57/2513/source37C0f3c6/all321held. OriginalNORMAL54RED23F11764Pce905 remainshistoricalactual/notupgraded; no old3/11764replay. CurrentWcleanbbe787; native/default/VERSION/finaltrain/release/full6OPEN. |',
 '| P6 private portal Core IPC consumer |': ' RootCodex01a1d35d-6f16 / GateexclusivePortalGitHF +Root / win-naji; [Draft194](https://github.com/prositesa/crypto/pull/194) | POINTER0ab339/2539/9unchangedC0634590+08c157; ordinaryCurrent37fixture4+23PASS2049 qualified. NewPG8911RUNNING; FIRSTNORMALactual64conditionalnewPG0/allinputs/no overrides, NOTdispatched. Native/default/HTTPHTTPS-SSE/B11/assets/VERSION/release/full6OPEN. |',
 '| P6 actual browser HTTP pairing and private read |': ' RootCodex01a1d35d-6f16 / sameauthor2REPAIR +Root / win-naji; [Draft195](https://github.com/prositesa/crypto/pull/195) | POINTER5cdf/staticbdaPASS/50UNRUN saved2a84; deltareviewbd124SOURCEclosed3+lint/OPEN1fallbackoperands. Beforeeditclaimcb27 source2+twoASGIcontrolsACTIVE; other3/old50fixed. FinalIR/join/PG/healthy1/native/defaultTLS/errorlogging/SSE/B11/assets/full6OPEN. |',
}
for prefix, value in rows.items():
    ids = [i for i, s in enumerate(lines) if s.startswith(prefix)]
    assert len(ids) == 1
    lines[ids[0]] = prefix + value
end = lines.index('## Now (current entries only)')
for prefix, value in (
 ('- نجحت الحالات الثلاث المصححة فعلًا مع ثبات المصدر،', '- انتهى فحص الإقلاع المتأثر بـ١١٧٦٤ نجاحًا و٢٣ إخفاق تهيئة؛ صُححت التهيئة واجتازت الحالات٢٣ وحدها على النسخة الجديدة. النتيجة الكاملة القديمة محفوظة غير مقبولة، والقبول الشامل والتأهيل الأصلي باقيان.'),
 ('- نجح اختبار الحجم المقوّى، مع حفظ٧٣ نجاحًا', '- دُمج تصحيح التهيئة في ربط البوابة، ويليه فحص النطاق الكامل لأول مرة. مراجعة ربط المتصفح أغلقت ثلاث ملاحظات مصدرية وبقي تثبيت رد الرفض؛ واجهة٦ بأوامرها وHTTPS والتحديثات المباشرة والإصدار والقبول على الراوتر باقية.'),
):
    ids = [i for i, s in enumerate(lines[:end]) if s.startswith(prefix)]
    assert len(ids) == 1, prefix
    lines[ids[0]] = value
assert hp.read_bytes() == raw and git('rev-parse', 'HEAD') == head0
assert not git('diff', '--cached', '--name-only')
hp.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=R, check=True)
assert git('diff', '--cached', '--name-only') == 'docs/HANDOFF.md'
subprocess.run(['git', 'commit', '-m', 'docs(p6): record repaired startup scope actuals and remaining portal acceptance'], cwd=R, check=True)
subprocess.run(['git', 'push', 'origin', 'main'], cwd=R, check=True)
head = git('rev-parse', 'HEAD')
assert git('ls-remote', 'origin', 'refs/heads/main').split()[0] == head
E.mkdir()
(E / 'BEFORE_HANDOFF.md').write_bytes(raw)
(E / 'RESULT.json').write_text(json.dumps({'main': head, 'previous_main': head0, 'HF_only': True, 'other_owner_sections_preserved': True, 'source_worktrees_untouched': True, 'phase6_OPEN': True, 'sync_mirror_UNCONFIRMED': True}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('CURRENT_MAIN_POINTERS_V5_PUSHED', head)
