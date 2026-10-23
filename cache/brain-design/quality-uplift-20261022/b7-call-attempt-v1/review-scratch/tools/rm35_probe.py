"""Apply RM35 (or RM18) in memory to the candidate module text and show the replay consequence."""
import json, sys, types, importlib, pathlib
sys.path[:0] = [sys.argv[1] + "/src", sys.argv[1]]
src = pathlib.Path(sys.argv[1], "src/trader_domain/brain_records.py").read_text(encoding="utf-8")
old = ("        if self.stage is None or self.reason is None or self.handoff is None:\n")
new = ("        if self.stage is None or self.reason is None:\n")
old2 = "        if self.handoff is not HANDOFF_OF_STAGE[self.stage]:\n"
new2 = "        if self.handoff is not None and self.handoff is not HANDOFF_OF_STAGE[self.stage]:\n"
assert src.count(old) == 1 and src.count(old2) == 1
mod = types.ModuleType("trader_domain.brain_records")
mod.__file__ = "mutant"
sys.modules["trader_domain.brain_records"] = mod
exec(compile(src.replace(old, new).replace(old2, new2), "brain_records_rm35", "exec"), mod.__dict__)
from tests.unit.brain.test_records import BEGIN, R, S, refused  # noqa: E402  (built on the mutant)
from trader_domain.canonical_json import canonical_bytes
body = json.loads(canonical_bytes(refused(S.EXCHANGE, R.NO_RESPONSE).body()))
body["handoff"] = None
forged = mod.CallAttemptRecord.model_validate_json(canonical_bytes(body))
print("RM35 accepted EXCHANGE/NO_RESPONSE with handoff None:", forged.handoff)
print("RM35 replay:", [s.state.value for s in mod.attempt_states([BEGIN, forged])])
