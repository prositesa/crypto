import hashlib
import json
import sys

sys.path.insert(0, r"C:/Users/NSDAA/CRYPTO-brain/src")
sys.path.insert(0, r"C:/Users/NSDAA/CRYPTO-brain")
from pydantic import BaseModel

from tests.unit.brain import pack_builders as pb
from trader_domain import brain_outputs as bo
from trader_domain import brain_pack as bp
from trader_domain.brain_pack import PACK_TIMEFRAMES, EvidencePack


def resolved(node, defs):
    if isinstance(node, dict):
        if "$ref" in node:
            return resolved(defs[node["$ref"].rsplit("/", 1)[1]], defs)
        out = {}
        for key, value in node.items():
            if key in {"title", "description", "$defs", "default"}:
                continue
            if key == "const":
                out["enum"] = [value]
            elif key == "properties":
                out[key] = {name: resolved(item, defs) for name, item in value.items()}
            else:
                out[key] = resolved(value, defs)
        return out
    if isinstance(node, list):
        return [resolved(item, defs) for item in node]
    return node


for sid, model in [(bo.OutputSchemaId.FORECAST, bo.ForecastV1), (bo.OutputSchemaId.ADVISOR, bo.AdvisorV1), (bo.OutputSchemaId.DECISION, bo.DecisionV1)]:
    gen = model.model_json_schema()
    norm = resolved(gen, gen.get("$defs", {}))
    portable = json.loads(bo.schema_bytes(sid))
    portable.pop("title"); portable.pop("description")
    print(sid, "EQUAL" if norm == portable else "DIFF")
    if norm != portable:
        def diff(a, b, path="$"):
            if type(a) is not type(b):
                print("  type", path, a, b); return
            if isinstance(a, dict):
                for k in set(a) | set(b):
                    if k not in a or k not in b:
                        print("  key", path, k, a.get(k), b.get(k))
                    else:
                        diff(a[k], b[k], f"{path}.{k}")
            elif isinstance(a, list):
                if len(a) != len(b):
                    print("  len", path, a, b); return
                for i, (x, y) in enumerate(zip(a, b)):
                    diff(x, y, f"{path}[{i}]")
            elif a != b:
                print("  val", path, a, b)
        diff(norm, portable)
    data = bo.schema_bytes(sid)
    print("  sha", hashlib.sha256(data).hexdigest(), len(data))
    if len(sys.argv) > 1:
        out = pb.__file__.replace("pack_builders.py", f"data/{sid.value}.schema.json")
        open(out, "wb").write(data)


def names(model, seen, acc):
    if model in seen:
        return
    seen.add(model)
    for name, field in model.model_fields.items():
        acc.add(name)
        for sub in walk_types(field.annotation):
            names(sub, seen, acc)


def walk_types(tp):
    import typing
    out = []
    if isinstance(tp, type) and issubclass(tp, BaseModel):
        out.append(tp)
    for arg in typing.get_args(tp):
        out += walk_types(arg)
    return out

acc = set()
names(EvidencePack, set(), acc)
print(sorted(acc))

# size of realistic packs
counts = {"5m": 24, "15m": 32, "1h": 48, "4h": 30, "1d": 30}
def facts(sym, mark):
    f = pb.symbol_facts(sym, mark)
    bars = tuple(pb.bar_series(tf, counts[tf.value], mark) for tf in PACK_TIMEFRAMES)
    return f.model_copy(update={"bars": bars})
for n in (3, 8):
    syms = [facts(f"SYM{i}USDT", "67012.35") for i in range(n)]
    try:
        pack = EvidencePack.seal(as_of_exch_ms=pb.AS_OF_MS, symbols=syms)
        print(n, len(bp.pack_bytes(pack)))
    except Exception as e:
        print(n, "refused", str(e)[:200])
pack = pb.evidence_pack()
print("default", pack.pack_ref, hashlib.sha256(bp.pack_bytes(pack)).hexdigest(), len(bp.pack_bytes(pack)))
