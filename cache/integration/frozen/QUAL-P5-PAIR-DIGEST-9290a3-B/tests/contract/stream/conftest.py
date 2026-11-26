"""Fixtures of the stream transport contract: throw-away TLS material (the HTTP suite's helpers)."""

import pytest

from tests.contract.transport.tls_material import (
    TlsMaterial,
    loopback_names,
    make_ca,
    make_server_certificate,
    other_host_names,
)


@pytest.fixture(scope="session")
def tls_materials(tmp_path_factory: pytest.TempPathFactory) -> dict[str, TlsMaterial]:
    """``good`` (matches 127.0.0.1), ``wrong_host`` and ``other_ca`` certificate sets."""
    directory = tmp_path_factory.mktemp("stream-tls")
    good_ca = make_ca(directory, "good")
    other_ca = make_ca(directory, "other")
    return {
        "good": make_server_certificate(directory, "good", good_ca, loopback_names()),
        "wrong_host": make_server_certificate(directory, "wrong-host", good_ca, other_host_names()),
        "other_ca": make_server_certificate(directory, "other-ca", other_ca, loopback_names()),
    }
