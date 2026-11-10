from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/si8-root-pair-client'
C = R / '.cache/claude-85437152/si8'
OLD = '23c0a3ac92648e9d03ecd67356ee385f11d98685'
HEALTH = 'tests/unit/deploy/test_sbox_health.py'

def git(*args: str) -> bytes:
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=W)

assert git('rev-parse', 'HEAD').decode().strip() == OLD
assert git('diff', '--name-only').decode().splitlines() == [HEALTH]
handover_path = C / 'E11_HEALTH4_RUN_BOUNDED_HANDOVER.json'
handover = json.loads(handover_path.read_text(encoding='utf-8'))
assert hashlib.sha256(handover_path.read_bytes()).hexdigest() == '8e0eeef070ef7d4a20f96a61ca4e82933bd0c0d4d2af9cab91722a10fe2bb219'
assert hashlib.sha256((W / HEALTH).read_bytes()).hexdigest() == handover['sha256']
assert handover['changed4_AST_case_count'] == 18
source = json.loads((C / 'ROOT_PAIR_CLIENT_SOURCE_WIP.json').read_text(encoding='utf-8'))
for path, sha in source['source_hashes'].items():
    assert hashlib.sha256((W / path).read_bytes()).hexdigest() == sha
manifest = 'src/trader_safebox/data/MANIFEST.toml'
assert git('show', OLD + ':' + manifest) == (W / manifest).read_bytes()
prep_failure = {'status': 'PRESERVED_PREPARATION_FAILURE_NO_SOURCE_MUTATION', 'error': 'Initial freeze helper guessed repository-root MANIFEST.toml; git show refused path. Checked tracked inventory identified src/trader_safebox/data/MANIFEST.toml. Initial script stopped before source/docs mutation, commit, push or gate.', 'preexisting_source_diff': [HEALTH], 'correct_manifest': manifest}
(C / 'ROOT_HEALTH4_MANIFEST_PATH_PREP_FAILURE.json').write_text(json.dumps(prep_failure, indent=2) + '\n', encoding='utf-8', newline='\n')
actual_path = C / 'ROOT_PAIR98_ACTUAL_RESULT.json'
actual = json.loads(actual_path.read_text(encoding='utf-8'))
assert actual['head'] == OLD and actual['outcomes'] == {'passed': 98}
rule = '- Captured child-process tests use the existing run_bounded session/reap boundary, including inherited dependency tests. Keep their original argv, environment, cwd, deadline and output assertions; when its strict UTF-8 text result feeds an existing byte oracle, adapt only that returned DATA without changing process policy or hiding decode failures. Resolve a manifest from its tracked path before a freeze proof; never assume it is at the repository root.\n'
agents = W / 'AGENTS.md'
text = agents.read_text(encoding='utf-8').replace('\r\n', '\n')
assert rule not in text
anchor = '## 5. Before you stop (or when a usage limit is near)\n'
assert text.count(anchor) == 1
agents.write_text(text.replace(anchor, rule + '\n' + anchor, 1), encoding='utf-8', newline='\n')
ledger = W / 'docs/spec/mistakes-ledger.md'
text = ledger.read_text(encoding='utf-8').replace('\r\n', '\n')
text += '\n## SI8 inherited health child-process boundaries (2026-11-10)\n\nActual current23c default pregate stopped RED4 on four unchanged inherited health tests using captured subprocess.run. Replaced only those four calls with the EXISTING run_bounded owned-session kill/reap helper; original argv, environments, inherited cwd, 30/10/30/30 seconds and all byte assertions are held. Its strict UTF-8 text outputs receive a finite CompletedProcess byte DATA adapter; invalid UTF-8 remains a failure. All other21 function ASTs and the six pairing source/test blobs are unchanged; no product/kernel/MANIFEST row or timeout changed. E11 source statics and inverse passed. The prior pregate RED remains preserved; the new97+changedlegacy1 actual98 diagnostic PASS belongs to23c and is reused without replay. This successor current pregate and18 changed cases are not yet executed. The initial Root freeze helper guessed repository-root MANIFEST.toml and git show stopped before any source/docs mutation or commit; the checked tracked inventory supplied the actual src/trader_safebox/data/MANIFEST.toml. That preparation failure is preserved in ROOT_HEALTH4_MANIFEST_PATH_PREP_FAILURE.json; source readiness was never inferred.\n'
ledger.write_text(text, encoding='utf-8', newline='\n')
hf = W / 'docs/HANDOFF.md'
before = hf.read_bytes()
text = before.decode('utf-8').replace('\r\n', '\n')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO E11/UID/RECON: Root accepts exacthealth785196a5 fourcall existingrun_bounded fix, handover8e0eeef0/inverseb2c05241/static3. Original21otherfunctions/argv/env/cwd/30+10+30+30/allbyteasserts exact,6pairblobs/MF/kernelunchanged. Samefixrule+ledger recorded. Actual23c new97+legacy1=98PASS/CLEAN canonicalresult ef12ba70/fullraw archived; no replay. Prior officialPG23c RED4health remainshistoricalRED; thissuccessor ONEcurrentDEFAULTPG andonlychanged18cases next, no RootActor/device/image/full5/6 acceptance. Recon independentSource23c reviewrunning, healthcofactor separatelyidentified.\n'
anchor = '## Now (current entries only)\n'
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + '\n' + entry, 1)
lines = text.splitlines(keepends=True)
prefix = '- كوديكس وفريقه كتبوا عميل اقتران Root'
hits = [i for i, row in enumerate(lines) if row.startswith(prefix)]
assert len(hits) == 1
lines[hits[0]] = '- عميل اقتران Root والقرار المشروط بنفس الطلب اجتاز٩٨ حالة تشغيلية على23c. تصحيح حدود تشغيل العمليات في أربع فحوص صحة محفوظ دون تغيير المنتج أو الحدود؛ فحص النسخة الجديدة والحالات المتغيرة الـ١٨ والمراجعة والتشغيل بصلاحيات Root والنشر والقبول ما زالت باقية.\n'
title = '| P5 SI8 safe-box page composition |'
hits = [i for i, row in enumerate(lines) if row.startswith(title)]
assert len(hits) == 1
lines[hits[0]] = title + ' Root01a187fc client / UID SQL / E11 tests / Recon review / win-naji | Actual23c new97+legacy1=98PASS/CLEAN diagnostic reused, source6/MF/kernelheld. Health4call successor785196a5 statics3/inverseheld; currentDEFAULTPG+changed18 next, original23cPGRED4 archived. IndependentSource reviewrunning. ActualRoot/daemon/image/release/device/fullSI8 andotherkey/account/limits/mail/DEVICE_PAIRED remainOPEN. |\n'
assert hf.read_bytes() == before
hf.write_text(''.join(lines), encoding='utf-8', newline='\n')
expected = {HEALTH, 'AGENTS.md', 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'}
assert set(git('diff', '--name-only').decode().splitlines()) == expected
for args in (['diff', '--check'], ['add', '--', *sorted(expected)], ['commit', '-m', 'Bound inherited health test child sessions without changing pairing source'], ['push', 'origin', 'claude/p5-si8-compose']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, check=True)
assert not git('status', '--porcelain')
head = git('rev-parse', 'HEAD').decode().strip()
packet = {'format': 'root.si8.health4.successor.v1', 'head': head, 'tree': git('rev-parse', 'HEAD^{tree}').decode().strip(), 'parent': OLD,
          'source_worktree': str(W), 'health_sha256': handover['sha256'],
          'changed_selectors': handover['changed_selectors'], 'expected_runtime_cases': 18,
          'all_six_pairing_inputs_and_manifest_exact23c': True,
          'existing_e11_static3_inverse': {'handover_sha256': hashlib.sha256(handover_path.read_bytes()).hexdigest(), 'inverse_sha256': handover['inverse']['sha256']},
          'prior_pair98_actual_result_sha256': hashlib.sha256(actual_path.read_bytes()).hexdigest(),
          'qualification': 'SOURCE_FROZEN_PG_AND_CHANGED18_UNRUN; preserve23cPGRED4; no98replay orwholeacceptance'}
target = C / 'ROOT_HEALTH4_FROZEN.json'
assert not target.exists()
target.write_text(json.dumps(packet, indent=2) + '\n', encoding='utf-8', newline='\n')
print('HEALTH4_SOURCE_FROZEN_PUSHED', head, hashlib.sha256(target.read_bytes()).hexdigest())
