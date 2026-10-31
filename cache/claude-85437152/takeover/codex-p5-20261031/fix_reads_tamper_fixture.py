from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WORK = ROOT / '.claude/worktrees/project-status-remaining-dd262f'
HERE = Path(__file__).resolve().parent / 'e17-reads-20261031/native-repair-v1'
HERE.mkdir(exist_ok=False)
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def git(*args): return subprocess.check_output(['git', *args], cwd=WORK, encoding='utf-8').strip()
assert git('branch', '--show-current') == 'codex/p5-e17-admin-reads'
assert not git('status', '--porcelain')
result_path = ROOT / '.cache/p5-admin-reads1/P5-ADMIN-READS-FIRST38-result.json'
result = json.loads(result_path.read_text(encoding='utf-8'))
report = result['summary']['steps']['pytest-B']['report']
assert report['outcomes'] == {'failed': 1, 'passed': 37}
assert result['before'] == result['after'] == []
assert result['image_before'] == result['image_after']
test = WORK / 'tests/unit/service/test_admin_reads.py'
before = test.read_bytes()
old = "owner.call(lambda writer: writer.execute('UPDATE \"order\" SET cum_qty=?', (\"9\",)))"
new = "owner.call(\n            lambda writer: writer.execute(\n                'UPDATE \"order\" SET cum_qty=?,revision=revision+1', (\"9\",)\n            )\n        )"
assert before.decode('utf-8').count(old) == 1
(HERE / 'before-test_admin_reads.py').write_bytes(before)
pins = {name: sha(WORK / name) for name in ['src/trader/store/repos/admin.py', 'src/trader/sys/service/admin_reads.py']}
claim = dict(format='p5.e17-reads-failed-fixture-repair.v1', owner='ROOT01a187fc/win-naji', source=git('rev-parse', 'HEAD'), result_sha256=sha(result_path), raw_sha256=result['log_sha256'], actual_outcomes=report['outcomes'], exact_failure=report['failures'], protected_product_pins=pins, before_test_sha256=sha(test), scope='Only failed orders tamper fixture: keep cum_qty=9 and expected unavailable/no-write assertions, obey native revision+1 progression so corruption reaches the materialized-row read. No trigger removal, product guard, payload reduction or assertion weakening.', native='Only previously failed [orders] case; original37passes retained on original source, no invented fresh38 verdict.', phase_closed=False)
(HERE / 'CLAIM.json').write_text(json.dumps(claim, indent=2)+'\n', encoding='utf-8')
after_text = before.decode('utf-8').replace(old, new)
old_ast = ast.parse(before.decode('utf-8')); new_ast = ast.parse(after_text)
changed = [a.name for a,b in zip(old_ast.body,new_ast.body,strict=True) if ast.dump(a)!=ast.dump(b)]
assert changed == ['test_actual_materialized_tamper_is_not_exposed_as_verified_rows']
assert test.read_bytes() == before
test.write_text(after_text, encoding='utf-8', newline='\n')
ruff = str(ROOT / '.venv/Scripts/ruff.exe')
commands = [[ruff,'check','--no-cache',str(test)],[ruff,'format','--check','--no-cache',str(test)], [str(ROOT/'.venv/Scripts/python.exe'),'-I','-B','-m','mypy','--strict','--config-file',str(WORK/'pyproject.toml'),'--cache-dir',str(HERE/'mypy'),str(test)]]
for index,command in enumerate(commands):
    run = subprocess.run(command,cwd=WORK,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf-8')
    (HERE/f'static-{index}.log').write_text(run.stdout,encoding='utf-8')
    print(run.stdout,flush=True)
    if run.returncode: raise SystemExit(run.returncode)
assert all(sha(WORK/name)==pin for name,pin in pins.items())
handoff = WORK/'docs/HANDOFF.md'; original=handoff.read_bytes(); lines=original.decode('utf-8').splitlines()
for index,line in enumerate(lines):
    if line.startswith('- **Phase5 CURRENT FULL CLOSURE'):
        lines[index] = '- **Phase5 CURRENT FULL CLOSURE (ROOT Codex01a187fc / win-naji; user takeover2026-10-31):** ACTIVE with Phase6 in parallel. Original Claude work/evidence/branches preserved. Audit-only PR76 head00e458d59: source445d/2024 first1502 x86 PASS; source6c143/2024 actual116 ARM PASS with exact transport pack/cleanup held. Full x86 gate445D RUNNING; audit merge waits actual verdict/exact source bridge. Current independent branch codex/p5-e17-admin-reads: new Store/service projections adopted from READY9e292e36. FIRST38 on dac0fd33f/2027/ZIPbd4c582e =37PASS+1FAIL(raw1fc8a9ce); original failure retained. Only orders corruption fixture repaired to obey revision+1 while keeping cum_qty9, unavailable/no-write assertions and all product guards; statics GREEN, previously failed [orders] native NEXT. Actual service composition5 READY584249/cache only, adoption/native/review NEXT. Then actual control/engine/risk/recon/account/subscription/portal producers, SI9/image/vault migration/confirmed export/db sequence, remaining actual P5 integration debts/E18/MV20-24/SI8/E19/H1-H5/V/mutations/full x86+router/review/verified merges/release/deploy/user acceptance. P0/E24 and RouterOS user acts remain prerequisites, no phase closure/LIVE/paid/secrets. Start sync/status LOCK_BUSY; existing publisher retained, full cache mirror INCOMPLETE.'
    if line.startswith('| P5 E17 Store-backed admin reads |'):
        lines[index] = '| P5 E17 Store-backed admin reads | ROOT01a187fc / win-naji; codex/p5-e17-admin-reads | Source dac0fd33f/2027/ZIPbd4c582e FIRST38=37PASS+1FAIL(raw1fc8a9ce), held source/ZIP/image. Only failed orders fixture repaired: native progression revision+1 with unchanged corruption/assertions/product; statics GREEN. NEXT failed [orders] only, then actual composition5 READY584249 adoption/affected checks/integrated review/own PR after audit dependency. Full E17/phase OPEN. |'
    if line.startswith('- 2026-10-30 (ROOT '):
        lines[index] = '- 2026-10-30 (ROOT current2026-10-31): Phase5+6 OPEN and active in parallel under latest user takeover. P5 audit exact1502 x86/116 router PASS, full gate running; new Reads first37PASS1FAIL retained, narrow test-only revision fixture repair/statics GREEN, failed case NEXT. P6 current cancellation repair actual24 previously-failed/changed PASS with Runtime02cd and source review CLOSED0; actual Root EXITED-before-C witness and hardware P0 remain OPEN. Required production composition/full gates/review/mutations/merges/release/deploy remain; saved7/8 wait. No phase closure or inferred hardware acceptance.'
assert handoff.read_bytes()==original
handoff.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
for args in [['git','add','tests/unit/service/test_admin_reads.py','docs/HANDOFF.md'],['git','commit','-m','test(p5): reach audited order tamper detection through the native revision guard'],['git','push','origin','codex/p5-e17-admin-reads']]: subprocess.run(args,cwd=WORK,check=True)
print(json.dumps(dict(head=git('rev-parse','HEAD'),test_sha256=sha(test),product_unchanged=True,changed_functions=changed,native='UNRUN')),flush=True)
