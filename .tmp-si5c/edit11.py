from pathlib import Path


def edit(path: str, pairs: list[tuple[str, str]]) -> None:
    p = Path(path)
    s = p.read_text(encoding="utf-8")
    for old, new in pairs:
        assert s.count(old) >= 1, (path, old[:80])
        s = s.replace(old, new)
    p.write_text(s, encoding="utf-8", newline="\n")


LAZY = "  # noqa: PLC0415 - crypto loads only at an operation boundary (frozen boundary test)"

# --- peerauth.py: cryptography only inside the operations ---------------------------------
edit(
    "src/trader_safebox/gate/peerauth.py",
    [
        (
            "from cryptography.exceptions import InvalidSignature\n"
            "from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey\n"
            "from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat\n\n",
            "",
        ),
        (
            "def fingerprint8(key_hex: str) -> str:",
            "def _new_key() -> tuple[bytes, bytes]:\n"
            '    """A fresh Ed25519 pair: (raw private 32 bytes, raw public 32 bytes)."""\n'
            f"    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey{LAZY}\n"
            f"    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat{LAZY}\n\n"
            "    private = Ed25519PrivateKey.generate()\n"
            "    public = private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)\n"
            "    return private.private_bytes_raw(), public\n\n\n"
            "def _sign(private_key: bytes, message: bytes) -> bytes:\n"
            f"    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey{LAZY}\n\n"
            "    return Ed25519PrivateKey.from_private_bytes(private_key).sign(message)\n\n\n"
            "def _verified(public_key: bytes, signature: bytes, message: bytes) -> bool:\n"
            f"    from cryptography.exceptions import InvalidSignature{LAZY}\n"
            f"    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey{LAZY}\n\n"
            "    try:\n"
            "        Ed25519PublicKey.from_public_bytes(public_key).verify(signature, message)\n"
            "    except (InvalidSignature, ValueError):\n"
            "        return False\n"
            "    return True\n\n\n"
            "def fingerprint8(key_hex: str) -> str:",
        ),
        (
            "        private = Ed25519PrivateKey.generate()\n"
            "        raw = private.private_bytes_raw()\n",
            "        raw, public = _new_key()\n",
        ),
        (
            "        public = private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)\n"
            "        entries[peer_id] = public.hex()\n",
            "        entries[peer_id] = public.hex()\n",
        ),
        (
            "    signer = Ed25519PrivateKey.from_private_bytes(private_key)\n"
            "    signature = signer.sign(_message(nonce, path, peer_id))\n",
            "    signature = _sign(private_key, _message(nonce, path, peer_id))\n",
        ),
        (
            "    try:\n"
            "        Ed25519PublicKey.from_public_bytes(bytes.fromhex(key)).verify(\n"
            "            data[1 + data[0] :], _message(nonce, path, peer_id)\n"
            "        )\n"
            "    except InvalidSignature:\n"
            "        raise PeerAuthError(\"hello refused\") from None\n",
            "    if not _verified(bytes.fromhex(key), data[1 + data[0] :], _message(nonce, path, peer_id)):\n"
            "        raise PeerAuthError(\"hello refused\")\n",
        ),
        (
            "    try:\n"
            "        Ed25519PublicKey.from_public_bytes(approval_key).verify(\n"
            "            bytes.fromhex(signature), _canonical(statement)\n"
            "        )\n"
            "    except (InvalidSignature, ValueError):\n"
            "        raise PeerPinsError(\"bad signature\") from None\n",
            "    if type(approval_key) is not bytes or not _verified(\n"
            "        approval_key, bytes.fromhex(signature), _canonical(statement)\n"
            "    ):\n"
            "        raise PeerPinsError(\"bad signature\")\n",
        ),
    ],
)

# --- portal.py ---------------------------------------------------------------------------
edit(
    "src/trader_safebox/gate/portal.py",
    [
        (
            "from collections.abc import Mapping\nfrom dataclasses import dataclass\nfrom typing import Final\n\n"
            "from cryptography import x509\n"
            "from cryptography.hazmat.primitives import hashes, serialization\n"
            "from cryptography.hazmat.primitives.asymmetric import ec\n"
            "from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID\n\n",
            "from collections.abc import Mapping\nfrom dataclasses import dataclass\nfrom typing import TYPE_CHECKING, Final\n\n",
        ),
        (
            "from trader_safebox.vault.clock import Clock\n",
            "from trader_safebox.vault.clock import Clock\n\n"
            "if TYPE_CHECKING:\n"
            "    from cryptography import x509\n"
            "    from cryptography.hazmat.primitives.asymmetric import ec\n",
        ),
        (
            'PORTAL_IP: Final = ipaddress.IPv4Address("172.31.0.2")\n',
            'PORTAL_IP: Final = ipaddress.IPv4Address("172.31.0.2")\n',
        ),
        (
            "    key: ec.EllipticCurvePrivateKey\n    certificate: x509.Certificate\n",
            '    key: "ec.EllipticCurvePrivateKey"\n    certificate: "x509.Certificate"\n',
        ),
        (
            "def _csr_key(csr_pem: str) -> ec.EllipticCurvePublicKey:\n",
            'def _csr_key(csr_pem: str) -> "ec.EllipticCurvePublicKey":\n'
            f"    from cryptography import x509{LAZY}\n"
            f"    from cryptography.hazmat.primitives.asymmetric import ec{LAZY}\n\n",
        ),
        (
            "    key = _csr_key(csr_pem)\n",
            f"    from cryptography import x509{LAZY}\n"
            f"    from cryptography.hazmat.primitives import hashes, serialization{LAZY}\n"
            f"    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID{LAZY}\n\n"
            "    key = _csr_key(csr_pem)\n",
        ),
    ],
)

# --- bench.py ----------------------------------------------------------------------------
edit(
    "src/trader_safebox/gate/bench.py",
    [
        ("from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey\n\n", ""),
        (
            "        self._ed25519 = Ed25519PrivateKey.generate()\n",
            f"        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey{LAZY}\n\n"
            "        self._ed25519 = Ed25519PrivateKey.generate()\n",
        ),
        (
            "    journal = Journal(directory / \"journal\", boot_id=BENCH_BOOT, clock=the_clock)\n",
            "    (directory / \"journal\").mkdir(mode=0o700, exist_ok=True)\n"
            "    journal = Journal(directory / \"journal\", boot_id=BENCH_BOOT, clock=the_clock)\n",
        ),
    ],
)

# --- tests -------------------------------------------------------------------------------
edit(
    "tests/safebox/gate/test_admission.py",
    [
        (
            '@pytest.mark.parametrize("mode", ["key", "tls", "PA-2", "PA-3", "", None, True])\n'
            "def test_unsupported_modes_are_refused_without_a_fallback(mode: object) -> None:\n"
            '    with pytest.raises(AdmissionError, match="unsupported peer authentication"):\n'
            '        Admission("sbox.sock", peer_auth=cast("str", mode))\n',
            '@pytest.mark.parametrize("mode", ["tls", "PA-2", "PA-3", "KEY", "", None, True])\n'
            "def test_unsupported_modes_are_refused_without_a_fallback(mode: object) -> None:\n"
            '    with pytest.raises(AdmissionError, match="unsupported peer authentication"):\n'
            '        Admission("sbox.sock", peer_auth=cast("str", mode))\n\n\n'
            "def test_the_key_mode_never_starts_without_its_pin_table_and_socket_path() -> None:\n"
            "    \"\"\"PA-2 (si-design 4.4) is the image switch's second mode: never a fallback.\"\"\"\n"
            '    with pytest.raises(AdmissionError, match="PA-2 needs the pin table"):\n'
            '        Admission("sbox.sock", peer_auth="key")\n',
        ),
    ],
)
edit(
    "tests/safebox/gate/test_si5c_system.py",
    [
        (
            'def address() -> str:\n    return "\\0si5-peer-" + os.urandom(8).hex()\n',
            'def address() -> str:\n    return "\\0si5-peer-" + uuid.uuid4().hex  # the uid fixture\'s target form\n',
        ),
        ("import time\n", "import uuid\n"),
        (
            "    try:\n        assert child.stdout is not None\n",
            "    assert child.stdout is not None\n    try:\n",
        ),
        (
            "        if child.poll() is None:\n            child.kill()\n            child.wait(10)\n",
            "        if child.poll() is None:\n            child.kill()\n            child.wait(10)\n"
            "        child.stdout.close()\n",
        ),
    ],
)
edit(
    "tests/safebox/gate/test_web_pins_leaf.py",
    [
        (
            '    for role in ("portal", "core", "deploy"):\n'
            '        peer, lease = lease_for("sbox.sock", role)\n'
            "        with pytest.raises(AdmissionError):\n"
            '            lease.require_verb("tls.portal_leaf")\n'
            "        peer.close()\n",
            '    for role in ("portal", "core", "deploy"):\n'
            '        peer, lease = lease_for("sbox.sock", role)\n'
            "        with pytest.raises(AdmissionError):\n"
            '            lease.require_verb("tls.portal_leaf")\n'
            "        lease.close()\n"
            "        peer.close()\n",
        ),
        (
            "    decoder.decode_array(data, (\"symbols\",), frozenset({\"symbol\"}), pause=pause)\n"
            "    assert held, \"the decoder never yielded\"\n"
            "    assert max(held) < 5_000_000  # each GIL hold is bounded (PC2-12), far below a json.loads\n",
            "    decoder.decode_array(data, (\"symbols\",), frozenset({\"symbol\"}), pause=pause)\n"
            "    assert len(held) > 10, \"the decoder never yielded\"\n"
            "    # The first interval holds the plan's gc.collect before a reload; every later one is\n"
            "    # pure decoding between two yields: each GIL hold stays bounded (PC2-12).\n"
            "    assert max(held[1:]) < 5_000_000\n",
        ),
    ],
)
print("ok")
