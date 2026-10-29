from pathlib import Path
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WORK = ROOT / '.claude/worktrees/wf_2d4b76c0-7a4-30'
CACHE = ROOT / '.cache/p7-claude-provider/continuation-20261029'

def git(*args: str, cwd: Path = WORK) -> str:
    return subprocess.check_output(['git', *args], cwd=cwd, encoding='utf-8').strip()

assert git('rev-parse', 'HEAD').startswith('90979c0eb')
assert not git('status', '--porcelain')
result_path = CACHE / 'foundation-gate-result.json'
result = json.loads(result_path.read_text(encoding='utf-8'))
assert result['exit'] == 3 and result['summary']['verdict'] == 'INFRA'
assert result['qualified'] is False and result['after'] == []
assert len(result['summary']['findings']) == 2
receipt_hash = hashlib.sha256(result_path.read_bytes()).hexdigest()

now = ('- **Phase 7 owner change (user, 2026-10-29): ROOT Codex 01a187fc-7bd0-75a0-b2c4-d07af93e2528 / win-naji owns Phase 7 through verified merge, required router deploy and formal acceptance.** '
       'Claude owns P5; Kimi P6. Existing PR46 reviewed7c1629f52 + main45829001e + PR42aa4a0dd06 + exact PR36 fixture497b58d6d ordinary-integrated; all664 retained product/brain-test/fixture blobs held, added doc test exactPR42. '
       'Effective scope brain AMENDMENT6/currentLinux/SI/FV/precedence hashes in continuation-20261029/claim.json; P8 payload preserved, no takeover. Integrated source review cf392a11f CLOSED0/d09832f4; native architecture/doc1303PASS/raw40821191 and only2 affected CLK/ENC scans on497bPASS/raw1d578d43 remain qualified; retained history48A/B input-audit d5f274a4, no replay. '
       '2026-10-30 first full gate P7-FOUNDATION-497b TERMINATED INFRA/NOT_READY: A and B each exceeded7200s and were killed, CLIexit3/7205.69s; no terminal pytest report or qualified A/B pass count. Frozen497b/1631files/ZIPd7a0ce25 + imageb04f0459 identity held before/after; summary headunknown independently bound via Git archive comment/all1631 blob IDs. '
       'Tools alone exit0 (Ruff/format1193/mypy1167/imports/locks/raw972e298a). Original gate/logs retained foundation-gate-result.json SHA256' + receipt_hash + '. '
       'Earlier120s stack dumps (risk replay, then nested scaffold property seed runs) are diagnostics, not terminal failures; actual final A log reached94%, sole runtime cause UNPROVEN. NEXT diagnose exact timeout/seed replay without lowering properties/examples/seeds or increasing gate limits; claim any shared harness source before edit, preserve linux_gate.py ownership Claude/PR50. '
       'Current docs/evidence/phase-7/report.md OPEN; no foundation merge or wholephase acceptance. Existing router Claude2.1.292 vendor byte pin24caa9e6/250798072 verified read-only, no runtime/custody acceptance. P6 runner/attestd/helper/B10, PR31 B7/B8/B9, L12/B11 portal, targetUID/container/S01-S26/B12/runtime/release/formal acceptance remain OPEN. PR36/R12 coordination delivered Kimi22:58; preserve PR41 GuardFacts hunk, no concurrent P5/P6 edits.')
row = ('| Phase 7 Claude provider continuation | ROOT Codex 01a187fc-7bd0-75a0-b2c4-d07af93e2528 / win-naji; user2026-10-29 | ACTIVE / NOT_READY; full P7 OPEN. Existing PR46 integration497b58d6d contains reviewed7c1629f52/main45829001e/PR42aa4a0dd06/exactPR36. Source reviewCLOSED0/d09832f4; native1303PASS + only2affected scansPASS with source/archive held; retained history48A/B separately input-qualified. First authoritative full gate P7-FOUNDATION-497b on497b/1631files/ZIPd7a0ce25 ended INFRA CLI3: both A/B killed at7200s, no terminal pytest report/count acceptance. Tools aloneGREEN/raw972e298a; original timeout and diagnostics preserved in continuation-20261029/foundation-gate-result.json. FinalA log94%; sampled nested seed/risk stacks do not establish sole cause. NEXT root-cause diagnosis; claim shared harness before changes, retain seeds1/2 and examples/limits. No merge/deploy readiness. Effective P7-only brainAMENDMENT6/currentLinux/SI/FV hashes claim.json; P8 source held. KimiP6 runner/attestd/helper/B10 and ClaudeP5/router linux_gate.py remain separate owners. Runtime/core-cycle/portal/targetUID/B12/fullgate/integratedreview/verifiedmerge/release/router/formalexit mandatory and OPEN. |')
arabic = ('- السابعة: المصدر المراجع وتوثيقPR42 وإصلاح شاهدPR36 محفوظة بدمجات عادية. المراجعة المتكاملة بلا ملاحظات، ونجح١٣٠٣اختبارًا ثم فحصا المسح المتأثران بأدلة مصدر ثابتة؛ لم تُعد الفحوص الناجحة. البوابة الشاملة P7-FOUNDATION-497b انتهت غير مكتملة: أُوقفت ساقاA/B بعد مهلة٧٢٠٠ثانية، ولا عدد نجاح نهائي معتمد لهما؛ الأدوات وحدها ناجحة. حُفظت المهلة والسجلات، والتحقيق في بطء اختبارات المخاطر وإعادة اختبارات البذور جارٍ قبل أي إصلاح أو تشغيل جديد. السبب الكامل غير محسوم. قبول الأساس والسابعة الكاملة والدمج والنشر مفتوحة؛ تبعيات٦ والعقول والواجهة والراوتر باقية بأسمائها فيالتقرير.')

def update_handoff(path: Path, *, pointer: str = '') -> None:
    before = path.read_text(encoding='utf-8')
    lines = before.splitlines()
    replacements = {
        '- **Phase 7 owner change': now + pointer,
        '| Phase 7 Claude provider continuation |': row,
        '- السابعة:': arabic,
    }
    for prefix, value in replacements.items():
        indexes = [i for i, line in enumerate(lines) if line.startswith(prefix)]
        assert len(indexes) == 1, (path, prefix, indexes)
        lines[indexes[0]] = value
    for i, line in enumerate(lines):
        if line.startswith('## Now (single current state;'):
            lines[i] = '## Now (single current state; 2026-10-30; exact owners on work board)'
    assert path.read_text(encoding='utf-8') == before
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8')

update_handoff(WORK / 'docs/HANDOFF.md')
report = WORK / 'docs/evidence/phase-7/report.md'
text = report.read_text(encoding='utf-8')
start = text.index('- First combined authoritative foundation gate:')
end = text.index('\nEvidence directory', start)
text = text[:start] + '''- First combined authoritative foundation gate: **INFRA / NOT_READY**, label
  `P7-FOUNDATION-497b`, frozen `497b58d6d96d0325784f201ed547af3b877543bb`,
  1631 files, ZIP SHA256 `d7a0ce2546acbc3a8bb94473c643ac9f8d1404d4fb83218aee62ec1df87a7318`.
  Both whole pytest legs exceeded the unchanged 7200-second limit and were killed;
  native CLI exit3 after 7205.69 seconds. There is no completed pytest report or
  qualified A/B passing-test count. This is not whole-gate acceptance or merge readiness.
  Tools alone completed exit0 (Ruff, format1193, mypy1167, import contracts and locks).
  All frozen source/archive/image identities held before and after. The exported runner's
  unknown Git head is independently bound by the ZIP commit comment and every Git blob
  (`git-archive-source-binding.json`), without fabricated Git metadata.
  Original timeout summary/logs remain in `foundation-gate-result.json` and its run folder.
  Sampled 120-second stack dumps in risk replay and nested property seed runs are retained
  diagnostics; final A output reached 94%, so those samples do not prove the sole cause.
  NEXT: diagnose the actual runtime and nested replay selection before any new gate;
  keep every required property, both fixed seeds, example budgets and gate limits.
''' + text[end:]
report.write_text(text, encoding='utf-8')
body_path = CACHE / 'pr46-body.md'
body = body_path.read_text(encoding='utf-8')
old = 'The first authoritative combined foundation gate is INFLIGHT:'
assert old in body
body = body.replace(old, 'The first authoritative combined foundation gate ended INFRA / NOT_READY:')
body = body.replace('Merge readiness is not asserted before its actual result.',
                    'Both A/B legs exceeded the unchanged7200s limit and were killed (CLI3,7205.69s); no terminal pytest report or qualified passing count. Tools alone passed. All frozen source/ZIP/image identities held. Original logs/results are preserved; root cause diagnosis is in progress and no merge readiness is asserted.')
body_path.write_text(body, encoding='utf-8')
print(json.dumps({'failure_recorded': True, 'receipt_sha256': receipt_hash, 'files': ['docs/HANDOFF.md', 'docs/evidence/phase-7/report.md']}, ensure_ascii=True))
