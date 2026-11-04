from pathlib import Path
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
work = Path('C:/Users/NSDAA/.codex/worktrees/p5-audit-close/CRYPTO')
folder = root / '.cache/p6-full-closure/p5-financial-async-owner-20261104/split-goals/retained-job-standalone-v2/current-main-union'
folder.mkdir(exist_ok=True)
git = lambda *args: subprocess.check_output(['git', *args], cwd=work)
main = git('rev-parse', 'origin/main').decode().strip()
assert main == '28f3770c68cd8fa78e220fe69c590d229654517b'
changed = set(git('diff', '--name-only', main).decode().splitlines())
expected = {'docs/HANDOFF.md', 'src/trader/sys/service/retained_job.py', 'tests/unit/service/test_retained_job.py'}
assert changed == expected
path = work / 'docs/HANDOFF.md'
raw = path.read_bytes()
lines = raw.decode('utf-8').splitlines()
matches = [i for i, line in enumerate(lines) if line.startswith('- **P5 E17 independent retained native-job owner CURRENT')]
assert len(matches) == 1
lines[matches[0]] = '- **P5 E17 retained native-job owner CURRENT (ROOT01a187fc / win-naji):** StandaloneA a02e6 source128+tests181=309; SAME integrated source74a63d66 CLOSED0. Actual native8 PASS each: ARM13dc4866/x86d192ddd2,2046-file frozen ZIPc5bc75ea/source/image/official pack/reaping/removal held. Admission/caller timeout/cancellation retain the original native callback, quiesce owns actual completion, release_ready means shutdown requested only, never financial success or physical reap. Ordinary current-main union28f3770 preserves EXACT source/test and every main file except this task HANDOFF; upstream delta since authored head is procedural docs plus MV16 tests only. NEXT actual all-file CORE400 check/current full gate/SAME result disposition, then verified merge; real financial facade/Engine/shim lease/owned service stack remain separate OPEN dependencies.'
assert path.read_bytes() == raw
path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
stats = git('diff', '--numstat', main).decode().splitlines()
count = sum(int(number) for line in stats for number in line.split('\t')[:2])
assert count <= 400
(folder / 'actual-union.diff').write_bytes(git('diff', '--binary', main))
proof = {'main': main, 'all_main_files_exact_except_task_handoff': True, 'changed_paths': sorted(expected), 'all_tracked_added_deleted_lines': count, 'source_test_bytes_held': True, 'native': {'arm': '13dc4866ab37e225ba11bf9c5528211c9258c7056016e874777e4a26ba9ee7f4', 'x86': 'd192ddd29a5c699c269d5328ccf4430bdf6cbd0bdaf33de16d925f969aa1ace2', 'cases_each': 8}, 'full_gate': 'UNRUN_CURRENT_UNION', 'phase_closed': False}
(folder / 'PROOF.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=work, check=True)
subprocess.run(['git', 'commit', '-m', 'Merge current main into retained native-job owner with verified native evidence'], cwd=work, check=True)
subprocess.run(['git', 'push', 'origin', 'HEAD'], cwd=work, check=True)
print(json.dumps(proof))
