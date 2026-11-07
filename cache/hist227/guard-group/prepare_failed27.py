from pathlib import Path
import json

p = Path(__file__).parent / 'prepare_first36.py'
s = p.read_text(encoding='utf-8')
s = s.replace("q = Path(__file__).parent / 'first36'", "q = Path(__file__).parent / 'r27'")
a, b = s.index('selectors = ('), s.index('\ns = Path(')
s = s[:a] + "selectors = ('tests/unit/execution/test_guard_group.py',)\n" + s[b:]
s = s.replace('run_first36_once.py', 'run_failed27_once.py')
s = s.replace('P5-GUARD-GROUP-E9F-NEW27-AFFECTED9-X86', 'P5-GUARD-GROUP-EB888-FAILED27-X86')
s = s.replace('REMEDY_SELECTORS,36', 'REMEDY_SELECTORS,27')
s = s.replace('expected == 36', 'expected == 27')
s = s.replace('First new Guard group27 plus concretely affected9 only; no old32 cohort replay, native factory, ARM, full gate or phase acceptance.',
              'Failed new27 fixture only; original affected9 not repeated. No native factory, ARM, full gate or phase acceptance.')
compile(s, 'fixed-failed27-preparer', 'exec')
target = p.with_name('prepare_failed27_generated.py')
target.write_text(s, encoding='utf-8')
(p.parent / 'fixture-paper-v2/NATIVE_LOCATION.json').write_text(json.dumps({
    'execution': str(p.parent / 'r27'),
    'reason': 'Short source-unpack path; same canonical project cache.',
    'source': 'eb888dc3f',
    'original_first36_preserved': True,
    'canonical_lesson22_read': True,
}, indent=2) + '\n', encoding='utf-8')
