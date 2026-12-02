"""A public vault reference remains ordinary generic configuration/path DATA."""

import pytest

from trader.config.secret_scan import looks_like_secret, redact_name, tree_has_secret


@pytest.mark.parametrize(
    "path",
    [
        "/data/vault",
        "/data/vault/unit-entry",
        "/data/vault.toml",
        "/data/vault_analytics",
        "/data/market",
        "/runs/one",
    ],
)
def test_prompt_only_protection_does_not_reclassify_generic_paths(path: str) -> None:
    assert looks_like_secret(path) is False
    assert tree_has_secret({"path": path}) is False
    assert redact_name(path) == path
