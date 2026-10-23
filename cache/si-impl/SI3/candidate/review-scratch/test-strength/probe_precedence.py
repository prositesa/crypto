"""Probe: refusal precedence on the composition seal paths and the envelope uint64 bound, on
the candidate bytes and on the two surviving mutants (in-memory module patch only)."""
import sys, os, types, importlib
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/si-impl/SI3/candidate/tree/src")
from trader_safebox.vault import composition, envelope, index_codec
from trader_safebox.vault.secret import Secret
from trader_safebox.vault.subkeys import Subkeys
import inspect, textwrap

def outcome(fn):
    try:
        fn(); return "RETURNED"
    except Exception as e:  # noqa: BLE001
        return type(e).__name__

calls = []
def nonce(n):
    calls.append(n); return b"\x00" * n

def entry_case():
    return composition.seal_entry_record(object(), "trader", "BAD NAME", Secret(b"abcdefgh"), nonce,
                                         created_utc_ns=0, updated_utc_ns=0)

def index_case():
    return composition.seal_index_file(object(), object(), -1, 0, nonce, expected_namespace="BAD NS!")

res = {"entry: bad subkeys + bad name (original)": outcome(entry_case),
       "index: bad subkeys + bad generation + bad namespace (original)": outcome(index_case)}
src = inspect.getsource(composition)
mut = src.replace("if held_keys is not None and type(value) is Secret and _callable(nonce_source):",
                  "if held_keys is not None or type(value) is Secret or _callable(nonce_source):")
assert mut != src
m = types.ModuleType("trader_safebox.vault.composition_mut"); m.__dict__["__name__"] = "trader_safebox.vault.composition_mut"
exec(compile(mut, "composition_mut", "exec"), m.__dict__)
res["entry: same inputs, mutant L175 And->Or"] = outcome(lambda: m.seal_entry_record(object(), "trader", "BAD NAME", Secret(b"abcdefgh"), nonce, created_utc_ns=0, updated_utc_ns=0))
src2 = src.replace("""            held_keys is not None
            and _uint64(generation)
            and _uint64(written_utc_ns)
            and _callable(nonce_source)""", """            held_keys is not None
            or _uint64(generation)
            or _uint64(written_utc_ns)
            or _callable(nonce_source)""")
assert src2 != src
m2 = types.ModuleType("trader_safebox.vault.composition_mut2")
exec(compile(src2, "composition_mut2", "exec"), m2.__dict__)
res["index: same inputs, mutant L112 And->Or"] = outcome(lambda: m2.seal_index_file(object(), object(), -1, 0, nonce, expected_namespace="BAD NS!"))
# envelope uint64 bound: does an out-of-range generation consume a nonce?
from trader_safebox.vault.vaultkey import VaultKey
from trader_safebox.vault import subkeys as sk
print({k: v for k, v in res.items()})
