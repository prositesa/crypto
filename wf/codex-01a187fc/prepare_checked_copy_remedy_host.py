from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
p = R / '.claude/worktrees/p5-checked-market-copy/tests/unit/domain/test_checked_market_copy.py'
before = p.read_bytes()
s = before.decode('utf-8').replace('\r\n', '\n')
old = '    # Baseline-only checkpoint; the repair changes this to one/two on the same payloads.\n    assert count[0] == 2'
assert s.count(old) == 1
s = s.replace(old, '    # The original checked constructor alone validates and detaches the complete value.\n    assert count[0] == 1', 1)
q = R / '_wf/codex-01a187fc/checked_copy_host_baseline.py'
t = q.read_text(encoding='utf-8')
old_check = "assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'diff', '--', 'src'], cwd=W)"
assert t.count(old_check) == 1
t = t.replace(old_check, "assert subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'diff', '--name-only', '--', 'src'], cwd=W).decode().strip() == 'src/trader_domain/market_source.py'", 1)
t = t.replace('HOST_PURE_DATA_BASELINE_ONLY_NOT_NATIVE_OR_PERFORMANCE_ACCEPTANCE', 'HOST_PURE_DATA_CHANGED_COPY_ONLY_NOT_NATIVE_OR_PERFORMANCE_ACCEPTANCE')
t = t.replace("'product_unchanged': True", "'product_unchanged': False")
t = t.replace('Terminal OwnedInstrument/Schedule two; wrapped original _InstrumentUpdate/_ScheduleUpdate also two (plain dataclass carriers).', 'Terminal OwnedInstrument/Schedule one; wrapped plain carriers also one. Actual same four original Code counters.')
t = t.replace('HOST_BASELINE.json', 'HOST_REMEDY.json')
t = t.replace('ACTUAL_HOST_BASELINE_7_AND_7_MUTANT_REJECTIONS', 'ACTUAL_HOST_REMEDY_7_AND_7_MUTANT_REJECTIONS')
out = R / '_wf/codex-01a187fc/checked_copy_host_remedy.py'
assert not out.exists() and p.read_bytes() == before
p.write_text(s, encoding='utf-8')
out.write_text(t, encoding='utf-8')
print('ACTUAL_SAME_PAYLOAD_REMedy_HOST_CONTROL_PREPARED')
