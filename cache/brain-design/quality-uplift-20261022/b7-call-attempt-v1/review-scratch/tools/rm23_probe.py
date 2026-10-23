"""RM23 in memory: does the v1 chain reader still refuse a line whose nested binding has an extra field?"""
import json, sys, types, pathlib
sys.path[:0] = [sys.argv[1] + "/src", sys.argv[1]]
src = pathlib.Path(sys.argv[1], "src/trader_domain/brain_records.py").read_text(encoding="utf-8")
head = "    request_id: RequestId\n    cycle_id: CycleId\n    episode_id: EpisodeId | None\n    symbol: PackSymbol | None\n    role: Role\n    purpose: CallPurpose\n    round_no: RoundNo\n    attempt: AttemptNo\n    output_schema_id: SchemaId\n    provider_id: ProviderId\n"
assert src.count(head) == 1
cfg = '    model_config = ConfigDict(frozen=True, extra="ignore", strict=True, allow_inf_nan=False, hide_input_in_errors=True)\n'
mod = types.ModuleType("trader_domain.brain_records"); mod.__file__ = "mutant"
sys.modules["trader_domain.brain_records"] = mod
exec(compile(src.replace(head, cfg + head), "rm23", "exec"), mod.__dict__)
from tests.unit.brain.test_records import BEGIN
from trader_domain.canonical_json import canonical_bytes, canonical_sha256
body = json.loads(canonical_bytes(BEGIN.body()))
body["binding"]["note"] = "x"
prev = mod.GENESIS_HASH
line = canonical_bytes({"prev_hash": prev, "record": body,
                        "record_hash": canonical_sha256({"prev_hash": prev, "record": body})})
print("model accepts nested extra:", mod.CallAttemptRecord.model_validate_json(canonical_bytes(body)) == BEGIN)
try:
    mod.read_entry(line); print("read_entry ACCEPTED forged line")
except mod.ChainError as e:
    print("read_entry refused:", e.fault.value)
