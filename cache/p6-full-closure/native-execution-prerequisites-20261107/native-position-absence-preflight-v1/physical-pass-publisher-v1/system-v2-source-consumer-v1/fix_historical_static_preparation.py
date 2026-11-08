from pathlib import Path

W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
P = W / 'tests/unit/service/test_native_system_query_receiver.py'
raw = P.read_bytes()
Q = Path(__file__).parent
(Q / 'HIST_TEST_BEFORE_STATIC_CORRECTION.bin').write_bytes(raw)
text = raw.decode('utf-8')
marker = 'def test_actual_source_close_adopts_system_fills_from_two_physical_full_intervals_once('
assert text.count(marker) == 1
old, new = text.split(marker, 1)
assert new.count('# noqa: C901, PLR0912, PLR0915') == 1
new = new.replace('# noqa: C901, PLR0912, PLR0915', '# noqa: C901, PLR0915', 1)
assert new.count('Decimal("4")') == 1
new = new.replace('Decimal("4")', 'Decimal(4)', 1)
new = new.replace('assert first_pnl is not None and last_pnl is not None', 'assert first_pnl is not None\n                    assert last_pnl is not None', 1)
new = new.replace('assert first_fee is not None and last_fee is not None', 'assert first_fee is not None\n                    assert last_fee is not None', 1)
P.write_bytes((old + marker + new).encode('utf-8'))
A = W / 'AGENTS.md'
agents = A.read_text(encoding='utf-8')
heading = '## 4. Rules while working\n'
assert agents.count(heading) == 1
lesson = '\n- Run third-party static tools with the existing locked project venv interpreter, not the bare\n  system Python. A missing tool module is preparation failure, not a product/test failure; preserve\n  it, switch to the already installed project tool, and never install a second environment to hide it.\n'
assert lesson not in agents
A.write_text(agents.replace(heading, heading + lesson, 1), encoding='utf-8', newline='\n')
