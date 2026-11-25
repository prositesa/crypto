"""Decode the exact public source payload with real Linux standard libraries."""

from __future__ import annotations

# ruff: noqa: INP001, S101 -- One actual Linux codec/input-artifact conformance control.
import base64
import hashlib
import lzma
import sys
from pathlib import Path

EXPECTED_PROGRAM_SHA256 = "a59d34b0fda8f415a7a9d980efabdff1bdb4f4c8ed3f1d7b45dd59912cd39e03"
EXPECTED_ENCODED_SHA256 = "faf4c065498790cb2b050207b14aa115407912903283f8177741c7fa06b460f9"


def test_actual_encoded_payload_decodes_to_exact_full_utf8_program() -> None:
    assert sys.platform == "linux"
    here = Path(__file__).resolve().parent
    encoded = (here / "CODEC-CONTROL-PAYLOAD.b85.txt").read_bytes()
    original = (here / "CODEC-CONTROL-PROGRAM.py.txt").read_bytes()
    assert hashlib.sha256(encoded).hexdigest() == EXPECTED_ENCODED_SHA256
    assert hashlib.sha256(original).hexdigest() == EXPECTED_PROGRAM_SHA256
    decoded = lzma.decompress(base64.b85decode(encoded))
    assert decoded == original
    compile(decoded.decode("utf-8", errors="strict"), "<actual-public-native-payload>", "exec")
