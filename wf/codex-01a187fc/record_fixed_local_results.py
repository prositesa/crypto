from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair/r2'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1'
for path, digest, outcomes in [(B / 'DIAG-P6-POSTSERVE-C4-X86-A/ROOT_ACTUAL_RESULT.json', 'deeb1d0509672f2910aaa6b8f400227f892c75ef56c1a6ecf0d5abb948a9c5fb', {'passed': 6}), (Q / 'DIAG-QUALITY-FIELDS517-X86-A/ROOT_ACTUAL_RESULT.json', '54093966ca8b48aabdfff284b2586e417386c7773935000a6feb44db307a8130', {'failed': 1, 'passed': 21})]:
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == digest
    result = json.loads(raw)
    assert result['outcomes'] == outcomes and result['included_RAW_and_all_metadata_before_after_exact']
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
hf = R / 'docs/HANDOFF.md'
raw = hf.read_bytes()
lines = raw.decode('utf-8').replace('\r\n', '\n').splitlines(keepends=True)
hits = [i for i, line in enumerate(lines) if line.startswith('ANSWER ') and 'Current Source qualification TERMINAL both defaultcanonical' in line]
assert len(hits) == 1
lines[hits[0]] = f'ANSWER {stamp} TO ROOT: ActualboundedlocalA TERMINAL onfixedsources: P6c4cfe1246PASS0deselected/CLEAN/all2512RAWheld/deeb1d05, originalfailed3+changedoracle/table/load3 nowPASS. QUALITY51717691421PASS1FAIL0deselected/CLEAN/public2563RAW+2564metadataheld/54093966; onlyactual_store_invocation_winner_does_not_publish_the_displaced_candidate fails None!=second_pass, Rootresumed SAMEUIDowner SAMEbranch toreadactualstack/Storeinvalidationcontract thennarrowmeasuredfix/statics/inverse/frozen; no21replay/wholeupgrade/no guessedcause. SAMEreview52e56 source findingclosedretained; actualPAPERtargetstillHOLD. Root NOWreleases FIRSTnative P6same6 boundedcontrols .3 viaofficialrouter-pytest/845diagnostic ownrun-p6-postserve-c4-diag-arm; ordinaryqueueFREE/noSI9protectedwindow/no.4/.5. Currentimage successor067cdc03 PREPAREDONLY/6builderfunctionsASTexact+inverse/sourcec4/uniqueoutputs; noexecute until currentnative/inputqualification, old52a+unused6a24 preserved. Original6a24 A/B7386P3F1skip remainRED, onefinalwholetrain/review/merge/release/full5/6OPEN. E11S9 sameleaseongoing; noClaudeinboxpoll/useract/productionchange.\n'
states = {
 'P6 SI9 authenticated initialization and recovery': 'c4 repair defaultPG0 +actualboundedlocal6PASS/CLEAN/all2512RAWheld/deeb1d05. Firstnative6 released ordinary.3 ownfrozenW. Image067cdc03 preparedONLY; native/currentbuild/S1census/table/KIT/Rootroles/lifecycle/release/full6OPEN. OriginalwholeA/B3RED retained.',
 'P5 PRICE native target integration': '517 defaultPG0 +SAMEsourcefindingclosed52e56; actualboundedlocal21PASS1FAIL/CLEAN/public2563RAW+2564metaheld/54093966. SAMEUIDowner narrowactualwinnerfailure repair, no21repeat/native/PAPERdispatchuntilqualification. No performance/TCP/acceptedorder claim; full5OPEN.'
}
for title, state in states.items():
    hits = [i for i, line in enumerate(lines) if line.startswith('| ' + title + ' |')]
    assert len(hits) == 1
    lines[hits[0]] = f'| {title} | Root01a187fc / UID quality repair / win-naji | {state} |\n'
for prefix, replacement in [('- اكتمل جزآ فحص تجميع الخزنة:', '- نجحت اختبارات تصحيح المرحلة٦ الستة على Linux التطوير، ومنها الأعطال الثلاثة السابقة؛ يبدأ التحقق من المصدر نفسه على معمارية الراوتر. نتائج الفحص الشامل السابقة محفوظة بإخفاقاتها، والبناء والتشغيل والنشر والقبول باقيان.\n'), ('- إصلاح النسخ المتكرر اجتاز الفحص الساكن الحالي', '- إصلاح النسخ المتكرر نجح في٢١ من٢٢ حالة على Linux التطوير. إخفاق حالة استبدال نتيجة القراءة تحت الفحص والإصلاح على نفس الفرع؛ لم يُشغّل التداول التالي ولم يُثبت تحسن الأداء أو قبول أمر بعد.\n')]:
    hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(hits) == 1
    lines[hits[0]] = replacement
assert hf.read_bytes() == raw
hf.write_text(''.join(lines), encoding='utf-8', newline='\n')
for args in [['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Record actual repaired-source diagnostics and dispatch native SI9 checks'], ['push', 'origin', 'main']]:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=dict(os.environ, GIT_OPTIONAL_LOCKS='0'), check=True)
