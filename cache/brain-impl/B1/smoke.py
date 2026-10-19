import sys, warnings
warnings.simplefilter("error")
sys.path.insert(0, r"C:/Users/NSDAA/CRYPTO-brain/src")
import trader_domain
print(trader_domain.__file__)
from decimal import Decimal
from trader_domain.canonical_json import canonical_bytes, content_id, crockford_base32, loads_strict, nesting_depth
from trader_domain.brain_ids import *
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain import brain_wire as w
print(canonical_bytes({"b": [1, Decimal("1.50"), "é", None, True], "a": Role.BULL}))
c = cycle_id_of(1792000800000)
print(c)
e = episode_id_of(c, "BTCUSDT")
d = decision_id_of(e)
p = prediction_id_of(c, "BTCUSDT", ProviderId.CLAUDE_CLI, "claude-sonnet-4-5", Role.FORECASTER)
l = label_id_of(p, 3600, 1)
r = request_id_of(c, Role.FORECASTER, ProviderId.CLAUDE_CLI, 0)
print(e, d, p, l, r)
sha = "a" * 64
req = w.BrainCallRequest(request_id=r, cycle_id=c, role=Role.FORECASTER, purpose=w.CallPurpose.DECISION,
    output_schema_id="brain.forecast.v1", pack_sha256=sha, pack_ref=pack_ref_of(sha), system_text="sys",
    user_text="user", model_id="claude-sonnet-4-5", account_id="acc_01JABCDEFGHJKMNPQRSTVWXYZ0", deadline_utc_ns=10)
f = w.encode_frame(w.LinkFrame(w.LinkVerb.CALL_REQUEST, req))
print(f)
back = w.decode_frame(f, accept=w.LINK_VERBS_TO_RUNNER)
print(back == w.LinkFrame(w.LinkVerb.CALL_REQUEST, req))
import hashlib
out = '{"ok":true}'
res = w.BrainCallResult(request_id=r, outcome=w.CallOutcome.OK, reason=None, detail_code=None, provider_id=ProviderId.CLAUDE_CLI,
  account_id="acc_01JABCDEFGHJKMNPQRSTVWXYZ0", model="m", model_reported=None, cli_version="2.1.292", output_json=out,
  output_sha256=hashlib.sha256(out.encode()).hexdigest(), started_utc_ns=1, received_utc_ns=2, latency_ms=1,
  usage=w.CallUsage(input_tokens=1, cached_input_tokens=None, output_tokens=2, reasoning_tokens=None, cost_usd_estimate=Decimal("0.0120")),
  exit_code=0, signal=None, stderr_sha256=None, quota_until_utc_ns=None, lockdown_ok=True)
f2 = w.encode_frame(w.LinkFrame(w.LinkVerb.CALL_RESULT, res))
print(f2)
print(w.decode_frame(f2, accept=w.LINK_VERBS_TO_CORE).body == res)
try:
    w.decode_frame(f2, accept=w.LINK_VERBS_TO_RUNNER)
except w.FrameError as x:
    print("refused", x.fault, x)
code = w.SignInCode(session_id="sgn_" + "0"*26, code="SECRETCODE123")
print(repr(code))
try:
    w.SignInCode(session_id="sgn_" + "0"*26, code="short")
except Exception as x:
    print(type(x).__name__, x)
print(nesting_depth("[" * 10000 + "]" * 10000))
try:
    loads_strict(b"[" * 10000 + b"]" * 10000)
except Exception as x:
    print(type(x).__name__, x)
print([ (r.value, r.state_effect.value, r.ntc_name) for r in w.BrainReason][:3])
