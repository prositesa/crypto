"""Installed-package/builtin proof only; no product import or implementation."""
import contextlib
import hashlib
import inspect
import io
import json
import os
from pathlib import Path
import platform
import sys
from types import MappingProxyType
import warnings

import pydantic
from pydantic import BaseModel, ConfigDict, Field

assert platform.python_version() == "3.14.8" and platform.machine() == "x86_64"
assert os.getuid() == os.getgid() == 1000 and os.path.expanduser("~") == "/home/tester"
assert not any(n == "trader" or n.startswith(("trader.", "trader_")) for n in sys.modules)
CANARY = "PUBLIC_SYNTHETIC_SNAPSHOT_CANARY_01a16039"


class Child(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid", hide_input_in_errors=True)
    score: int = Field(ge=0, le=10)


class Parent(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid", hide_input_in_errors=True)
    child: Child
    label: str


def attempt(action):
    out, err = io.StringIO(), io.StringIO()
    error = None
    result = None
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            result = action()
        except Exception as offered:
            error = offered
    row = {"exception_type": type(error).__name__ if error is not None else None,
           "stdout_chars": len(out.getvalue()), "stderr_chars": len(err.getvalue()),
           "warnings": len(caught), "warning_contains_canary": any(CANARY in str(w.message) for w in caught),
           "exception_text_contains_canary": error is not None and CANARY in str(error)}
    return result, row


original = Parent(child=Child(score=3), label="synthetic")
tree = original.model_dump(mode="python", warnings="error")
detached = Parent.model_validate(tree, strict=True)
assert type(tree) is dict and type(tree["child"]) is dict
assert detached is not original and detached.child is not original.child
object.__setattr__(original.child, "score", 4)
assert detached.child.score == 3
valid = {"dump_is_native_nested_dict": True, "fully_detached_root_and_child": True,
         "source_mutation_does_not_change_snapshot": True}

object.__setattr__(original.child, "score", 11)
direct = Parent.model_validate(original, strict=True)
known_fields = Parent.model_validate({"child": original.child, "label": original.label}, strict=True)
assert direct.child.score == known_fields.child.score == 11
plain = original.model_dump(mode="python", warnings="error")
_, domain = attempt(lambda: Parent.model_validate(plain, strict=True))
assert domain["exception_type"] == "ValidationError" and not domain["warnings"]
domain.update({"dump_alone_did_not_check_domain": plain["child"]["score"] == 11,
               "native_model_instance_revalidation_kept_bad_nested": True,
               "known_field_dict_with_nested_model_kept_bad_nested": True})

object.__setattr__(original.child, "score", CANARY)
_, quiet = attempt(lambda: original.model_dump(mode="python", warnings="error"))
_, default = attempt(lambda: original.model_dump(mode="python"))
assert quiet["exception_type"] == "PydanticSerializationError"
assert quiet["warnings"] == quiet["stdout_chars"] == quiet["stderr_chars"] == 0
assert default["warnings"] >= 1 and default["warning_contains_canary"]

effects = []
class Foreign:
    def __repr__(self):
        effects.append("foreign-repr")
        return CANARY

object.__setattr__(original.child, "score", Foreign())
_, foreign = attempt(lambda: original.model_dump(mode="python", warnings="error"))
foreign["effects_during_dump_and_error_rendering"] = list(effects)
assert foreign["stdout_chars"] == foreign["stderr_chars"] == foreign["warnings"] == 0

backing_effects = []
class ForeignMapping:
    def __getitem__(self, item):
        backing_effects.append("foreign-getitem")
        return "synthetic"
    def __iter__(self):
        backing_effects.append("foreign-iter")
        return iter(("name",))
    def __len__(self):
        backing_effects.append("foreign-len")
        return 1
    def items(self):
        backing_effects.append("foreign-items")
        return (("name", "synthetic"),)
proxy = MappingProxyType(ForeignMapping())
assert type(proxy) is MappingProxyType and list(proxy.items()) == [("name", "synthetic")]
assert backing_effects == ["foreign-items"]

sourcepath = Path(inspect.getfile(BaseModel))
method_source = inspect.getsource(BaseModel.model_dump)
assert 'warnings=warnings' in method_source
proof = {"scope": "BUILTIN_AND_INSTALLED_PYDANTIC_ONLY_NO_PRODUCT_IMPORT_OR_EXECUTION",
         "python": sys.version, "machine": platform.machine(), "uid": os.getuid(),
         "home": os.path.expanduser("~"), "pydantic_version": pydantic.__version__,
         "model_dump_signature": str(inspect.signature(BaseModel.model_dump)),
         "pydantic_source": {"path": str(sourcepath), "sha256": hashlib.sha256(sourcepath.read_bytes()).hexdigest(),
                             "method_sha256": hashlib.sha256(method_source.encode()).hexdigest()},
         "valid_snapshot": valid, "domain_mutation": domain, "wrong_type_warnings_error": quiet,
         "wrong_type_default_warning": default, "foreign_value": foreign,
         "exact_mappingproxy_can_have_foreign_backing": backing_effects,
         "product_imports": [n for n in sys.modules if n == "trader" or n.startswith(("trader.", "trader_"))],
         "limits": "Synthetic library protocol only. warnings=error prevents emitted serializationwarning, not creation of exceptiontext or foreignrepr effects. No arbitrary Python isolation, boundedmodelallocation, productionPack behavior, schema, account/network/model/READY proof."}
assert not proof["product_imports"]
print("PACK_SNAPSHOT_API_PROOF " + json.dumps(proof, sort_keys=True))
