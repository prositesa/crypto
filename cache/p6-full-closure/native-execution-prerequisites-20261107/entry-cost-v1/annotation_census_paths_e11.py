from pathlib import Path
import sys
import json
import hashlib
from dataclasses import is_dataclass, fields

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-entry-cost-frontier'
sys.path.insert(0, str(W / 'src'))
from trader_domain import paper_financial as f

paths = []
annotations = []
for model in (f.PaperFinancialPolicy, f.PaperFinancialInputs, f.PaperFinancialCut):
    paths.append(model.__qualname__)
    annotations.append(model)
    for name, field in model.model_fields.items():
        annotation = field.rebuild_annotation()
        paths.append(f'{model.__qualname__}.{name}')
        annotations.append(annotation)
        if isinstance(annotation, type) and is_dataclass(annotation):
            for item in fields(annotation):
                paths.append(f'{model.__qualname__}.{name}->{annotation.__qualname__}.{item.name}')
                annotations.append(item.type)
assert len(paths) == len(f._CODEC_SCHEMA_ADAPTERS) == 60
assert all(actual is row[0] for actual, row in zip(annotations, f._CODEC_SCHEMA_ADAPTERS, strict=True))
rows = [
    {'index': index, 'source_declaration_path': path, 'annotation_text': str(annotation)}
    for index, (path, annotation) in enumerate(zip(paths, annotations, strict=True))
]
q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/entry-cost-v1'
p = q / 'CLOSED_60_DECLARATION_PATHS_E11.json'
p.write_text(json.dumps({'scope': 'HOST defining-class declaration metadata only; no model/owner/runtime values',
                         'financial_source_sha256': hashlib.sha256((W / 'src/trader_domain/paper_financial.py').read_bytes()).hexdigest(),
                         'rows': rows}, indent=2) + '\n', encoding='utf-8')
print(hashlib.sha256(p.read_bytes()).hexdigest())
for row in rows:
    if row['index'] in (24, 29, 34, 39, 43, 46):
        print(json.dumps(row))
