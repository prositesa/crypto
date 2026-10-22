"""CPython lifetime proof using synthetic classes only; no product imports."""
import hashlib
import json
import platform

PUBLIC_CANARY = "PUBLIC_SYNTHETIC_PRECALL_LIFETIME_CANARY_01a16039"
OWNER_FILE = "synthetic_context_owner.py"
CODE = '''
class OwnRefusal(ValueError):
    pass

def _refuse(code):
    raise OwnRefusal("synthetic context refused: " + code)

def _closed_check(owner, offered):
    try:
        if offered is True:
            return None, "OK"
        raise ValueError(owner.private["system_text"])
    except Exception:
        return "INPUT", None

def _closed_copy(owner, fail):
    try:
        if fail:
            raise ValueError(owner.private["user_text"])
        return None, dict(owner.private)
    except Exception:
        return "INPUT", None

class ExampleOwner:
    def __init__(self, canary):
        self.private = {"system_text": canary, "user_text": canary}

    def leaky(self, offered):
        try:
            raise ValueError(self.private["system_text"])
        except Exception:
            raise OwnRefusal("synthetic context refused: INPUT") from None

    def safe_validate(self, offered):
        code = answer = None
        try:
            code, answer = _closed_check(self, offered)
        finally:
            del self, offered
        if code is not None:
            _refuse(code)
        return answer

    def safe_outbound(self, fail):
        code = answer = None
        try:
            code, answer = _closed_copy(self, fail)
        finally:
            del self, fail
        if code is not None:
            _refuse(code)
        return answer
'''
namespace = {}
exec(compile(CODE, OWNER_FILE, "exec"), namespace)
ExampleOwner = namespace["ExampleOwner"]
OwnRefusal = namespace["OwnRefusal"]
owner = ExampleOwner(PUBLIC_CANARY)
original_private = owner.private
rows = []

try:
    owner.leaky(PUBLIC_CANARY)
except OwnRefusal as error:
    tb = error.__traceback__
    leaky_self = False
    while tb is not None:
        if tb.tb_frame.f_code.co_filename == OWNER_FILE and tb.tb_frame.f_code.co_name == "leaky":
            leaky_self = tb.tb_frame.f_locals.get("self") is owner
        tb = tb.tb_next
    assert leaky_self and error.__context__ is not None and error.__suppress_context__
    rows.append({"proof": "fixed_text_from_none_alone_retains_self_and_foreign_context", "pass": True})

for method, args in [(owner.safe_validate, (PUBLIC_CANARY,)), (owner.safe_outbound, (True,))]:
    try:
        method(*args)
    except OwnRefusal as error:
        assert str(error) == "synthetic context refused: INPUT"
        assert error.__context__ is None and error.__cause__ is None
        tb = error.__traceback__
        owned = []
        while tb is not None:
            frame = tb.tb_frame
            if frame.f_code.co_filename == OWNER_FILE:
                owned.append(frame.f_code.co_name)
                local = frame.f_locals
                assert "self" not in local and "offered" not in local and "fail" not in local
                assert all(value is not owner and value is not original_private for value in local.values())
                assert PUBLIC_CANARY not in repr(local)
            tb = tb.tb_next
        assert set(owned) == {method.__name__, "_refuse"}
        assert owner.private is original_private
        assert owner.private["system_text"] == PUBLIC_CANARY
        rows.append({"proof": method.__name__ + "_owned_frames_cleared_without_destroying_owner", "owned_frames": owned, "pass": True})
    else:
        raise AssertionError("synthetic rejection required")

assert owner.safe_validate(True) == "OK"
outbound = owner.safe_outbound(False)
assert outbound is not original_private and outbound == original_private
outbound["system_text"] = "different synthetic text"
assert original_private["system_text"] == PUBLIC_CANARY
rows.append({"proof": "owner_remains_reusable_and_outbound_copy_is_detached", "pass": True})
assert all(not name.startswith(("trader", "pydantic")) for name in __import__("sys").modules)
print(json.dumps({"status": "PASS", "python": platform.python_version(), "machine": platform.machine(), "product_imports": False, "pydantic_imports": False, "network_account_model_access": False, "synthetic_source_sha256": hashlib.sha256(CODE.encode()).hexdigest(), "rows": rows, "scope": "CPython exception lifetime only; not a product implementation or context/Pydantic validation proof. Caller frames and arbitrary Python introspection are outside this owned-frame contract."}, sort_keys=True))
