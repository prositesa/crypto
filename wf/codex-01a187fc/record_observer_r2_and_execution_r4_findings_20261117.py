from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/wf_716d3a0b-6d1-1'
TA = R / '.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
sha = lambda raw: hashlib.sha256(raw).hexdigest()
xp = lambda p: Path(str(p) if str(p).startswith('\\\\?\\') else '\\\\?\\' + str(p))

def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, env=env)

assert git('rev-parse', 'HEAD').decode().strip() == '8351ca1457e8bad975bb6c55fc081b0c7d88aad1'
aliases = []
for record in git('ls-files', '-s', '-z').split(b'\0'):
    if not record:
        continue
    fields, name = record.split(b'\t', 1)
    assert fields.split()[2] == b'0'
    if fields.split()[1] == b'007735c8c2f6a76bc7e5788597dbf8b32228b47f':
        aliases.append(name.decode('utf-8'))
assert aliases == ['deploy/router/bootstrap.toml']

job = json.loads((R / '.cache/p5-candle-raise-branch-observer-r2-type/JOB.json').read_bytes())
observer = Path(job['shadows']['tests/unit/ctl/test_stage_a_wiring.py']['original_delivery_path']).parents[4]
assert observer.name == 'branch-observer-r2-v1'
E = observer.parent
C = next(p for p in E.parents if p.name == 'clock-publication-remedy-v1')
G = C / 'genuine-quote-statistics-producer-r14-v1/default-native-primary-market-execution-a-v1'
refs = {
    'observer_r2_actual_type_RED4': (R / '.cache/p5-candle-raise-branch-observer-r2-type/RESULT.json', 'f0be0febee7ccd13b172eeb16db8da426558aabfec373d4460f0bec04cedfa4e'),
    'observer_independent_source': (observer / 'independent-source-review-v1/RESULT.json', 'd4772cf6cfbbffcfb9178e4ada20e21c7dd687ec2d8900d9f7df3095338f12d7'),
    'observer_effectiveness_limit': (observer / 'independent-source-review-v1/EFFECTIVENESS_ADDENDUM.json', '6f9d5192b4e71e6954bd2f36f6e0de7da3235d1bbdd32825359326c67ca159d0'),
    'execution_r4_freeze': (G / 'final-r4/SOURCE_FREEZE.json', 'ee164e6513fbc2df0d05c3487ba3a9dfd65dc250d08a8ee864993f1e83c5ea6e'),
    'execution_r4_independent_OPEN1': (G / 'independent-module-service-type-r4-review/RESULT.json', '81c02da927950b02f28dbe8c8f3a6d2826c3a5ebaa351f89378b2344a06a4477'),
    'execution_r4_test_independent_CLOSED0': (G / 'independent-test-typing-review-r4-v1/INDEPENDENT_TEST_TYPING_REVIEW.json', 'bde6c2e6d7febf2dfd916821660cb82288e0437ace0b220c8746aabe3079083f'),
}
verified = {}
for key, (path, expected) in refs.items():
    raw = xp(path).read_bytes()
    assert sha(raw) == expected, key
    verified[key] = {'path': str(path), 'sha256': expected}
red = json.loads(xp(refs['observer_r2_actual_type_RED4'][0]).read_bytes())
assert red['status'] == 'RED' and red['process_exit'] == 1 and red['all_static2112_long_short_tools_metadata_identity']

at = datetime.now(timezone.utc).isoformat()
checkpoint = TA / 'OBSERVER_R2_TYPES_AND_EXECUTION_R4_REVIEW_20261117.json'
payload = {
    'at': at, 'owner': 'RootCodex01a1d35d / win-naji / PR181',
    'verified': verified,
    'actual_observer_result': 'RED4: original configured Python3.13 typeshed has no Python3.14 BRANCH_LEFT/RIGHT attributes; all2112, long/short shadow, tools and Git metadata held. No Linux diagnostic launched.',
    'observer_effectiveness': 'Four original history jobs continue within the same original await. First raise has no branch; later same-Code raises may expose a branch. No guaranteed first-occurrence trace or guard acceptance.',
    'execution_review': 'R4 source-only OPEN1: new _execution_market_present is called before constructor but omitted from existing quote/full helper census. Author must bind it through the same original defining-function custody; R4/actual102 failures retained.',
    'next': 'Same owners repair observer finite native-int event lookup and Service helper census; independent repair review then only failed scopes. User three-container batch remains reserved and actual native execution not yet confirmed.',
    'publication': 'W-only documentation commit; canonical main/origin publication hold remains for active PG203. No normal sync during hold.',
    'phase5': 'OPEN', 'phase6': 'OPEN', 'later_phases': 'PAUSED',
}
with checkpoint.open('xb') as f:
    f.write(json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2).encode('utf-8'))
receipt = sha(checkpoint.read_bytes())

p = W / 'docs/HANDOFF.md'
before = p.read_bytes()
lines = before.decode('utf-8').splitlines()
matches = [i for i, line in enumerate(lines) if line.startswith('ANSWER ') and 'Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji.' in line]
assert len(matches) == 1
lines[matches[0]] = (
    f'ANSWER {at} TO ROOT / CODEX-P6 / CLAUDE: Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji. '
    'CURRENT USER PRIORITY: full protected startup -> one actual native PAPER ENTRY -> durable save -> physical close -> restart -> correct recovery FIRST, including first qualified heavy router turn. Phase6 serves actual prerequisites; phases7-20 PAUSED, actual7/8/9 idle and saved; resume only after full5/6 closure. '
    'Three test containers .3/.4/.5 actually reachable: P6 baselines confirm root/aarch64/16CPU/Python3.14.8, isolated data/mount namespaces, ancestor cgroup caps6/4/4GiB, OOM0 and exact warm cache de24. Same physical NVMe is expected. Original845 three-small-job driver launched preparation after independent repair review; actual native test execution/overlap NOT YET CONFIRMED. No product.2 tests or RouterOS changes. '
    'MERGE PRIORITY 203 -> 206 selector ->173 ->188 ->181. Public203 source0a full host authoritative gate actually GREEN: each A/B56708PASS+1 approvedskip+1 unchanged defaultprobe deselected, tools held; independent terminal c88b0f/current-main input2d884 retained. Current PR203 carrier3e84ab52 is normal two-parent merge of89c25+main534302 with only retained current docs beyond source0a. Private safe PG203 still RUNNING; canonical main/origin hold remains. No test replay or ready/merged claim. '
    'PR206 triple selector current carrier3643db71/HF only, exact source8581406c/bbeffa source3 gate+test_linux_gate+routertest; independent713731c2 closed-source, claim2d1fc4 and required-rule6f84c5 retained. ONE-FINAL-TRAIN component admission requires current safePG/allaffected7 x86/native A+B/IR/identity/verified dependency+merge; baseline203+focused206 is never206wholeGREEN. Three small probes are capacity evidence only. '
    'CURRENT PRODUCT SOURCE a76262a0/treef2db; later W commits docs only. FactoryR16 currentServiceb197, value-equality test e93 and same-Hub fixturef1bc; static2112 map761406. Actual source878 failed16=9P1F6UNRUN/CLEANfa4ce; currenta762 failed7=0P1F6UNRUN/CLEAN beforeHub-ready at Source.context4241 PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED. Candle633 actual68=14P54F/CLEAN779a, all54 history setup ValueError/pages0; exact eighteen-arm predicate still UNKNOWN. Original failures retained and scoped passes not upgraded after dependency changes. '
    f'CURRENT FINITE REPAIRS receipt{receipt}: observer R2 bfb73/source69c71 sourceIRd477 with effectiveness6f9d: first raise branchNone, later sameCode only; strictONE type RED4 f0be0feb/all2112+tools+Git held because configured3.13 stubs lack real3.14 BRANCH_LEFT/RIGHT. Physicalfd2 unchanged; owner postcommit_controls repairs finite typed native-event lookup, then failedONE types and ONE original healthy Linux diagnostic, no54/68 replay until actual Source cause fixed. '
    'DEFAULT EXECUTION A4: priorR3b0c1 sourceIRb12ad cumulative closed, actual strict4RED102521cd (exec61/Service10/newtest31; oldtestclean) preserved. Current R4ee164 cache executione2d033f0/Servicec4a63db7/newtest58848779/heldold4a81,40cases retained; independent module+Service81c02da9 OPEN1: _execution_market_present omitted from existing quote/full helper census, donor could run before constructor. Sameowner maintenance_recovery corrects existing Fn7 custody inR5 with actual cold Service.start donor control; independent R4test-delta bde6c2e6 CLOSED0, all40cases/old172asserts held. No new Mypy/runtime/physical acceptance yet. '
    'Fullpath Bootstrap3 cache claimcc587cc5 holds exact currentb84/teste4be plus new fullpath test; actual same ServiceOps/start_execution/submit/evaluate/settings/original preview.risk and constructor birth relation required; noApp/newRoot/SQLite0. Canonical hold prevents normal sync; claim8351 already branch-published, implementation notyetstarted. AdminC41621 remains unclaimed/lazy-original-child reads with bounded observer and retained physical debt. P6 Core19 proposal218f/context65b8 remains cache-only, Bootstrap custody returned; literal composition only if prerequisite, no newP5CoreSchemaRoot. '
    'HYG physicalpartial2 1307/36f0, old unit101bd18/typefc2/sourceIR0e45; cache6checkpoint6848 incl actualchild fixture DATA2a345/licenseb0e2/sourcesb614. Actual82+mutable5 remain RED/closed0. Parent annotation dependency reduction R3 5abd is readonly/unclaimed; preserve operationaltypes and acknowledge private introspection differences before implementation. '
    'All17 exits/paired Source4 MARKET/physical retirement/union19/defaultC/current authoritative Linux+ARM gates/integrated review/verified main merges/release/deploy/sharedmemory remain OPEN. No first accepted PAPER or fullphase closure. NEXT fix current two bounded source/type blockers, qualify ONE healthy Source diagnostic, implement actual Bootstrap path, finish203/206 verified merges and measured concurrency; fullpath5 gets first heavy native. Sync snapshots/cache mirror unconfirmed, live watch lock never overridden, canonical hold honored.'
)
rows = {
    '| Phase 5 full closure |': '| Phase 5 full closure | RootCodex01a1d35d / win-naji; PR181 | OPEN. Full startup/PAPER/durable/restart/recovery FIRST. Currenta762 startup Source4241 RED; Candle14P54F; execution R4 IR81c02 OPEN1, prior102 retained. Observer type RED4 f0be0feb; repair sameowners. PR203 gateGREEN/PGactive then206 priority. All17exits/HYG82+5/defaultC/finalgates/review/verifiedmerges/release OPEN. |',
    '| P5 default native primary and MARKET execution |': '| P5 default native primary and MARKET execution | RootCodex01a1d35d / maintenance_recovery / win-naji; PR181 | R4 cacheee164/e2d033f0/c4a63db7/58848779/held4a81; original40cases. Independent module+Service81c02da9 OPEN1: new market-presence helper absent same Fn7 custody. Repair R5 plus actual cold-start control before failed3 types; prior102521cd preserved. Independent R4test reviewbde6c2e6 CLOSED0. No runtime/physical/defaultB/C acceptance. |',
    '| P5 original candle observation producer |': '| P5 original candle observation producer | RootCodex01a1d35d / postcommit_controls / win-naji; PR181 | Physicalfd2/Source5 unchanged; actual68=14P54F/CLEAN779a and currentstartup Source4241 before Hub. Cache R2bfb73/69c71 sourceIRd477/effectiveness6f9d, actualstrictONE RED4 f0be0feb (3.13stubs lack3.14 branch names), all2112/tool/Git held. Fix finite native-event lookup, failedONEtypes then ONE conditional subsequent-occurrence Linux probe; no guard weakening/54replay. |',
    '| P56 standalone router target selector |': '| P56 standalone router target selector | Rootreview/verifiedmerge; Claude854 source/P6qualification / win-naji; PR206 | Currentcarrier3643db71 HF-only/source858/bbe source3, IR7137. Three physical baselines root/aarch64/16/Py3.14.8/caps6+4+4GiB/data+namespace isolated/warmde24. Original845 smallbatch driver preparing afterIR; actual native overlap still UNCONFIRMED. Required6f84: safePG+allaffected7 x86/nativeA/B+dependency203+IR+verifiedmerge, no intermediatewholegate. |',
}
for prefix, replacement in rows.items():
    found = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(found) == 1, prefix
    lines[found[0]] = replacement
h = lines.index('## ملخص للمستخدم (Arabic summary for the user)')
summary = '- الحاويات الثلاث متصلة وعزلها وحدود ذاكرتها مثبتة؛ تجهيز دفعة الاختبارات المتزامنة بدأ، ولم يثبت بدء الاختبارات نفسها بعد. فحص متطلب الدمج٢٠٣ الشامل نجح، وفحصه السابق للدمج مستمر. إصلاحان محدودان محفوظان: تعريف أحداث Python في التشخيص، وربط مساعد جديد بقائمة تحقق خدمة PAPER. المرحلة٥ مفتوحة والطريق الكامل أولويتها.'
for i in range(h + 1, min(h + 10, len(lines))):
    if lines[i].startswith('- أُوقفت محادثات٧ و٨ و٩'):
        lines[i] = summary
        break
else:
    lines.insert(h + 2, summary)
assert p.read_bytes() == before
p.write_bytes(('\n'.join(lines).rstrip() + '\n').encode('utf-8'))

p = W / 'docs/evidence/phase-5/report.md'
before = p.read_bytes()
lines = before.decode('utf-8').splitlines()
matches = [i for i, line in enumerate(lines) if line.startswith('Current checkpoint')]
assert len(matches) == 1
lines[matches[0]] = f'Current checkpoint ({at}): Phase5 OPEN. Full protected default startup/oneactualPAPER/durable/restart/recovery FIRST. Sourcea762 actual Source4241 startupRED; Candle63314P54F and prior source8789P1F preserved. Current repairs receipt{receipt}: observerR2 strictONE RED4 f0be0feb real3.14event names absent configured3.13stub; identity2112 held; no runtime. A4R4ee164 independentIR81c02 OPEN1 missing originalhelpercustody; original102 retained, sameauthorR5 repair then failed3type. Three containers baseline isolated/caps6+4+4GiB/warm; batchpreparation launched but nativeconcurrency unconfirmed. PR203 actualfullHOSTGREEN/no replay, safePGactive/mainhold; then206 currentPG/affectedA+B/IR/nativequalification/verifiedmerge. 7-20PAUSED; all17exits/actualfullpath/HYG82+5/defaultC/finalgates/review/merges/release stillOPEN.'
assert p.read_bytes() == before
p.write_bytes(('\n'.join(lines).rstrip() + '\n').encode('utf-8'))

owned = ['docs/HANDOFF.md', 'docs/evidence/phase-5/report.md']
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'diff', '--check', '--', *owned], cwd=W, env=env, check=True)
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '--only', '-m', 'docs: record bounded PAPER review and observer type failures', '--', *owned], cwd=W, env=env, check=True)
head = git('rev-parse', 'HEAD').decode().strip()
with (TA / 'ACTIONS_01A1D35D.jsonl').open('a', encoding='utf-8') as f:
    f.write(json.dumps({'at': at, 'action': 'record_current_observer_RED4_and_execution_IR_OPEN1_three_container_prelaunch', 'receipt': receipt, 'source': head, 'canonical_publication_hold': True, 'phase5': 'OPEN'}) + '\n')
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', 'HEAD:refs/heads/claude/p5-primary-receiver'], cwd=W, env=env, check=True)
remote = git('ls-remote', 'origin', 'refs/heads/claude/p5-primary-receiver').decode().split()[0]
assert remote == head
print(json.dumps({'head': head, 'receipt': receipt, 'remote_verified': True, 'canonical_unchanged': True}), flush=True)
