"""Exact STATUS and distinct HUMAN ACCOUNTOP rows; no TCP or caller role authority."""

import ast
from pathlib import Path

from tests.architecture.rules.scope_brain import BRAIN_PLAN, EARLY_BRAIN_GRANTS

SRC_ROOT = Path(__file__).resolve().parents[2] / "src"


def test_current_status_has_only_its_exact_named_local_network_rows() -> None:
    paths = {
        "src/trader/sys/service/brain_status_rpc.py",
        "src/trader/sys/service/brain_status_framing.py",
        "src/trader/sys/service/brain_status_listener.py",
    }
    rows = tuple(row for row in EARLY_BRAIN_GRANTS if row.path in paths)
    assert [(row.path, row.rule, row.detail) for row in rows] == [
        ("src/trader/sys/service/brain_status_rpc.py", "SCOPE-NET", "imports socket"),
        ("src/trader/sys/service/brain_status_rpc.py", "SCOPE-NET", "calls sock_accept"),
        ("src/trader/sys/service/brain_status_rpc.py", "SCOPE-NET", "calls sock_sendall"),
        ("src/trader/sys/service/brain_status_framing.py", "SCOPE-NET", "imports socket"),
        ("src/trader/sys/service/brain_status_listener.py", "SCOPE-NET", "imports socket"),
    ]
    assert all(
        row.document == BRAIN_PLAN + " AMENDMENT 6; B6/B7 STATUS and distinct HUMAN ACCOUNTOP"
        for row in rows
    )


def test_current_status_keeps_fixed_kernel_roles_and_local_socket_family() -> None:
    source = (SRC_ROOT / "trader/sys/service/brain_status_rpc.py").read_text(encoding="utf-8")
    parsed = ast.parse(source)
    roles = next(
        node.value
        for node in parsed.body
        if isinstance(node, ast.Assign)
        and isinstance(node.targets[0], ast.Tuple)
        and [elt.id for elt in node.targets[0].elts if isinstance(elt, ast.Name)]
        == ["_CORE_UID", "_ATTESTD_UID"]
    )
    assert ast.literal_eval(roles) == (1001, 1120)
    attributes = {node.attr for node in ast.walk(parsed) if isinstance(node, ast.Attribute)}
    assert {"AF_UNIX", "SO_TYPE", "SOCK_STREAM", "SO_ACCEPTCONN"} <= attributes
    assert not {"AF_INET", "AF_INET6"} & attributes
