"""Preserve v4; repair original literal encoding from exact baseline UTF-8."""
import ast
import hashlib
import json
from pathlib import Path
import shutil

HERE = Path(__file__).resolve().parent
SOURCE = HERE / 'candidates-v4'
TARGET = HERE / 'candidates-v5'
assert not TARGET.exists()
shutil.copytree(SOURCE, TARGET)
proof = {}
for path in sorted((TARGET / 'src').rglob('*.py')):
    relative = path.relative_to(TARGET)
    baseline = HERE / 'baseline' / relative
    original = baseline.read_text(encoding='utf-8')
    raw = path.read_bytes()
    text = raw.decode('utf-8')
    original_tree = ast.parse(original)
    tree = ast.parse(text)
    variants = {}
    for node in ast.walk(original_tree):
        if not isinstance(node, ast.Constant) or type(node.value) is not str or node.value.isascii():
            continue
        value = node.value
        segment = ast.get_source_segment(original, node)
        for iteration in range(1, 12):
            value = value.encode('utf-8').decode('cp1256')
            variants[value] = (node.value, segment, iteration)
    replacements = []
    starts = [0]
    for line in raw.splitlines(keepends=True):
        starts.append(starts[-1] + len(line))
    repaired = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and type(node.value) is str and node.value in variants:
            expected, segment, iteration = variants[node.value]
            replacements.append((starts[node.lineno - 1] + node.col_offset,
                                 starts[node.end_lineno - 1] + node.end_col_offset,
                                 segment.encode('utf-8')))
            repaired.append({'iteration': iteration, 'baseline_literal_sha256': hashlib.sha256(expected.encode()).hexdigest()})
    for start, end, segment in sorted(replacements, reverse=True):
        raw = raw[:start] + segment + raw[end:]
    path.write_bytes(raw)
    proof[relative.as_posix()] = {'v4_sha256': hashlib.sha256(text.encode()).hexdigest(),
                                 'v5_sha256': hashlib.sha256(raw).hexdigest(), 'repaired': repaired,
                                 'baseline_sha256': hashlib.sha256(baseline.read_bytes()).hexdigest()}
(HERE / 'v5-original-literal-utf8-restoration.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'repaired_literal_counts': {p: len(r['repaired']) for p, r in proof.items()}}))
