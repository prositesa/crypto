"""Original Domain schema metadata only. No policy value/owner/native execution."""

import dataclasses
import hashlib
import json
import sys
import time
from pathlib import Path

W = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/root-g1-funddiag201")
Q = Path(__file__).parent
sys.path.insert(0, str(W / "src"))

from pydantic import BaseModel, TypeAdapter

from trader_domain import paper_financial as financial

assert Path(financial.__file__).resolve() == (W / "src/trader_domain/paper_financial.py").resolve()
roots = (financial.PaperFinancialPolicy, financial.PaperFinancialInputs, financial.PaperFinancialCut)
fields = []
annotations = []
for root in roots:
    annotations.append((root.__name__, root))
    for name, field in root.model_fields.items():
        annotation = field.rebuild_annotation()
        fields.append(
            {
                "owner": root.__name__,
                "field": name,
                "annotation": repr(annotation),
                "field_type": type(field).__name__,
            }
        )
        annotations.append((root.__name__ + "." + name, annotation))
        if isinstance(annotation, type) and dataclasses.is_dataclass(annotation):
            for item in dataclasses.fields(annotation):
                fields.append(
                    {
                        "owner": annotation.__name__,
                        "field": item.name,
                        "annotation": repr(item.type),
                        "field_type": "dataclass.Field",
                    }
                )
                annotations.append((annotation.__name__ + "." + item.name, item.type))

rows = []
for name, annotation in annotations:
    samples = []
    schemas = []
    error = None
    try:
        for _ in range(5):
            start = time.perf_counter_ns()
            adapter = TypeAdapter(annotation)
            samples.append(time.perf_counter_ns() - start)
            schemas.append(adapter.core_schema)
    except Exception as exc:
        error = type(exc).__name__ + ": " + str(exc)
    rows.append(
        {
            "field": name,
            "annotation": repr(annotation),
            "construct_samples_ns": samples,
            "unique_schema_objects": len({id(schema) for schema in schemas}),
            "construction_error": error,
        }
    )

result = {
    "grade": "HOST_WINDOWS_METADATA_ONLY_NOT_NATIVE_PERFORMANCE",
    "python": sys.version,
    "source": str(Path(financial.__file__).resolve()),
    "source_sha256": hashlib.sha256(Path(financial.__file__).read_bytes()).hexdigest(),
    "policy_values_constructed": 0,
    "financial_or_runtime_owners_constructed": 0,
    "product_operations_invoked": 0,
    "fields": fields,
    "schema_construction": rows,
    "limits": "Only the original fixed declared schema annotations are compiled; values/validation/dump parity and native speedup remain unqualified.",
}
out = Q / "HOST_SCHEMA_METADATA.json"
assert not out.exists(), "preserve previous metadata observation"
out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps(result, indent=2))
