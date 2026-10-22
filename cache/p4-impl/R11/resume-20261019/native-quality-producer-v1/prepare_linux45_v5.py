"""Derive disjoint bounded harnesses from the executed normal probe, not aliases."""
from pathlib import Path

HERE = Path(__file__).resolve().parent
for kind in ('host', 'linux'):
    text = (HERE / f'run_probe2_{kind}_v3.py').read_text(encoding='utf-8')
    text = text.replace('run_probe2_linux_v3.py', 'run_matrix45_linux_v5.py')
    text = text.replace('probe2-host-start-v3.json', 'matrix45-host-start-v5.json')
    text = text.replace('probe2-host-result-v3.json', 'matrix45-host-result-v5.json')
    text = text.replace('quality-probe2-inner-result-v3.json', 'quality-matrix45-inner-result-v5.json')
    text = text.replace('report-quality-probe2.json', 'report-quality-matrix45.json')
    text = text.replace("HERE.parent / 'native-guard-policy-binding-v1/whole-before-01a16039.json'", "HERE / 'quality-before-root-guard21-v5.json'")
    text = text.replace('dcd5cdd634bab806f55234b897441a01c94212f370bacc6fe3e8cd14e56650fd', '25bbc688ba62974c04cce9b0d710efbf676bab96e9b377c62e0c9beb9a41a6a6')
    text = text.replace('draft-v3-probe-bundle.json', 'candidate-bundle-v5-pinned2.json')
    text = text.replace('da93418ea7a2c08550c672ed82feaf229acdc4f6cad6509415be9ee8c4965b09', '7eb45eac698fc4582e9e03f6ee01edd39ce1ecd3bb578ed501e53f13046a79ad')
    text = text.replace('candidates-v3', 'candidates-v5')
    text = text.replace("assert not meta['git']('status', '--porcelain')", "assert meta['git']('status', '--porcelain') == freeze['status']")
    text = text.replace("'--maxfail=1', *['tests/unit/ctl/test_native_quality_producer.py::test_original_nonempty_native_producer_and_second_history_winner', 'tests/unit/ctl/test_native_quality_producer.py::test_actual_reset_blocks_native_continuation_without_erasing_winner']", "'tests/unit/ctl/test_native_quality_producer.py', 'tests/unit/marketdata/test_native_quality_inputs.py'")
    text = text.replace('timeout=180', 'timeout=480')
    text = text.replace("'expected_cases': 2", "'expected_cases': 45")
    text = text.replace('R11-NATIVE-QUALITY-PROBE2', 'R11-NATIVE-QUALITY-MATRIX45')
    text = text.replace('QUALITY-PROBE2-RESULT', 'QUALITY-MATRIX45-RESULT')
    text = text.replace('host-probe2-start', 'host-matrix45-start').replace('host-probe2-result', 'host-matrix45-result')
    text = text.replace('linux-probe2-v1', 'linux-matrix45-v5')
    target = HERE / f'run_matrix45_{kind}_v5.py'
    assert not target.exists()
    target.write_bytes(text.encode())
