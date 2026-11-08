import hashlib
import json
import sys
from pathlib import Path

W = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/root-g1-funddiag201")
Q = Path(__file__).parent
sys.path.insert(0, str(W / "src"))
from trader_domain import paper_financial as f

entries = f._CODEC_SCHEMA_ADAPTERS
classes = {kind for _, _, _, dependencies in entries for kind, _ in dependencies}
assert len(f._CODEC_SCHEMA_TEMPLATES) == len(entries) == 60
assert len(classes) == 96
rows = []
for annotation, adapter, declaration, dependencies in entries:
    assert declaration is not None
    assert all(before is not None for _, before in dependencies)
    selected = f._codec_schema_adapter(annotation)
    assert any(candidate is selected and original is annotation for original, candidate, _, _ in entries)
    rows.append({"annotation": repr(annotation), "dependent_classes": sorted(kind.__module__+"."+kind.__qualname__ for kind, _ in dependencies), "current_qualified_reuse": True})
report = {
    "grade": "HOST_DECLARATION_METADATA_ONLY_NO_INPUT_POLICY_ROOT_OWNER_INSTANTIATION",
    "source_sha256": hashlib.sha256(Path(f.__file__).read_bytes()).hexdigest(),
    "templates": len(entries),
    "dependent_classes": len(classes),
    "classes": sorted(kind.__module__+"."+kind.__qualname__ for kind in classes),
    "entries": rows,
    "retained": "Only TypeAdapters, original annotations and immutable declaration-comparison metadata at defining-module completion; no first-use registration/input/value/root/owner cache",
    "fallback": "Unknown/annotation change/metadata mutation/model-rebuild/dependent dataclass declaration => fresh original TypeAdapter; original value checks execute every call",
}
(Q/"CURRENT_METADATA_QUALIFICATION_V2.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"templates":len(entries),"classes":len(classes),"sha256":hashlib.sha256((Q/"CURRENT_METADATA_QUALIFICATION_V2.json").read_bytes()).hexdigest()}))
