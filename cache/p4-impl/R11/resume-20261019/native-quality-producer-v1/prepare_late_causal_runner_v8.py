"""The unfixed epoch must remain functional RED, not accepted as a green gate."""
from pathlib import Path

HERE = Path(__file__).resolve().parent
for kind in ('host', 'linux'):
    text = (HERE / f'run_matrix45_{kind}_v5.py').read_text(encoding='utf-8')
    text = text.replace('run_matrix45_linux_v5.py', 'run_late_causal2_linux_v8.py')
    text = text.replace('matrix45-host-start-v5.json', 'late-causal2-host-start-v8.json')
    text = text.replace('matrix45-host-result-v5.json', 'late-causal2-host-result-v8.json')
    text = text.replace('quality-matrix45-inner-result-v5.json', 'quality-late-causal2-inner-result-v8.json')
    text = text.replace('report-quality-matrix45.json', 'report-quality-late-causal2.json')
    text = text.replace('candidate-bundle-v5-pinned2.json', 'candidate-bundle-v8-unfixed-causal.json')
    text = text.replace('7eb45eac698fc4582e9e03f6ee01edd39ce1ecd3bb578ed501e53f13046a79ad', 'e892d4222326ed34a2efa0c4c5a4a92e346aedfce8966b0472ba75c8c4d6a8a5')
    text = text.replace('candidates-v5', 'candidates-v8-unfixed')
    text = text.replace("'tests/unit/ctl/test_native_quality_producer.py', 'tests/unit/marketdata/test_native_quality_inputs.py'", "'tests/unit/ctl/test_native_quality_producer.py::test_late_operation_replacement_never_dispatches_donor_or_publishes'")
    text = text.replace("'expected_cases': 45", "'expected_cases': 2")
    text = text.replace('R11-NATIVE-QUALITY-MATRIX45', 'R11-NATIVE-QUALITY-LATE-CAUSAL2')
    text = text.replace('QUALITY-MATRIX45-RESULT', 'QUALITY-LATE-CAUSAL2-RESULT')
    text = text.replace('host-matrix45-start', 'host-late-causal2-start').replace('host-matrix45-result', 'host-late-causal2-result')
    text = text.replace('linux-matrix45-v5', 'linux-late-causal2-v8')
    target = HERE / f'run_late_causal2_{kind}_v8.py'
    assert not target.exists()
    target.write_bytes(text.encode())
