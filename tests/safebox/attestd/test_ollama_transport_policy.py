"""Optional local DATA is validated without changing attestd's transport outputs."""

from dataclasses import asdict

import pytest

from tests.safebox.attestd.test_transport_policy import _DATA, _NAMES, _document
from trader_safebox.attestd import transport_policy as policy

_LOCAL: dict[str, int] = {
    "num_thread": 3,
    "num_ctx": 8192,
    "num_predict": 512,
    "timeout_s": 120,
    "max_response_bytes": 131072,
}


def test_optional_local_data_preserves_existing_ten_decoded_fields_and_budget_abi() -> None:
    decoded = policy.decode(_document(ollama_local_limits=_LOCAL))
    assert asdict(decoded) == {name: _DATA[name] for name in _NAMES}
    assert asdict(policy.decode(_document())) == asdict(decoded)
    assert tuple(policy.AttestdBudgets.__dataclass_fields__) == (
        "frame_timeout_ms",
        "helper_cleanup_timeout_ms",
        "policy_sha256",
    )


@pytest.mark.parametrize("field", tuple(_LOCAL))
def test_each_missing_local_field_refuses_without_defaulting(field: str) -> None:
    values = dict(_LOCAL)
    del values[field]
    with pytest.raises(policy.RuntimePolicyError) as refused:
        policy.decode(_document(ollama_local_limits=values))
    assert refused.value.args == ("RUNTIME_POLICY_SCHEMA_REFUSED",)


@pytest.mark.parametrize(
    ("field", "low", "high"),
    [
        ("num_thread", 1, 16),
        ("num_ctx", 1, 131072),
        ("num_predict", 1, 32768),
        ("timeout_s", 60, 900),
        ("max_response_bytes", 1, 4194304),
    ],
)
def test_local_strict_types_and_existing_engineering_bounds(
    field: str, low: int, high: int
) -> None:
    for valid in (low, high):
        assert asdict(policy.decode(_document(ollama_local_limits={**_LOCAL, field: valid}))) == {
            name: _DATA[name] for name in _NAMES
        }
    for invalid in (low - 1, high + 1, True, False, None, "1", 1.0):
        with pytest.raises(policy.RuntimePolicyError) as refused:
            policy.decode(_document(ollama_local_limits={**_LOCAL, field: invalid}))
        assert refused.value.args == ("RUNTIME_POLICY_VALUE_REFUSED",)


@pytest.mark.parametrize("value", [None, True, [], {}, {**_LOCAL, "model": "caller"}])
def test_partial_nonobject_or_authority_fields_refuse(value: object) -> None:
    with pytest.raises(policy.RuntimePolicyError) as refused:
        policy.decode(_document(ollama_local_limits=value))
    assert refused.value.args == ("RUNTIME_POLICY_SCHEMA_REFUSED",)


def test_local_duplicate_and_noncanonical_bytes_remain_refused() -> None:
    original = _document(ollama_local_limits=_LOCAL)
    duplicate = original.replace(b'"num_thread":3', b'"num_thread":3,"num_thread":3')
    for data in (duplicate, b" " + original, original.rstrip(b"\n")):
        with pytest.raises(policy.RuntimePolicyError) as refused:
            policy.decode(data)
        assert refused.value.args == ("RUNTIME_POLICY_SCHEMA_REFUSED",)
