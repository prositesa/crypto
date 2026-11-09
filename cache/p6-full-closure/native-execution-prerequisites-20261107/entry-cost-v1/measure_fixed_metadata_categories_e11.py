from pathlib import Path
import sys
import json
import hashlib
import time
import statistics
import platform
from dataclasses import is_dataclass
from typing import get_origin

W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer')
sys.path.insert(0, str(W / 'src'))
from pydantic import BaseModel, TypeAdapter
import pydantic
from trader_domain import paper_financial as f

source = W / 'src/trader_domain/paper_financial.py'
before = hashlib.sha256(source.read_bytes()).hexdigest()
rows = []
for index, (annotation, adapter, declaration, dependencies) in enumerate(f._CODEC_SCHEMA_ADAPTERS):
    category = (
        'BaseModel' if isinstance(annotation, type) and issubclass(annotation, BaseModel)
        else 'builtin' if annotation in (str, int, bool, bytes, float, type(None))
        else 'dataclass' if isinstance(annotation, type) and is_dataclass(annotation)
        else 'composite'
    )
    timings = {}
    for label, operation in (
        ('fresh', lambda: TypeAdapter(annotation)),
        ('eligible', lambda: f._codec_schema_adapter(annotation)),
    ):
        samples = []
        for repeat in range(11):
            start = time.perf_counter_ns()
            for sample in range(5):
                operation()
            samples.append((time.perf_counter_ns() - start) / 5)
        timings[label] = {
            'median_ns': statistics.median(samples),
            'min_ns': min(samples),
            'max_ns': max(samples),
        }
    rows.append({
        'index': index,
        'name': getattr(annotation, '__qualname__', str(annotation)),
        'module': getattr(annotation, '__module__', None),
        'category': category,
        'origin': str(get_origin(annotation)),
        'dependencies': len(dependencies),
        'timings': timings,
        'fresh_over_eligible': timings['fresh']['median_ns'] / timings['eligible']['median_ns'],
    })
assert before == hashlib.sha256(source.read_bytes()).hexdigest()
result = {
    'status': 'HOST_WINDOWS_METADATA_DIAGNOSTIC_ONLY_NOT_NATIVE_PERFORMANCE_OR_VALUE_PARITY',
    'python': platform.python_version(),
    'platform': platform.platform(),
    'pydantic': pydantic.__version__,
    'source_sha256': before,
    'method': '11 blocks of 5 original constructions/lookups for each finite module-completion annotation; no model values/test modules/owners/runtime/native',
    'rows': rows,
}
p = Path(__file__).with_name('HOST_FIXED_METADATA_CATEGORY_COST_E11.json')
p.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(p)
print(hashlib.sha256(p.read_bytes()).hexdigest())
for category in ('BaseModel', 'builtin', 'dataclass', 'composite'):
    group = [x for x in rows if x['category'] == category]
    print(category, len(group), 'sum median fresh ns',
          sum(x['timings']['fresh']['median_ns'] for x in group),
          'sum median eligible ns',
          sum(x['timings']['eligible']['median_ns'] for x in group))
