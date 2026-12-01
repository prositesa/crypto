"""P8 finite native model-store admission and DATA receipt controls, without Root effects."""

import hashlib
import json
import os
from pathlib import Path
from typing import Any

import pytest
from scripts import linux_gate as gate
from scripts import linux_ollama_model_store_control as helper
from scripts import linux_si9_root_control as control


def _report() -> dict[str, Any]:
    return {
        "machine": "aarch64",
        "complete": True,
        "steps": {name: {"exit": 0} for name in ("snapshot", "root-control", "snapshot-after")},
        "root_control_source": {
            name: hashlib.sha256((gate.ROOT / "scripts" / name).read_bytes()).hexdigest()
            for name in ("linux_gate.py", "linux_si9_root_control.py")
        },
        "root_control": {
            "format": "linux-gate.root-control.ollama-model-store.v1",
            "case": "ollama-model-store",
            "source": {
                name: hashlib.sha256((gate.ROOT / name).read_bytes()).hexdigest()
                for name in (
                    "scripts/linux_ollama_model_store_control.py",
                    "scripts/deploy/build_ollama_model_bundle.py",
                    "scripts/deploy/verify_ollama_model_bundle.py",
                    "scripts/deploy/ollama_model_store.py",
                )
            },
            "root_uid": [0, 0, 0],
            "root_gid": [0, 0, 0],
            "machine": "aarch64",
            "python_version": "3.14.8",
            "transactions": [
                {"name": name, "result": "PASS"}
                for name in (
                    "llama-install-idempotent",
                    "qwen-install-idempotent",
                    "distilled-install-idempotent",
                    "foreign-lease-refusal-retry",
                    "lease-sync-failure-cleanup",
                    "cross-device-refusal",
                    "manifest-sync-failure-retains-debt",
                    "stream-cancellation-cleanup",
                    "post-commit-cancellation-result",
                )
            ],
            "cleanup": "COMPLETE",
            "operational_approvals": 0,
            "production_installed": False,
            "loaded": False,
            "executed": False,
        },
    }


def test_exact_case_is_native_component_without_pytest_count() -> None:
    report = _report()
    job = gate.RouterJob("pytest", "B", root_control="ollama-model-store", target="test3")
    assert gate.router_findings(job, report) == []
    assert job.step == "root-control-ollama-model-store"
    assert "outcomes" not in report
    assert gate.RouterJob("pytest", "A", root_control="si9-fd3").target == "test"


@pytest.mark.parametrize(("leg", "target"), [("A", "test3"), ("B", "test"), ("B", "test2")])
def test_other_native_leg_or_target_never_runs_case(leg: str, target: str) -> None:
    with pytest.raises(gate.UsageError) as error:
        gate.RouterJob("pytest", leg, root_control="ollama-model-store", target=target)
    assert str(error.value) == "Ollama model-store control requires leg B on test3"


def test_parser_has_fixed_case_without_a_payload_command_or_selector() -> None:
    args = gate._parser().parse_args(
        [
            "router-pytest",
            "--leg",
            "B",
            "--target",
            "test3",
            "--root-control",
            "ollama-model-store",
        ]
    )
    assert gate._router_job_of(args) == gate.RouterJob(
        "pytest", "B", root_control="ollama-model-store", target="test3"
    )
    with pytest.raises(gate.UsageError) as error:
        gate.RouterJob("pytest", "B", ("tests/arbitrary.py",), "ollama-model-store", "test3")
    assert str(error.value) == "Root control accepts only a closed case, without pytest args"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("format", "foreign"),
        ("case", "si9-fd3"),
        ("root_uid", [1000, 1000, 1000]),
        ("root_gid", [0, 0, True]),
        ("machine", "x86_64"),
        ("python_version", "3.13.0"),
        ("cleanup", "UNCONFIRMED"),
        ("operational_approvals", False),
        ("operational_approvals", 1),
        ("production_installed", 0),
        ("loaded", True),
        ("executed", True),
    ],
)
def test_changed_native_fact_cannot_be_accepted(field: str, value: object) -> None:
    report = _report()
    report["root_control"][field] = value
    assert gate.ollama_model_store_findings(report)


@pytest.mark.parametrize("change", ["missing", "extra", "reordered", "failed", "duplicate"])
def test_exact_nine_ordered_transactions_required(change: str) -> None:
    report = _report()
    rows = report["root_control"]["transactions"]
    if change == "missing":
        rows.pop()
    elif change == "extra":
        rows.append({"name": "arbitrary", "result": "PASS"})
    elif change == "reordered":
        rows.reverse()
    elif change == "failed":
        rows[0]["result"] = "FAIL"
    else:
        rows[-1] = rows[0]
    assert gate.ollama_model_store_findings(report)


@pytest.mark.parametrize(
    "subject",
    ["outer-pin", "source-pin", "source-missing", "field-extra", "step-failed", "step-missing"],
)
def test_source_identity_and_both_snapshot_steps_are_required(subject: str) -> None:
    report = _report()
    if subject == "outer-pin":
        report["root_control_source"]["linux_gate.py"] = "0" * 64
    elif subject == "source-pin":
        report["root_control"]["source"]["scripts/deploy/ollama_model_store.py"] = "0" * 64
    elif subject == "source-missing":
        report["root_control"]["source"].pop("scripts/linux_ollama_model_store_control.py")
    elif subject == "field-extra":
        report["root_control"]["phase_accepted"] = True
    elif subject == "step-failed":
        report["steps"]["snapshot-after"]["exit"] = False
    else:
        report["steps"].pop("snapshot-after")
    assert gate.ollama_model_store_findings(report)


def test_native_entry_refuses_foreign_uid_before_reading_subject(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(os, "getresuid", lambda: (1000, 1000, 1000))

    def no_read(_path: Path) -> bytes:
        pytest.fail("foreign uid reached protected source")

    monkeypatch.setattr(control, "_role_source_data", no_read)
    with pytest.raises(control.ControlError) as error:
        control.run_ollama_model_store()
    assert str(error.value) == "SI9_ROOT_CONTROL_REFUSED"


def test_runtime_source_set_is_closed_and_refuses_missing_or_extra() -> None:
    source = {name: (gate.ROOT / name).read_bytes() for name in helper.SOURCE_NAMES}
    for candidate in ({}, {**source, "arbitrary.py": b"pass\n"}):
        with pytest.raises(helper.ModelStoreControlError) as error, helper._runtime(candidate):
            pytest.fail("invalid source reached runtime")
        assert str(error.value) == "MODEL_STORE_NATIVE_CASE_REFUSED"


@pytest.mark.parametrize("index", [0, 1, 2])
def test_all_three_tiny_inputs_use_actual_builder_and_stream_verifier(
    tmp_path: Path, index: int
) -> None:
    source = {name: (gate.ROOT / name).read_bytes() for name in helper.SOURCE_NAMES}
    with helper._runtime(source) as runtime, helper._Overrides() as overrides:
        bundle, pin, expected = helper._build_input(runtime, tmp_path, overrides, index)
        verified = runtime.verifier.verify_bundle(bundle)
        assert verified["model"] == pin.model
        assert verified["installed"] is False
        assert verified["loaded"] is False
        assert verified["executed"] is False
        expected_manifest = (
            "manifests/registry.ollama.ai/library/llama3.2/3b",
            "manifests/registry.ollama.ai/library/qwen3.5/2b-q4_K_M",
            "manifests/hf.co/mradermacher/DeepSeek-V4-Pro-Qwen3.5-4B-GGUF/Q4_K_M",
        )[index]
        assert expected_manifest in expected
        assert json.loads(expected[expected_manifest])["schemaVersion"] == 2


def test_non_mapping_or_incomplete_native_report_is_refused() -> None:
    report = _report()
    report["complete"] = 1
    assert gate.ollama_model_store_findings(report)
    report = _report()
    report["root_control"] = ["arbitrary"]
    assert gate.ollama_model_store_findings(report)


def test_second_cancellation_does_not_interrupt_owned_retirement(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("scripts.linux_si9_root_control.signal.signal", lambda *_args: None)
    signals = control._OllamaModelStoreSignals()
    try:
        with pytest.raises(control.ControlError) as error:
            signals.interrupt(0, None)
        assert str(error.value) == "OLLAMA_MODEL_STORE_CONTROL_INTERRUPTED"
        assert signals.interrupted is True
        assert signals.retiring is True
        signals.interrupt(0, None)
    finally:
        signals.close()


def test_new_case_routes_through_protected_owner_lifecycle(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    observed: list[gate.RouterJob] = []

    def protected(_label: str, job: gate.RouterJob, _link: gate.RouterLink | None = None) -> int:
        observed.append(job)
        return 17

    def ordinary(*_args: object, **_kwargs: object) -> None:
        pytest.fail("model-store Root case entered ordinary uid1000 run directory")

    monkeypatch.setattr(gate, "router_role_main", protected)
    monkeypatch.setattr(gate, "_router_run", ordinary)
    job = gate.RouterJob("pytest", "B", root_control="ollama-model-store", target="test3")
    assert gate.router_main("P8-CONTROL", job) == 17
    assert observed == [job]


def test_protected_model_courier_has_only_tiny_fixed_sidecar_without_safebox_wheels(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = tmp_path / "input"
    source.mkdir()
    (source / "public.py").write_text("# public synthetic source\n", encoding="utf-8")
    staging = tmp_path / "courier"
    staging.mkdir()
    pack = staging / "snapshot.tar.gz"
    gate.write_pack(source, ["public.py"], pack, {"case": "synthetic"})

    def no_wheels(*_args: object, **_kwargs: object) -> dict[str, bytes]:
        pytest.fail("P8 model-store courier tried to read/install SafeBox artifacts")

    monkeypatch.setattr(gate, "_role_fresh_artifacts", no_wheels)
    monkeypatch.setattr(gate, "_role_git_bytes", lambda *_args: b"a" * 40)
    facts = gate._role_prepare_courier(staging, pack, tmp_path / "unused-cache", model_store=True)
    document = json.loads((staging / "role-payload.json").read_text(encoding="ascii"))
    assert document["format"] == "linux-gate.ollama-model-store-payload.v1"
    assert list(document["artifacts"]) == ["model-store-case.json"]
    raw = b'{"case":"ollama-model-store","transactions":9}'
    assert document["artifacts"]["model-store-case.json"] == {
        "sha256": hashlib.sha256(raw).hexdigest(),
        "size": len(raw),
    }
    assert facts["sidecar_files"] == 1
    assert facts["head"] == "a" * 40
    assert "current_producer" not in facts
    assert "retained_arm_wheel_sha256" not in facts
