"""Make only our actual two-source static/frozen-PG helpers as checked text."""
import ast
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if ROOT != Path.cwd().resolve():
    raise RuntimeError("Actual helper preparation cwd differs")
text = (HERE / "prepare_successor_static.py").read_text(encoding="utf-8")
text = text.replace('OUT = HERE / "static-successor-01"', 'OUT = HERE / "static-actual-01"')
text = text.replace('CACHE_SHADOW_STATIC_NOT_SOURCE_QUALIFICATION', 'ACTUAL_SOURCE_STATIC_NOT_RUNTIME_QUALIFICATION')
text = text.replace('    (ROOT / "src/trader/sys/service/paper_runtime.py", HERE / "paper_runtime.py"),', '    (ROOT / "src/trader/sys/service/paper_runtime.py", ROOT / "src/trader/sys/service/paper_runtime.py"),')
text = text.replace('    (ROOT / "tests/unit/service/test_native_paper_initial_state.py", HERE / "test_native_paper_initial_state.py"),', '    (ROOT / "tests/unit/service/test_native_paper_initial_state.py", ROOT / "tests/unit/service/test_native_paper_initial_state.py"),')
text = text.replace('mypy-p5-retirement-successor-cache-', 'mypy-p5-retirement-successor-actual-')
text = text.replace('for source, candidate in PAIRS:\n    args.extend(["--shadow-file", str(source), str(candidate)])\n', '')
ast.parse(text)
(HERE / "direct_static.py").write_text(text, encoding="utf-8", newline="\n")
gate = (ROOT / ".cache/runtime-retirement-test-20261125/full_pregate.py").read_text(encoding="utf-8")
for before, after in (
    ('d9589a886ed72ed608646f548b5ecccdcfbe53ac', '83db567c7114f0ddf8d658543e190df3e8c0b139'),
    ('PG-P5-RETIRE-TEST-', 'PG-P5-RETIRE-FIX-'),
    ('.cache/integration/p5-continuity-20261124/runtime-retirement-test-20261125', '.cache/integration/p5-continuity-20261124/runtime-retirement-successor-20261125'),
    ('.cache/runtime-retirement-test-20261125', '.cache/runtime-retirement-fix-20261125'),
    ('owned_retirement_test_workflow', 'owned_retirement_successor_workflow'),
):
    if before not in gate:
        raise RuntimeError("Expected exact old workflow helper anchor")
    gate = gate.replace(before, after)
ast.parse(gate)
(HERE / "full_pregate.py").write_text(gate, encoding="utf-8", newline="\n")
