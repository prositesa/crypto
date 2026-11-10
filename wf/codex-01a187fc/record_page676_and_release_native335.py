from pathlib import Path
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1'
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair/r2/image-data-rebind'
frontier_raw = (Q / 'DIAG-PAPER-PAGE676-ARM-A/ROOT_PAGE676_FRONTIER.json').read_bytes()
assert hashlib.sha256(frontier_raw).hexdigest() == 'e47714ab767c952cdd22a1d258d6b7eb5ac1ccf70f259875cf5df183cb255445'
frontier = json.loads(frontier_raw)
assert [row['request']['timeframe'] for row in frontier['actual_published_pages']] == ['1m', '3m', '5m']
assert all(row['store_return'] == 499 for row in frontier['actual_published_pages'])
assert frontier['source_and_cleanup']['router']['removed']
packet_raw = (B / 'UID_IMAGE_KIT_DELIVERY_READY_SOURCE_ONLY.json').read_bytes()
assert hashlib.sha256(packet_raw).hexdigest() == 'f53f33b273f5f38211ec887175adafff1416e59e830b4902842c9392dd99a6ba'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
delta = subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'diff', '--name-only', '1d1d08a8f9aa0c4bda2a0d2bba749451450e63ea', 'a1cadf7ad86d9b8080318a4dd740631380f772b1'], cwd=R, env=env).decode('utf-8').splitlines()
assert delta == ['docs/HANDOFF.md']
hf = R / 'docs/HANDOFF.md'
raw = hf.read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
old = 'RootRELEASES ONLYsameoriginalPAPERtarget DIAG-PAPER-PAGE676-ARM-A OWNrun-quality-page676-paper1-arm/canonical845diagnostic/officialrouter-pytest/native.3; newcompile-onlyPAGE7guard mustpass onfrozenactual676 BEFOREcourier, no original14/19/22/firstPRIMARYreplay.'
assert text.count(old) == 1
text = text.replace(old, 'ActualPAPER676 TERMINAL1FAIL+samecase1teardownERROR0PASS/93.3s/CLEAN/sourceheld/complete+removedTRUE/c4feb4d8; PAGE7preflightPASSED. Actualfrontiere47714ab:1m+3m+5m EACHHTTP200/JSON499/Kline499/HistoryMerge499/PUBLISHED/store499,16observedslots/gradeUNKNOWN/noPAGEoverfloworambiguity; critical15m/1h/4h+books/readiness stillmissing, NO_TRADE/loopP993966ms13samples/breadth61bad61. CostobserverOFF/COST3mask0/all14masksqualified/global0/COSTUNMEASURED; no soleCPU/TCP/copycause or performancebenefitclaim fromuncontrolledold/new. NewwarningsSocket/SelectorTransport/StreamWriter teardown keptasERROR, notignored. Rootowns actualmeasuredloopcause+ownedHTTPcleanup diagnosis SAMEquality676W, no furtherPAPERrerun withoutchangedinput/failure-specificscope; actualP4/PRIMARY/acceptedorder/MARKETunreached.', 1)
old = 'Rootplans FIRSTnativecurrent2module335 onlyAFTERactualPAPER676terminal/queuefree, officialstrictdiagnostic ownfrozen1d; notstarted/queuedasreadyyet.'
assert text.count(old) == 1
text = text.replace(old, 'PAPER676nowterminal/queueFREE. RootRELEASES FIRSTnativecurrent2module335 boundedDIAG-P6-IMAGE1D-ARM-A OWNrun-p6-image1d-diag-arm/official845diagnostic/router-pytest/strictcleanup/all2512RAW; no protectedRolewindow or .4/.5. ActualuserRoot3caseRoleacceptance remainsseparate.', 1)
old = 'UIDuniquegovernedcacheKIT/table successor preparationongoing no moretrackededit;'
assert text.count(old) == 1
text = text.replace(old, 'UIDdeliveredcurrentDRAFT_HOLD KITe6cdfc2f/ZIP261e7948/sourcepacket10d78/sidecarf53f33b2, docs-onlycarriera1cadf7a/onlyHFdelta to1d; source/test1dheld andauthorWhandedRoot/UIDstopped. RootRELEASES Recon SAMEcurrentRouteB/KIT integrated reviewdelta usingpriorreview+14RSCwholeR8/sizeinverse/new25filebindings/control11DATALiterals/135asserts/194payloadinputs, no old253/247 replay or runtimeimport/test/operatorgrant. ReportROOT currentdraftSourceclosed orprecisefinding; Rootowns U0/operatorreview/window/finalrelease;', 1)
lines = text.splitlines(keepends=True)
states = {
 'P5 PRICE native target integration': 'PAPER676actual1F1teardownE/93.3s/CLEAN/removed/c4feb4d8, PAGE7guardpassed. Actual3pages1m/3m/5m EACH499PUBLISHED; criticalframes/books/readinessunavailable/globalNO_TRADE/loopP993966ms13samples/breadth61bad61/COSTUNMEASURED. Rootactualcause+ownedHTTPcleanup diagnosis, no performance/soleTCPcause/acceptedorderclaim. Quality22nativePASS held, full5OPEN.',
 'P6 SI9 authenticated initialization and recovery': 'Current1d local335PASS96f4/defaultPG0; FIRSTnative335 released ownrun-p6-image1d-diag-arm AFTERPAPERterminal. Imagec4/new9d92/S1actual23PASS held. UIDDRAFTKITe6cd/ZIP261e/doc-onlya1/source1dheld/authorWRoot; Recon samecurrentbatchSource/KIT reviewdelta released. ActualRootroles/U0/U1/modes/getters/operatorACK/wholegates/release/full6OPEN; no protectedwindow/transport.',
 'Phase 5 full closure': 'OPEN. PAPER676actual1F1teardownE/c4feb4d8/CLEAN/removed; actual3x499PUBLISHED pages1m/3m/5m butcriticalframes/books/readinessmissing/NO_TRADE/loopP993966ms. Quality22nativePASS held; Rootdiagnoses actualremainingloopcause+ownedHTTPcleanup without relaxingclock/peer61/readiness. E11S9sourceactive/effects+completedflatpositive/default/MV/E17-19/fullV/wholegates/review/verifiedmerges/deploy/acceptanceOPEN. Historical8d7furthest startup/P4 beforefirstorderrefused retained.'
}
for title, state in states.items():
    hits = [i for i, line in enumerate(lines) if line.startswith('| ' + title + ' |')]
    assert len(hits) == 1
    lines[hits[0]] = f'| {title} | Root01a187fc / Recon KIT review / E11 recovery / win-naji | {state} |\n'
hits = [i for i, line in enumerate(lines) if line.startswith('- نجحت حالات نسخ بيانات السوق٢٢ على معمارية الراوتر')]
assert len(hits) == 1
lines[hits[0]] = '- اختبار التداول الحالي حفظ ثلاث صفحات فعلية، كل صفحة٤٩٩ شمعة، لكنه لم يبلغ الجاهزية: الأطر المطلوبة ودفتر الأوامر ما زالت ناقصة مع تأخر مقاس في حلقة التشغيل، وظهر خطأ تنظيف اتصال أيضًا. المصدر والتنظيف الخارجي للفحص مطابقان؛ تحديد السبب وإصلاحه والتداول المقبول والتشغيل الكامل باقية، ولا تحسن أداء مثبت بعد.\n'
assert hf.read_bytes() == raw
hf.write_text(''.join(lines), encoding='utf-8', newline='\n')
for args in [['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Record actual paper readiness frontier and verify current image natively'], ['push', 'origin', 'main']]:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env, check=True)
