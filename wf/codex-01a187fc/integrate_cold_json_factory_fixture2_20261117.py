from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/wf_716d3a0b-6d1-1'
TA = R / '.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113'
D = R / '.cache/p5-cold-json-factory-fixtures2-type'
H = lambda b: hashlib.sha256(b).hexdigest()
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')

def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, env=env)

def read_checked(path, expected):
    raw_path = str(path)
    raw = Path(raw_path if raw_path.startswith('\\\\?\\') else '\\\\?\\' + raw_path).read_bytes()
    assert H(raw) == expected, str(path)
    return raw

def save(path, value):
    with path.open('xb') as file:
        file.write(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2).encode('utf-8'))
    return H(path.read_bytes())

assert git('rev-parse', 'HEAD').decode().strip() == '129d96880ef7933fa842c94aa08ca667e608b0e2'
assert git('diff', '--cached', '--name-only') == b''
# Metadata-only complete census precedes ALL project source content reads.
metadata = git('ls-files', '-s', '-z')
names = []
aliases = []
count = 0
for entry in metadata.split(b'\0'):
    if not entry:
        continue
    fields, raw_name = entry.split(b'\t', 1)
    mode, oid, stage = fields.split()
    name = raw_name.decode('utf-8')
    assert stage == b'0'
    count += 1
    if oid == b'007735c8c2f6a76bc7e5788597dbf8b32228b47f':
        aliases.append(name)
    if name.endswith('.py') or name.endswith('/py.typed') or name in ('pyproject.toml', 'requirements.lock', 'requirements-dev.lock'):
        names.append(name)
assert aliases == ['deploy/router/bootstrap.toml'] and len(names) == 2112 and count == 2593

base_raw = read_checked(TA / 'source-imported-helper-home1-integration-20261117-v1/STATIC_PHYSICAL2112_AFTER.json', '006c76dc5b5f21208b2a64667890f4e056d5603406a19893aa65b322544f45c7')
base = json.loads(base_raw)['physical2112']
before = {}
for name in names:
    assert name != 'deploy/router/bootstrap.toml'
    raw = (W / name).read_bytes()
    before[name] = {'sha256': H(raw), 'bytes': len(raw)}
assert before == base
result_raw = read_checked(D / 'RESULT.json', '115d353193febc2b4f063953828a8f9ea9b10b511500b377db273e86af2548b5')
result = json.loads(result_raw)
assert result['process_exit'] == 0 and result['status'] == 'PASS'
assert result['before_sha256'] == result['after_sha256'] == 'd24bcd72699a9d9d753876e946e152461ab944002396f4077d9b1c898ee2cee3'
pair = json.loads(read_checked(D / 'FIXTURE_PAIR_FREEZE.json', '2786f529073f796d268fe4a014ae1781021501d6e56754b862cdb0ccda370da5'))
for path, digest in pair['author_artifacts'].items():
    read_checked(path, digest)
candidates = {}
for name, row in pair['files'].items():
    assert before[name]['sha256'] == row['before_sha256']
    candidates[name] = read_checked(row['original_delivery_path'], row['after_sha256'])
assert set(candidates) == {'tests/unit/ctl/test_stage_a_wiring.py', 'tests/unit/service/test_native_paper_inputs.py'}
factory_freeze = next(Path(path) for path in pair['author_artifacts'] if 'factory-declared-statistics' in path)
read_checked(factory_freeze.parent / 'independent-fixture-review-r19-v1/INDEPENDENT_FIXTURE_SOURCE_REVIEW.json', 'e2f4f60b2591f0780153fa1393eb8a10c8428f423a0f6db5da7e5a22bdf16e05')
out = TA / 'cold-json-factory-fixture2-integration-20261117-v1'
out.mkdir(exist_ok=False)
at = datetime.now(timezone.utc).isoformat()
for name, raw in candidates.items():
    (W / name).write_bytes(raw)
after = {}
for name in names:
    raw = (W / name).read_bytes()
    after[name] = {'sha256': H(raw), 'bytes': len(raw)}
assert {k: v for k, v in after.items() if k not in candidates} == {k: v for k, v in before.items() if k not in candidates}
map_sha = save(out / 'STATIC_PHYSICAL2112_AFTER.json', {'physical2112': after, 'changed_only': sorted(candidates), 'physical_integration_source_only_not_a_whole_type_or_runtime_gate': True, 'prior_map': H(base_raw), 'actual_type2': H(result_raw)})

path = W / 'docs/HANDOFF.md'
old = path.read_bytes()
lines = old.decode('utf-8').splitlines()
indices = [i for i, line in enumerate(lines) if line.startswith('ANSWER ') and 'Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji.' in line]
assert len(indices) == 1
i = indices[0]
line = lines[i]
line = 'ANSWER ' + at + line[line.index(' TO ROOT /'):]
start = line.index('CURRENT FINITE REPAIRS:')
end = line.index('DEFAULT EXECUTION A4:', start)
line = line[:start] + f'CURRENT FINITE REPAIRS: physicalSourcea07 defining-home fix passed originalhealthy1/CLEANa870; unchangedpublicguards20/full8 retained. SubsequentCandle53=52PASS1FAIL/CLEANd54e andFactory7=0PASS1FAIL6UNRUN/CLEAN1aca preserved. Temporaryobserverstdout broke original coldjsonparser; missing external24hstatisticsfixture route blockedFactory aftersameHubREADY; both are fixture/harness causes, notmarketprice/clockdrift. Now BOTH reviewed fixture repairs physicallyintegrated: StageA EXACT originalpreobserverfd2c2f9e, Factory20b620 uses ORIGINAL externalpeer helper ready_quotes=True throughactualclose/noSourceorfinancialreplacement; independentFactorye2f4 and originalStageArestorationinverse held. ActualstrictMypy2 PASS115d/all2112+shadow2+1686tools+separateRsrc704+pthd459+authors beforeafterd24b held. Newstatic2112map{map_sha}. NEXT ONLY originalfailedcold1 +Factoryfailed7/maxfail1; no52/old9replay. No runtimeacceptance onnewcut yet. ' + line[end:]
start = line.index('Typings5sourcefixesready(')
end = line.index('actualCREATED/SENT/nonflat', start)
line = line[:start] + 'Jointtyping5currentrepair: BirthR7freeze65f4 removesall6newruntimecastcalls, runtimefoldedoriginalmap/data issuance held; residualindependent0756CLOSED0. DefaultExecutionTest574861/freez29e/sourceC0held. Original16errorREDbe29 unchanged; SECONDfailed5ONLY/all7contextpreparation inprogress withNEWphysicalfixture2map andseparateRsrc/pthfence. No currenttypes/runtimeacceptance yet. ' + line[end:]
line = line.replace('NEXT narrowjointtyping16fix +retireobserverandONLYcoldtest +measuredFactoryREADerrorcause; fullnormalpath/preS9unchanged; closeSYSTEMR7globalhelperdispatchIR thenqualifiednewscope; finishgenuinefulldefaultpath/preS9restoreorder, finish203/206 verified merges and measured concurrency;', 'NEXT ONLYcold1+Factory7 onintegratedfixture2; failed5Mypy/all7currentcontext; thenexactA4/Birthintegration+actualENTRY/SYSTEMcontrols andgenuinepreS9restoreorder. 203MERGED,206qualification/mergeactive;')
line = line.replace('CanonicalleasegivenP6foractualMERGEDHF/doccommit+normalSyncattempt, then206newcut/defaultPG/allreaderproof/formal7x86/native.', 'CanonicalP6doccommitc187afteractual203merge; unrestrictedSyncNOTinvoked: prestatusGitIOstillunsafeonold7aliasesinregisteredworktrees, explicitprivacyrepair207claimedseparately; noLOCK_HELD/mirrorGREENclaim. 206currentba89/source3held/defaultPG+reader/delegateproof+formal7x86/nativepending; main/Rsrcfenced.')
lines[i] = line
rows = {
    '| Phase 5 full closure |': f'| Phase 5 full closure | RootCodex01a1d35d / win-naji; PR181 | OPEN. PhysicalSourcea07/healthy1PASSa870; StageAfd2+Factory20b620fixture2 integrated/typePASS115d/newmap{map_sha[:12]}; ONLYcold1+Factory7next. BirthR7sourceIR0756C0/failed5all7typespending; A4/SYSTEM/Birthruntime/preS9/fullpath/all17exits/HYG/gates/IR/merges/releaseOPEN. |',
    '| P5 original candle observation producer |': '| P5 original candle observation producer | RootCodex01a1d35d / postcommit_controls / win-naji; PR181 | Sourcea07 originalhealthy1PASSa870, remaining53=52PASS1FAILd54e retained. ExactpreobserverStageAfd2 restored physically; fixture2MypyPASS115d. ONLYpreviousfailedcold1 next, no52replay/retag. |',
    '| P5 genuine native PAPER input factory |': '| P5 genuine native PAPER input factory | RootCodex01a1d35d / maintenance_recovery / win-naji; PR181 | Previous1aca0PASS1FAIL6UNRUN afterREADY retained. Missingexternal24hroute fixtureONLY20b620 physicallyintegrated/sourceC0e2f4/typePASS115d. Sameoriginalexternalpeer/contextthroughclose; Factoryfailed7/maxfail1next, noold9replay. |',
    '| P5 default Bootstrap full protected path |': '| P5 default Bootstrap full protected path | RootCodex01a1d35d / native_quote_integrated_review / win-naji; PR181 | BirthR7freeze65f4 removes6newruntimecasts; residual0756CLOSED0SOURCEONLY. Joint7RED16be29 preserved; failed5ONLY/all7contexttypespreparednext. SYSTEMmodule01b7/sourceIR0264 andnewtest574861/29eheld. No physicalA4/Birth/runtime/preS9/fullpathacceptance. |',
}
for prefix, value in rows.items():
    matches = [j for j, text in enumerate(lines) if text.startswith(prefix)]
    assert len(matches) == 1, prefix
    lines[matches[0]] = value
summary_index = lines.index('## ملخص للمستخدم (Arabic summary for the user)')
lines.insert(summary_index + 2, '- ٢٠٣ مدموج فعلياً، و٢٠٦ قيد التأهيل والدمج. إصلاحا تجهيز الاختبار اجتازا فحص الأنواع ودُمجا؛ التالي الحالة الباردة الواحدة وسبع حالات PAPER السابقة فقط. إثبات الأمر الكامل والحفظ والإغلاق وإعادة التشغيل والاسترجاع لم يكتمل؛ ٥ و٦ مفتوحتان، و٧–٢٠ متوقفة.')
assert path.read_bytes() == old
path.write_bytes(('\n'.join(lines).rstrip() + '\n').encode('utf-8'))
path = W / 'docs/evidence/phase-5/report.md'
old = path.read_bytes()
lines = old.decode('utf-8').splitlines()
indices = [i for i, line in enumerate(lines) if line.startswith('Current checkpoint')]
assert len(indices) == 1
lines[indices[0]] = f'Current checkpoint ({at}): Phase5OPEN, firstacceptedfullPAPERpathstillabsent. Sourcea07 originalhealthy1PASS/CLEANa870; subsequent52PASS1FAILd54e andFactory0PASS1FAIL6UNRUN1aca remainowncutactualevidence. ExactpreobserverStageAfd2 andpureexternalstatisticsfixture20b620 physicallyintegratedONLY2, independentFactorye2f4/originalStageArestorationinverse held; strictMypy2PASS115d all2112+long2+1686tools+separatecanonicalRsrc704/pthd459/authoridentitystable. Newstatic2112map{map_sha}; ONLYpreviousfailedcold1+Factory7/maxfail1next/no52orold9replay. BirthR7freeze65f4/sourceC0residual0756 removes6newruntimecasts; failed5strict/all7currentcontextpending. A4/SYSTEM/Birthphysicalintegration/runtime/preS9/normalstrategy/CREATED/SENT/nonflat/all17exit/HYG/currentgates/integratedreview/merges/releaseOPEN. 203VERIFIEDMERGEDca17/canonicalc187;206qualification/mergeactive; syncprivacy207claimed, unrestrictedSyncnotinvoked/mirrorpending;7-20PAUSED.'
assert path.read_bytes() == old
path.write_bytes(('\n'.join(lines).rstrip() + '\n').encode('utf-8'))
path = W / 'docs/spec/mistakes-ledger.md'
old = path.read_bytes()
lesson = '2026-11-17 diagnostic stdout and external peer fixture: actual d54e cold child exited0 but temporary CANDLE_HISTORY_RAISE_ROWS output preceded its original JSON and broke json.loads; restore exact preobserver StageAfd2 and rerun ONLYfailedcold1, never weaken the parser. Actual Factory1aca reached same-HubREADY then native usdm_quote_statistics_24h unreadable; staticcause4fa2 proved absent external ticker/24hr route (404 is source-inferred, not captured runtime). Reuse original _declared_quote_statistics_peer with SAMEinitialtuple through actualclose; no Source/Hub/fact substitution. Fixture2typePASS115d; newruntimepending, preserve52/previous9 on their own source.'
assert lesson not in old.decode('utf-8') and path.read_bytes() == old
path.write_bytes((old.decode('utf-8').rstrip() + '\n\n' + lesson + '\n').encode('utf-8'))
owned = sorted(candidates) + ['docs/HANDOFF.md', 'docs/evidence/phase-5/report.md', 'docs/spec/mistakes-ledger.md']
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'diff', '--check', '--', *owned], cwd=W, env=env, check=True)
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '--only', '-m', 'test: restore cold JSON and provide the declared statistics peer', '--', *owned], cwd=W, env=env, check=True)
head = git('rev-parse', 'HEAD').decode().strip()
tree = git('rev-parse', 'HEAD^{tree}').decode().strip()
receipt_sha = save(out / 'SOURCE_INTEGRATION.json', {'source_head': head, 'source_tree': tree, 'changed_only': sorted(candidates), 'files': {name: {'before_sha256': before[name]['sha256'], 'after_sha256': after[name]['sha256']} for name in candidates}, 'after': {name: after[name] for name in candidates}, 'fixture_pair_freeze': '2786f529073f796d268fe4a014ae1781021501d6e56754b862cdb0ccda370da5', 'retirement_freeze': '42924ff0d6b80c1609edbbb09f51f547eb71923596eace3af967934c572d2d1b', 'factory_freeze': '4f3de9f545948d6a5127b0c38f2eb6f4b711f084a0dfdcd3aa92238a8ab76a6c', 'factory_independent_review': 'e2f4f60b2591f0780153fa1393eb8a10c8428f423a0f6db5da7e5a22bdf16e05', 'actual_type2': H(result_raw), 'static2112_map_sha256': map_sha, 'phase5': 'OPEN', 'runtime_on_new_source': 'UNRUN', 'physical_integration_source_only': True})
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', 'HEAD:refs/heads/claude/p5-primary-receiver'], cwd=W, env=env, check=True)
assert git('ls-remote', 'origin', 'refs/heads/claude/p5-primary-receiver').decode().split()[0] == head
with (TA / 'ACTIONS_01A1D35D.jsonl').open('a', encoding='utf-8') as file:
    file.write(json.dumps({'at': at, 'action': 'integrateExactColdOriginalAndDeclaredExternalPeerFixture2_afterStrictTypePASS', 'source': head, 'receipt': receipt_sha, 'phase5': 'OPEN'}) + '\n')
print(json.dumps({'head': head, 'tree': tree, 'static_map': map_sha, 'map_path': str(out / 'STATIC_PHYSICAL2112_AFTER.json'), 'receipt_sha256': receipt_sha, 'remote_verified': True}), flush=True)
