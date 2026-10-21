"""Only the original independent synthetic namespace fixture; no real store fixture."""

import secrets

import pytest


TEST_NAMESPACE_PREFIX = 'trader-test-'


NAMESPACE_RANDOM_BYTES = 8


@pytest.fixture
def test_namespace() -> str:
    """A fresh random namespace that no real entry can share."""
    return f'{TEST_NAMESPACE_PREFIX}{secrets.token_hex(NAMESPACE_RANDOM_BYTES)}'
