from pathlib import Path
import hashlib
import json
import subprocess
import sys

root = Path('C:/Users/NSDAA/CRYPTO')
cache = root / '.cache/continuation-20261024'
h4 = cache / 'h4-execution'
raw = (h4 / 'acceptance/first302.json').read_bytes()
assert hashlib.sha256(raw).hexdigest() == sys.argv[1]
accepted = json.loads(raw)
assert accepted['total_accepted'] == accepted['unique_complete_target_edits'] == 302
assert not accepted['H4_full_acceptance'] and not accepted['phase_acceptance']
small_peer = json.loads((h4 / 'packs/small-contracts-cef/handoff-runtime-review.json').read_bytes())
assert small_peer['status'].startswith('CLOSED') and small_peer.get('issues', []) == []
for label in ['OWN20-0431127', 'R10-0431127', 'R9-0431127', 'REMAINING-0431127', 'R9-041-BOUNDARY', 'SMALL-CONTRACTS-CEF']:
    assert (h4 / 'launchers' / (label + '-result.json')).exists()
for name, pin in {
    'catalogue.json': 'aeefb8de5c460037a63f3c58c24d531b49e1aa5d2ece7caace46415fa001b21e',
    'review.json': '07e42c98dcb35e9e66c007a77a94e376cc4a0a01e31089e02b58e8d6657301e1',
    'pack-finalization.json': 'b3460a43caa7e5ae7812dd95b675ec03ec6f12b0f649e5dcb348905a42df100d',
}.items():
    assert hashlib.sha256((h4 / 'packs/r11-reviewed/extension-v3' / name).read_bytes()).hexdigest() == pin

block = '''
- 2026-10-24, Codex01a16a93 / win-naji: H4 FIRST302 BOUNDED CAUSAL KILLS ACCEPTED.
  All six native jobs are TERMINAL; none of their previous running checkpoints is current.
  Exact acceptance/first302.json extends immutable first76 and first299 without overwriting
  their history:20 genuinely new OWN,56 R10,130 R9,94 unique remaining and2 original R11 C3.
  All302 IDs and complete changed-target hashes are distinct; aliases add zero extra credit.
  R9 exec66056 EXIT0:129 actual named AssertionError kills,80 green baseline groups,
  145 executions/132 distinct baseline cases,210 fresh processes; independent1ce0004c CLOSED.
  Original041 genuinely passed15 cases and remains raw SURVIVED0; its separate CEF witness
  now proves exact same mutant at equality: pristine3PASS,mutant2PASS+1callAssertionError,
  restored3PASS,3 distinct new cases/9 executions. Exec90864/PID12428 EXIT0, peerdbd2009a CLOSED,
  raw launcherfb948921. Prior129 original bodies and production pins unchanged, never rerun.
  Added test only on PR9 commitcef0f2a9; old18664-byte prefix/39 function ASTs retained.
  R9 ten original equivalents remain0.071/076 proof4480e0f5 is accepted only on supported
  native builder/caller same-uses lineage; arbitrary inconsistent manual DTOs are outside
  that proof. No invented ZeroDivisionError kill or broad type-only equivalence claim.
  Remaining exec44180/PID19548 TERMINAL launcherEXIT3 (hostEXIT0):93 genuine causal candidates,
  68 GREEN groups/360 baseline executions,1257 exact source/private restores; peer2243c6ea.
  Old COLLECT-VENUES mixed call CollectorUnavailable+AssertionError stays INFRA0credit.
  Its valid two-venue original second test separately fails the exact refusal-reason assertion;
  no source/test rewrite or uncaught-exception policy widening. All12 report/payload aliases'
  original named oracles actually fail; aliases0extra credit. Four CTX Inexact rows BLOCKED.
  SMALL-CONTRACTS-CEF exec20987/PID36648 TERMINAL EXIT0: that single collector assertion plus
  original C3-M1/M22 give3 causal kills with fresh valid baselines and restored green rechecks.
  C3 explicit pytest.fail uses exact native pytest.fail.Exception; ValueError/IndexError/Inexact
  remain excluded. M1 both selected tests fail in valid positive _bound calls; its previous-root
  forgery branch is not the failing oracle, and pytrace=False does not expose the sequential
  loop index. Do not invent an exact iteration or mutant negative-control reachability.
  M22 final valid SBOX commit fails after its forged-CIJ negative completes; collector remains
  safely REJECTED with an extra CALC_FAILURE reason. SourceCEF/1257 and full private inventory
  restored, no product/profile/limit edit.
  Cache harness-v2 peer ef14190b reviews only exact pytest.fail identity and opt-in restored
  recheck. Source-tested unchanged paths reuse prior v1 validation; old campaigns not replayed.
  Own20/R10 prior accepted76, focused residual234, H3/PR11 property evidence retain their
  original bounded scopes; old full180 gate stays RED. No phase acceptance is inferred.

  NEXT continue only unexecuted obligations: R0-R8 original206 (174 eligible/32 review holds),
  R11 original468 less2 now accepted plus41 historical exclusions0; frozen extension-v2 has
  37 eligible unexecuted. New25 C4 source-only review FROZEN in extension-v3 (catalogueaeefb8de,
  review07e42c98):20 additional eligible,5 BLOCKED (stale selectors or semantic ValueError/
  AttributeError); totals57 eligible unexecuted,401 original rows still unreviewed. This is
  author static eligibility, not root native acceptance. Inspect its exact25 delta and
  obligations/current-inventory.json before launching another pack. Distinct earlier KR1
  first-table authority remains UNKNOWN if no original table supports that historical wording;
  current author CASES20 and independent20 describe the same16K1+4CTX universe, not40mutants.
  Neither static READY nor historical468 is fresh H4 acceptance.
  H4 full obligation table/remaining native reapplications/gate, final V twice on same tree,
  ARM/thorough/scope, SI1 adoption, three production facts and user public commands remain OPEN.
  PR4..12 stay open/unmerged; user merges main. Canonical checkout/shared Claude memory stay
  the same; no new provider memory, no router deploy. Exact closed source/log/review pins live
  in the acceptance receipt and retained cache, not in transcripts.
'''
arabic = '- 2026-10-24، الحالي المرحلة4 وتوسعات المنصات؛ المراحل1-3 منجزة حسب الخطة.اعتمدت أدلة302تحويرًا مختلفًا دون تضخيم المكرر، وأُغلقت كل عمليات الفحص المذكورة.تُحفظ النجاحات ولا تُعاد إلا لتغيّر محدد أو بوابة قبول لازمة.بقيةH4والقبول النهائي مفتوحان؛ لا موعد أو نسبة مكتملة مختلقة.\n'
message = h4 / 'current-closed-message.txt'
message.write_text('docs: record 302 distinct causal H4 kills and exact remaining work\n', encoding='utf-8')
checkpoints = []
for tree, branch in [(root, 'claude/project-status-remaining-dd262f'), (root / '.claude/worktrees/codex-phase4-integration', 'codex/phase4-integration')]:
    def git(*args):
        return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=tree, text=True).strip()
    assert git('branch', '--show-current') == branch and not git('status', '--porcelain=v1')
    path = tree / 'docs/HANDOFF.md'
    text = path.read_text(encoding='utf-8')
    assert 'H4 FIRST302 BOUNDED CAUSAL KILLS ACCEPTED' not in text
    marker = next(line for line in text.splitlines() if line.startswith('## Now (')) + '\n'
    text = text.replace(marker, marker + block, 1)
    heading = '## ملخص للمستخدم (Arabic summary for the user)\n'
    text = text.replace(heading, heading + '\n' + arabic, 1)
    old = next(line for line in text.splitlines() if line.startswith('| P4 H4 final mutation campaign |'))
    text = text.replace(old, '| P4 H4 final mutation campaign | win-naji; Codex01a16a93 ROOT / handoff_audit / kr4_review / mv14c_review; PR9 | 302 distinct complete target edits causally accepted, six native jobs terminal. Old survivor/mixed INFRA retained0; alias0extra. Only unexecuted R0-R8/R11 and explicit policy/obligation debts next; full H4/V pending. |', 1)
    path.write_text(text, encoding='utf-8', newline='\n')
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', 'docs/HANDOFF.md'], cwd=tree, check=True)
    assert git('diff', '--cached', '--name-only') == 'docs/HANDOFF.md'
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-F', str(message)], cwd=tree, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', branch], cwd=tree, check=True)
    checkpoints.append({'branch': branch, 'head': git('rev-parse', 'HEAD')})

memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
text = memory.read_text(encoding='utf-8')
assert 'LATEST H4 first302 independently accepted' not in text
memory.write_text(text + '\n\n2026-10-24 LATEST H4 first302 independently accepted (all6 native jobs TERMINAL).\n20newOWN+56R10+130R9+94uniqueRemaining+2R11C3 =302 distinct IDs/full-target payloads,\nno report/payload alias credit. acceptance/first302.json is authoritative bounded table.\nR9 old04115PASS remains rawSURVIVED0; CEF sourcecef0f2a9 adds only conservative3case test,\n3PASS/2PASS1equalityAssertionError/restored3PASS, peerdbd2009a/logfb948921;129 unaffected never rerun.\n071/076 equivalence proof4480e0f5 native builder/caller same-uses only, not inconsistent manual DTOs.\nRemaining94run raw mixed COLLECT INFRA0 retained (realCollectorUnavailable+contractAssertionError);\n93actual candidates peer2243c6ea, aliases12 originaloraclesfail0extra,4CTX policy holds.\nSMALL-CONTRACTS-CEF originalCOLLECT secondassertion and2originalC3 nativepytest.fail give3kills,\nvalid fresh baselines/restored rechecks/source1257 exact, independent peer receipt in small-contracts-cef.\nHarness-v2 exact pytest.fail.Exception and opt-in restoredrecheck only; no rawexception widening.\nNo old76/129/93 or completed234/H3/properties replay. H4 full gate/obligations NOT complete.\nNEXT read obligations/current-inventory.json and frozen R11 extension-v3 aeefb8de/review07e42c98;\nnew25C4 static20eligible5blocked, total57eligibleunexecuted401originalsunreviewed. R0-R8 174unexecuted32holds.\nR11 remaining466original+41exclusions0. EarlierdistinctKR1first-table authority UNKNOWN unlessoriginalfound;\nknown authorCASES20 andindependent20 are same16K1+4CTX universe, never40distinct.\nUnknown authority/semantic-policy debts remain explicit. FinalV twice/ARM/thorough/scope,\nSI1adoption/3productionfacts/usercommands open; PR4..12 unmerged, user merges main.\nCurrent phase4+venue extensions; oldphase2/R2/5percent historical, no fabricated ETA/totalpercent.\n', encoding='utf-8', newline='\n')
roadmap = root / '.cache/ROADMAP.md'
text = roadmap.read_text(encoding='utf-8')
old = '  أداةH4 تنتظر تحققًا محدودًا بثلاث حالات بلا رصيد قبول، ثم التنفيذ المتبقي بعد مراجعة نتائجه.'
new = '  أُغلق تحقق أداةH4 المحدد ثم اعتمد302كشفًا سببيًا مختلفًا في نطاقها؛الباقي وبوابةH4 مفتوحة.'
assert text.count(old) == 1
text = text.replace(old, new, 1)
old = '- جُمعت PR11/12 في PR9 دون تغيير بصماتها.بدأH4 فعليًا:20تحويرًا جديدًا و56إعادةR10\n  كُشفت واعتمدت بمراجعتين مستقلتين في نطاقها،مع ثبات1257ملفًا واستعادة دقيقة.حزمةR9جارية؛\n  بقية القوائم والحالات غير المحسومة وبوابةH4والقبول النهائي باقية.لا تُعاد الحملات المغلقة.'
new = '- جُمعت PR11/12 في PR9 دون تغيير بصماتها.اعتمدH4 عدد302تحويرًا مختلفًا:20جديدة،\n  و56R10و130R9و94من القوائم الأخرى وحالتانR11.كُلها بأدلة فعلية واستعادة دقيقة؛\n  كل عملياتها انتهت.تبقى قوائمR0-R8وR11غير المنفذة والديون وبوابةH4والقبول النهائي.\n  لا تُعاد الحملات المغلقة ولا يُحتسب تكرار التقارير أو البصمات إنجازًا إضافيًا.'
assert text.count(old) == 1
roadmap.write_text(text.replace(old, new, 1), encoding='utf-8', newline='\n')
(h4 / 'current-closed-checkpoints.json').write_text(json.dumps(checkpoints, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'checkpoints': checkpoints, 'accepted': 302, 'H4_full_acceptance': False}), flush=True)
