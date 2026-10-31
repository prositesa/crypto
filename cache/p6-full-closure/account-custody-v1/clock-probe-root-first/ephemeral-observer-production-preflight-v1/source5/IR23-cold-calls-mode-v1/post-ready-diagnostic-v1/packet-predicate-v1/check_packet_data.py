"""Finite pure DATA checks for the closed metadata schema, never capture/native facts."""

import ast
import copy
import hashlib
import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main():
    spec = importlib.util.spec_from_file_location(
        "packet_schema_DATA_only", HERE / "packet_helper.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    judge = module.packet_predicate_judge
    fields = {
        "ancillary_empty",
        "payload_empty",
        "payload_within_cap",
        "flags_zero",
        "flags_only_cmsg_cloexec",
        "msg_trunc",
        "msg_ctrunc",
        "unknown_flag_bits",
    }
    good = {
        "state": "OBSERVED",
        "predicates": {
            "ancillary_empty": True,
            "payload_empty": False,
            "payload_within_cap": True,
            "flags_zero": True,
            "flags_only_cmsg_cloexec": False,
            "msg_trunc": False,
            "msg_ctrunc": False,
            "unknown_flag_bits": False,
        },
    }
    alternate = copy.deepcopy(good)
    alternate["predicates"]["flags_zero"] = False
    alternate["predicates"]["flags_only_cmsg_cloexec"] = True
    positive = [good, alternate, {"state": "UNAVAILABLE", "predicates": None}]
    assert all(judge(row) for row in positive)
    negative = []
    for field in fields:
        for wrong in (0, 1, "false", None):
            row = copy.deepcopy(good)
            row["predicates"][field] = wrong
            negative.append(row)
        row = copy.deepcopy(good)
        del row["predicates"][field]
        negative.append(row)
    for extra, value in (
        ("payload_length", 0),
        ("flags", 0),
        ("ancillary_count", 0),
        ("raw", "DATA"),
        ("address", None),
    ):
        row = copy.deepcopy(good)
        row["predicates"][extra] = value
        negative.append(row)
    for key in ("state", "predicates"):
        row = copy.deepcopy(good)
        del row[key]
        negative.append(row)
    negative.extend(
        [
            None,
            [],
            True,
            0,
            {"state": "UNKNOWN", "predicates": None},
            {"state": "OBSERVED", "predicates": None},
            {"state": "OBSERVED", "predicates": []},
            {"state": "UNAVAILABLE", "predicates": good["predicates"]},
            {**good, "extra": False},
        ]
    )
    assert all(not judge(row) for row in negative)
    tree = ast.parse((HERE / "packet_helper.py").read_text(encoding="utf-8"))
    capture = next(
        n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "packet_predicates"
    )
    reads = [
        n
        for n in ast.walk(capture)
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and isinstance(n.func.value, ast.Name)
        and n.func.value.id == "local"
        and n.func.attr == "get"
    ]
    assert len(reads) == 3 and {ast.literal_eval(n.args[0]) for n in reads} == {
        "raw",
        "rights",
        "flags",
    }
    assert sum(isinstance(n, ast.Attribute) and n.attr == "f_locals" for n in ast.walk(tree)) == 1
    forbidden = {"settrace", "setprofile", "recv", "recvmsg", "send", "sendmsg", "getuid", "getpid"}
    assert not any(
        isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in forbidden
        for n in ast.walk(tree)
    )
    assert not any(
        isinstance(n, ast.Attribute) and n.attr in {"args", "__context__", "__cause__"}
        for n in ast.walk(capture)
    )
    assert not any(
        isinstance(n, ast.Call)
        and isinstance(n.func, ast.Name)
        and n.func.id in {"locals", "vars", "repr", "str"}
        for n in ast.walk(tree)
    )
    proof = {
        "state": "CLOSED_PACKET_METADATA_SCHEMA_DATA_ONLY",
        "positive_schema_cases": len(positive),
        "negative_schema_cases": len(negative),
        "fields": sorted(fields),
        "source_helper_sha256": hashlib.sha256(
            (HERE / "packet_helper.py").read_bytes()
        ).hexdigest(),
        "capture_NOT_executed": True,
        "nativefacts_mocked": False,
        "exact_only_three_known_local_gets": True,
        "no_generic_locals_enumeration_or_dump": True,
        "no_trace_second_receive_payload_args_or_native_identity_access": True,
        "qualified": False,
    }
    (HERE / "DATA-schema-proof.json").write_bytes(
        (json.dumps(proof, indent=2) + "\n").encode("utf-8")
    )
    print(json.dumps(proof))


if __name__ == "__main__":
    main()
