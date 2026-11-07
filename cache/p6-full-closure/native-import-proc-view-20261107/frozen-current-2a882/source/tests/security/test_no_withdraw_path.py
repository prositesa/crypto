"""P5 E0 / AMD5: no withdrawal/transfer/spot escape in core builders or gate rows."""

import json

import pytest

from tests.architecture.rules.exec_static import forbidden_path, scan_forbidden_endpoints
from tests.architecture.rules.sources import label_of, parse_source, python_files, scan_text
from tests.conftest import PROJECT_ROOT
from tests.security.test_write_path_confinement import (
    allowlist_pairs,
    gate_pair_refused,
    refused_log_rows,
)


@pytest.mark.parametrize(
    "path",
    [
        "/sapi/v1/capital/withdraw/apply",
        "/sapi/v1/asset/transfer",
        "/v5/asset/withdraw/create",
        "/api/v5/asset/withdrawal",
        "/api/v5/finance/earn/subscribe",
        "/api/v5/users/subaccount/modify-apikey",
        "/derivatives/api/v3/withdrawal",
        "/fapi/v1/%77ithdrawal",
        "/sapi/v1/margin/loan",
    ],
)
def test_a_financial_escape_path_is_refused_in_source_and_in_egress_logs(path: str) -> None:
    assert forbidden_path(path, method="POST")
    assert scan_text(
        scan_forbidden_endpoints, f"path = {path!r}", "src/trader/execution/dispatch.py"
    )
    assert refused_log_rows([{"method": "POST", "path": path}]) == [0]


def test_the_readonly_permission_endpoint_is_not_a_sapi_write_exemption() -> None:
    path = "/sapi/v1/account/apiRestrictions"
    assert not forbidden_path(path, method="GET")
    assert all(forbidden_path(path, method=method) for method in ("POST", "PUT", "DELETE", None))
    assert forbidden_path("/sapi/v1/account/apiRestrictions/transfer", method="GET")


def test_real_source_and_every_safe_box_allow_list_hold_no_financial_escape() -> None:
    paths = python_files("src")
    assert paths
    findings = [
        row
        for path in paths
        for row in scan_forbidden_endpoints(
            parse_source(path.read_bytes(), label_of(path)), label_of(path)
        )
    ]
    assert findings == [], "\n".join(row.render() for row in findings)
    directory = PROJECT_ROOT / "src/trader_safebox/data/allowlist"
    files = sorted(directory.glob("*.json")) if directory.is_dir() else []
    for path in files:
        rows = allowlist_pairs(json.loads(path.read_text(encoding="utf-8")))
        assert not [
            (method, target) for method, target in rows if gate_pair_refused(method, target)
        ], path
