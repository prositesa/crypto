from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair/r2'
raw_result = (B / 'DIAG-P6-POSTSERVE-C4-ARM-A/ROOT_ACTUAL_RESULT.json').read_bytes()
assert hashlib.sha256(raw_result).hexdigest() == 'a8c82cf91ebb0a56f51e3d3f15ef2ca8d3f1f1dcd1f57afcf7e565b067390d9f'
result = json.loads(raw_result)
assert result['outcomes'] == {'passed': 6} and result['router']['removed'] is True and result['pack']['files'] == 2512
failure = B / 'ARCHIVE_NATIVE_R1_FAILURE.txt'
assert not failure.exists()
failure.write_text('R1 archive-only failure: KeyError removed at line32. It incorrectly required raw router-result.json router.removed. No test rerun or result promotion. Current source linux_gate._router_run and router_pytest host enrichment read; raw router-result reports inner completion/run basename, host summary supplies verified cleanup/host/absolute run. R2 checks actual summary removed=True, raw/summary same run basename, stale/swept and allsteps exact; original6PASS/native complete held. Original R1 helper retained ARCHIVE_NATIVE_R1.py.\n', encoding='utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
hf = R / 'docs/HANDOFF.md'
raw = hf.read_bytes()
lines = raw.decode('utf-8').replace('\r\n', '\n').splitlines(keepends=True)
hits = [i for i, line in enumerate(lines) if line.startswith('ANSWER ') and 'ActualboundedlocalA TERMINAL onfixedsources' in line]
assert len(hits) == 1
lines[hits[0]] = f'ANSWER {stamp} TO ROOT: P6c4 actualFIRSTnative6PASS0deselected/13.6s/aarch64Py3.14.8/completeTRUE/removedTRUE/CLEAN/all2512RAWheld, pack/extract2512/skipped0/refusedempty, reporta8c82cf9; local6PASSdeeb1d05 held. Original6a24wholeA/B each7386P3F1skip remainhistoricalRED; diagnostics notwholequalification. RootRELEASES currentc4 BUILDONLY sameoriginal6functionsASTexactdriver067cdc03/newownfrozenrun-si9b-image-c4cfe124/uniqueoutputs+record, fullRAWbeforeafter/reviewed606layer/4lockedwheels; no emulated product/test/import, no transport/routeract. Actualtar/newSHA/R8/context/correctedS1census/table/KIT/nativeRootroles/wholetrain/review/verifiedmerge/deploy/full6OPEN. ArchiverR1 KeyError preserved/ARCHIVE_NATIVE_R1.py+failure: incorrectlyborrowedrawremovedschema; source-readR2joinsactualhostsummarycleanup toinnercomplete/run/steps, all6testsheld/no rerun. QUALITY51721P1F actualwrongNEWtestoracle (closedPASS intentionallyinvalidatesbeforehostiledisplacement withENDEDoldinvocation); SAMEUIDowner approvedTEST-only repair genuineclosed+aborted/pendingzero/nocopy/freshpassrestore+financeunchanged, product/CAS/21passpayloadsheld. NoPAPER/nativequalitydispatchuntilqualified. E11S9 active SAMElease; full5/6OPEN/noClaudeinboxpoll/no useract.\n'
hits = [i for i, line in enumerate(lines) if line.startswith('| P6 SI9 authenticated initialization and recovery |')]
assert len(hits) == 1
lines[hits[0]] = '| P6 SI9 authenticated initialization and recovery | Root01a187fc / win-naji | c4 defaultPG0 +boundedlocal6PASS/deeb +native6PASS/a8c82cf9/CLEAN/all2512RAWheld/removedTRUE. Root currentBUILDONLY067cdc03 released ownfrozenW, actualresult pending. CurrentS1census/table/KIT/nativeRootroles/lifecycle/finalwholetrain/review/merge/release/full6OPEN; originalwholeRED retained. |\n'
hits = [i for i, line in enumerate(lines) if line.startswith('- نجحت اختبارات تصحيح المرحلة٦ الستة على Linux التطوير')]
assert len(hits) == 1
lines[hits[0]] = '- نجحت اختبارات تصحيح المرحلة٦ الستة على Linux التطوير وعلى معمارية الراوتر، واكتمل تنظيف الفحص. يبدأ بناء الصورة الحالية؛ التحقق من الصورة والربط الفعلي والتشغيل والنشر والقبول ما زالت باقية، والفحص الشامل السابق محفوظ بإخفاقاته.\n'
assert hf.read_bytes() == raw
hf.write_text(''.join(lines), encoding='utf-8', newline='\n')
for path, text in [(R / 'AGENTS.md', '\n- Native receipt consumers must join the actual inner report to the host summary before interpreting cleanup: inner complete/run/steps are not host cleanup facts. Check actual host removed and matching run basename/steps; never assume the raw report shares the enriched summary schema.\n'), (R / 'docs/spec/mistakes-ledger.md', '\n### 2026-11-10 Root: raw native report versus host cleanup summary\n\nAn archive-only helper required `router.removed` in raw `router-result.json`, borrowing the host-enriched summary schema, and stopped with KeyError before archiving. The native six-case run itself passed and was not repeated. Preserved R1 helper/failure under current P6 postserve r2. After reading actual linux_gate source and both reports, R2 requires host-summary removed=True, actual matching run basename/stale/swept, allsteps equality and inner complete=True; raw cleanup is never invented. Automated assertions now enforce the join.\n')]:
    current = path.read_text(encoding='utf-8')
    assert text not in current
    path.write_text(current.rstrip() + '\n' + text, encoding='utf-8', newline='\n')
for args in [['diff', '--check'], ['add', '--', 'docs/HANDOFF.md', 'AGENTS.md', 'docs/spec/mistakes-ledger.md'], ['commit', '-m', 'Record native SI9 repair checks and release current source image build'], ['push', 'origin', 'main']]:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=dict(os.environ, GIT_OPTIONAL_LOCKS='0'), check=True)
