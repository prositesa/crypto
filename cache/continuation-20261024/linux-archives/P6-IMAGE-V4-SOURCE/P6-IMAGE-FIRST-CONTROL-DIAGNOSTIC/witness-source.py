"""One original ROOT control, with bounded synthetic-fixture failure fields only.

ROOT passes these exact bytes as the pinned native Python -I -c argument using
its existing same-image user0 ContainerSpec. This is not a product backend,
fixture repair, ordinary pytest replay, or a replacement root16 acceptance run.
"""

import hashlib
import importlib
import json
import os
import shutil
import sys
from pathlib import Path

TEST_SHA256 = "3492895bca7b7efbfb8d623302499bc0dd239c7b9c59485ff9d8e36106968085"
HELPER_SHA256 = "1e00ebf3cb8a516d9b808e6dc00adab9af3849f3936ae237aa5eaa9677de0b32"
PREFIX_BYTES = 2048
PACKET_BYTES = 32768


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _text(value):
    # Only the pinned synthetic CLI's collected stdout/stderr, never arbitrary objects.
    assert type(value) is str
    raw = value.encode("utf-8", errors="replace")
    return {
        "prefix": raw[:PREFIX_BYTES].decode("utf-8", errors="replace"),
        "total_utf8_bytes": len(raw),
        "truncated": len(raw) > PREFIX_BYTES,
    }


def _emit_failure(error, captured):
    native = None
    client = None
    if captured:
        result, report = captured[0]
        if result is not None:
            status = result.wait_status
            assert type(status) is int
            reasons = {"EXITED", "RSS_LIMIT", "TIMEOUT", "CANCELLED", "DISCONNECTED", "INVALID_CONTROL"}
            native = {
                "reason": result.reason if result.reason in reasons else "UNEXPECTED_REASON",
                "wait_status": status,
                "exit_code": os.waitstatus_to_exitcode(status),
            }
        client = {
            "ok": report.ok,
            "stdio_received": report.stdio_received,
            "stdout": _text(report.stdout),
            "stderr": _text(report.stderr),
        }
    packet = {
        "schema": "image-first-control-diagnostic-v1",
        "status": "FIRST_CONTROL_DIAGNOSTIC_FAILURE",
        "control": "original_unicode_comm_native_then_inspect",
        "exception_type": type(error).__name__[:120],
        "captured_actual_calls": len(captured),
        "native": native,
        "synthetic_client": client,
        "source_test_sha256": TEST_SHA256,
        "source_helper_sha256": HELPER_SHA256,
        "full_IMAGE_or_root16_accepted": False,
    }
    encoded = json.dumps(packet, ensure_ascii=True, allow_nan=False, separators=(",", ":")).encode("utf-8")
    assert len(encoded) <= PACKET_BYTES
    print("IMAGE-FIRST-CONTROL-DIAGNOSTIC " + encoded.decode("utf-8"), file=sys.stderr, flush=True)


def main():
    sys.path[:0] = ["/src", "/src/src"]
    module = importlib.import_module("tests.unit.deploy.test_brain_spawn_helper")
    assert Path(module.__file__).resolve() == Path("/src/tests/unit/deploy/test_brain_spawn_helper.py")
    assert _sha(module.__file__) == TEST_SHA256
    assert _sha(module.helper.__file__) == HELPER_SHA256
    original = module._run_native
    assert original.__code__.co_filename == module.__file__
    captured = []
    fixture = None

    def observe(fixture_arg, mode, *, uid=1120, held=False):
        assert mode == "inspect" and uid == 1120 and held is False
        assert not captured, "first-control diagnostic cannot execute a second native call"
        value = original(fixture_arg, mode, uid=uid, held=held)
        captured.append(value)
        return value

    module._run_native = observe
    try:
        fixture = module._root_fixture()
        # V4 itself performs a real protected import; no __file__ or UID spoofing.
        assert _sha(module.helper.__file__) == HELPER_SHA256
        module._unicode_comm_native(fixture)
        assert len(captured) == 1
    except BaseException as error:
        _emit_failure(error, captured)
        raise
    else:
        # A pass here is bounded nonreproduction, never proof of the original cause.
        print('{"status":"FIRST_CONTROL_NONREPRODUCTION_ONLY","full_IMAGE_or_root16_accepted":false}', flush=True)
    finally:
        module._run_native = original
        if fixture is not None:
            assert fixture.root.parent == Path("/run")
            assert fixture.root.name.startswith("brain-image-fixture-")
            shutil.rmtree(fixture.root)


if __name__ == "__main__":
    main()
