import base64, hashlib, json
fields = {"v": 1, "strategy_version_id": "brk_vol@v1.2#9f3a1c22", "book": "PAPER", "symbol": "BTCUSDT", "action": "ENTER_LONG", "trade_ref": "NEW", "target_ref": "NONE", "trigger_ref": "opp_01JC0000000000000000000000", "leg": 0}
text = json.dumps(fields, sort_keys=True, separators=(",", ":"))
print(text)
digest = hashlib.sha256(text.encode("ascii")).digest()
rfc = base64.b32encode(digest).decode("ascii").rstrip("=")
cro = rfc.translate(str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ234567", "0123456789ABCDEFGHJKMNPQRSTVWXYZ"))
print("ti_" + cro[:26], hashlib.sha256(text.encode()).hexdigest())
from trader_domain.risk_intent import IntentKey, trade_intent_id
k = IntentKey.model_validate({k: v for k, v in fields.items() if k != "v"})
print(trade_intent_id(k))
