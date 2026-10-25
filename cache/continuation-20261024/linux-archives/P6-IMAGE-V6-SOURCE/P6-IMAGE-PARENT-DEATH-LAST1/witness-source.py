"""Only the original failed final parent-death race control on pinned V6.

This is a one-control supplemental witness, not ROOT16 or full IMAGE acceptance.
ROOT uses its unchanged pinned component launcher, user0, same limits/image.
"""

import hashlib
import importlib
import json
import os
import shutil
import sys
from pathlib import Path

TEST_SHA256 = "be7e1c89fb969aff0464a5c2144b705981c92c54a2db77fe85d89c7e30f33b66"
HELPER_SHA256 = "1e00ebf3cb8a516d9b808e6dc00adab9af3849f3936ae237aa5eaa9677de0b32"
CONTROL = "actual_pre_setpriv_parent_death_race_no_target_exec"


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    assert sys.flags.optimize == 0, "original assertion oracles must be enabled"
    sys.path[:0] = ["/src", "/src/src"]
    module = importlib.import_module("tests.unit.deploy.test_brain_spawn_helper")
    assert Path(module.__file__).resolve() == Path("/src/tests/unit/deploy/test_brain_spawn_helper.py")
    assert _sha(module.__file__) == TEST_SHA256
    assert _sha(module.helper.__file__) == HELPER_SHA256
    original = module._reap_bounded
    assert original.__code__.co_filename == module.__file__
    observed = []
    fixture = None

    def observe(pid, fixture_arg):
        # Delegate original native wait/reap; never replace the status or condition.
        status = original(pid, fixture_arg)
        assert type(status) is int
        observed.append({"pid": pid, "wait_status": status, "exit_code": os.waitstatus_to_exitcode(status)})
        return status

    module._reap_bounded = observe
    try:
        fixture = module._root_fixture()
        assert _sha(module.helper.__file__) == HELPER_SHA256
        module._parent_death_native(fixture, race=True)
        assert len(observed) == 1
    except BaseException as error:
        packet = {
            "schema": "image-last-control-witness-v1",
            "status": "ROOT_LAST_CONTROL_FAILURE",
            "control": CONTROL,
            "exception_type": type(error).__name__[:120],
            "observed_original_native_reaps": observed,
            "full_root16_terminal_witness": False,
            "full_IMAGE_or_SF1_or_Phase6_accepted": False,
        }
        print(json.dumps(packet, ensure_ascii=True, allow_nan=False, separators=(",", ":")), file=sys.stderr, flush=True)
        raise
    finally:
        module._reap_bounded = original
        if fixture is not None:
            assert fixture.root.parent == Path("/run")
            assert fixture.root.name.startswith("brain-image-fixture-")
            shutil.rmtree(fixture.root)
    # Only this ONE original control returned through every assertion and cleanup.
    print(json.dumps({
        "schema": "image-last-control-witness-v1",
        "status": "ROOT_LAST_CONTROL_PASS",
        "controls": [CONTROL],
        "actual_control_count": 1,
        "observed_original_native_reaps": observed,
        "native_uid": os.geteuid(),
        "optimize": sys.flags.optimize,
        "source_test_sha256": TEST_SHA256,
        "source_helper_sha256": HELPER_SHA256,
        "full_root16_terminal_witness": False,
        "full_IMAGE_or_SF1_or_Phase6_accepted": False,
    }, ensure_ascii=True, allow_nan=False, separators=(",", ":")), flush=True)


if __name__ == "__main__":
    main()
