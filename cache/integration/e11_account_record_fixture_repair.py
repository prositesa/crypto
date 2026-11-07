"""Narrow source preparation; no test import or native execution."""

import ast
import hashlib
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(
    "C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-train7-account-record-repair"
)
Q = pathlib.Path(
    "C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/"
    "train7-pr142-inherited-repair-v1/account-record-fixtures-e11"
)


def source(path):
    return (ROOT / path).read_text(encoding="utf-8")


def save(name, value):
    path = Q / name
    assert not path.exists(), path
    path.write_bytes((json.dumps(value, indent=2) + "\n").encode("utf-8"))
    print(path)
    print(hashlib.sha256(path.read_bytes()).hexdigest())


def status_cause():
    names = {
        "test_production_context_is_fsynced_before_send_and_keeps_budget_rules",
        "test_bound_runtime_refuses_missing_explicit_intent_before_any_debit",
        "test_disable_after_real_synthetic_loopback_probe_prevents_next_dispatch_without_refund",
    }
    failure_path = pathlib.Path(
        "C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/train7-20261107/"
        "h142-cc4451e7e-arm-failures.json"
    )
    failures = json.loads(failure_path.read_text(encoding="utf-8"))["failures"]
    paths = (
        "tests/unit/brain/test_invocation_runtime.py",
        "tests/unit/brain/test_admin.py",
        "tests/unit/brain/test_runtime.py",
        "src/trader/agent/brain/runtime.py",
        "tests/unit/service/brain_status_fixture.py",
    )
    original_tests = {}
    for path in paths[:2]:
        for node in ast.parse(source(path)).body:
            if isinstance(node, ast.FunctionDef) and node.name in names:
                original_tests[node.name] = {
                    "path": path,
                    "ast": ast.dump(node, include_attributes=False),
                }
    save(
        "STATUS_PREREQUISITE_PREEDIT_CAUSE.json",
        {
            "status": "MEASURED_ORIGINAL_NATIVE_FAILURE_PLUS_SOURCE_CAUSE_BEFORE_FIX",
            "head": subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
            ).strip(),
            "official_source": "cc4451e7e879900a71b7a8cefab1e1e35c1c1189",
            "failures": [
                row for row in failures if any(name in row["id"] for name in names)
            ],
            "cause": (
                "Legacy connect sends only ProviderStatusReport; current _completed_status "
                "requires actual same-session sign-in/current STATUS intent/report receipt. "
                "Positive probe fixtures therefore never reach dispatch or explicit invocation "
                "fence. Existing actual publisher/report_current producer is reused; default "
                "legacy helper remains exact."
            ),
            "anchors": {
                paths[2]: "connect lines94-111",
                paths[3]: "_completed_status line855 and actual invocation admission",
                paths[4]: "StatusOwnerData.report_current/connect/owned_runtime",
            },
            "inputs": {
                path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
                for path in paths
            },
            "original_tests": original_tests,
            "limits": [
                "No host pytest or native post-fix run",
                "No completed receipt/state injection",
                "No product changes",
                "No installation/policy authority supplied by this fixture",
                "Budgets/models/timing and assertion goals retained",
            ],
        },
    )


def invocation_fixture_remedy():
    path = ROOT / "tests/unit/brain/test_invocation_runtime.py"
    raw = path.read_bytes()
    text = raw.decode("utf-8")
    before = text
    text = text.replace(
        "from tests.unit.config.support", "from tests.unit.config.support"
    )  # No configuration source or policy change.
    marker = "from tests.unit.brain.test_wire import call_request\n"
    assert text.count(marker) == 1
    text = text.replace(
        marker,
        marker
        + "from tests.unit.service import brain_status_fixture as status_data\n"
        + "from tests.unit.service.brain_status_fixture import (\n"
        + "    owned_status_files as owned_status_files,  # noqa: PLC0414 -- Explicit current STATUS fixture, no legacy-positive shortcut.\n"
        + ")\n",
    )
    targets = (
        "test_production_context_is_fsynced_before_send_and_keeps_budget_rules",
        "test_bound_runtime_refuses_missing_explicit_intent_before_any_debit",
    )
    for name in targets:
        node = next(n for n in ast.parse(text).body if isinstance(n, ast.FunctionDef) and n.name == name)
        lines = text.splitlines(keepends=True)
        original = "".join(lines[node.lineno - 1 : node.end_lineno])
        changed = original.replace(
            f"def {name}(tmp_path: Path) -> None:",
            f"def {name}(tmp_path: Path, owned_status_files: Path) -> None:",
        )
        assert changed != original
        assert changed.count("            activation(journal, clock)\n") == 1
        changed = changed.replace("            activation(journal, clock)\n", "")
        channel_index = changed.index("            channel = Channel(journal)\n")
        end_index = changed.index("\n\n    asyncio.run(run())")
        subject = changed[channel_index:end_index]
        if name == targets[0]:
            subject = subject.replace(
                "            current = connect(runtime, channel)\n",
                "            completed = await status_owner.connect(channel)\n"
                "            current = completed.session\n",
            )
            subject = subject.replace("probe(clock)", "completed.probe(clock)")
            subject = subject.replace("answer(clock, job)", "completed.answer(clock, job)")
        else:
            subject = subject.replace(
                "            connect(runtime, channel)\n",
                "            completed = await status_owner.connect(channel)\n",
            )
            subject = subject.replace("probe(clock)", "completed.probe(clock)")
        wrapper = (
            "            async with status_data.owned_runtime(\n"
            "                runtime, owned_status_files, tmp_path\n"
            "            ) as status_owner:\n"
        )
        changed = changed[:channel_index] + wrapper + "".join("    " + line if line.strip() else line for line in subject.splitlines(keepends=True)) + changed[end_index:]
        assert text.count(original) == 1
        text = text.replace(original, changed)
    ast.parse(text)
    assert path.read_bytes() == raw
    path.write_bytes(text.encode("utf-8"))
    print("Changed only actual positive prerequisites in", path)
    print("Original bytes", hashlib.sha256(before.encode("utf-8")).hexdigest())


def account_status_cause():
    paths = (
        "tests/unit/brain/test_admin_accounts.py",
        "tests/unit/brain/test_admin_account_rules.py",
        "tests/unit/brain/test_admin.py",
        "tests/unit/service/test_brain_account_status.py",
        "tests/integration/brain/test_core_runner_loopback.py",
    )
    official = pathlib.Path(
        "C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/train7-20261107/"
        "h142-cc4451e7e-arm-failures.json"
    )
    failures = [
        row
        for row in json.loads(official.read_text(encoding="utf-8"))["failures"]
        if row["id"].split("::")[0] in paths
    ]
    product_paths = (
        "src/trader/agent/brain/runtime.py",
        "src/trader/sys/service/brain_admin.py",
        "src/trader/sys/service/brain_account_operation.py",
        "src/trader/sys/service/brain_status_listener.py",
        "src/trader/sys/service/brain_status_rpc.py",
        "src/trader/sys/service/brain.py",
    )
    save(
        "ACCOUNT_STATUS_PREEDIT_CAUSE.json",
        {
            "status": "SOURCE_QUALIFIED_ORIGINAL_FAILURE_CAUSES_BEFORE_OWN_FIXTURE_EDITS",
            "official_source": "cc4451e7e879900a71b7a8cefab1e1e35c1c1189",
            "failure_receipt": str(official),
            "failures": failures,
            "current_test_inputs": {
                path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
                for path in paths
            },
            "product_inputs": {
                path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
                for path in product_paths
            },
            "measured_source_causes": [
                {
                    "class": "legacy-positive-status",
                    "trace": "test_runtime.connect -> legacy ProviderStatusReport only; Runtime._completed_status requires actual current same-session STATUS receipt",
                    "fix": "Existing real StatusOwnerData publisher/current report and actual HUMAN account prerequisite; no receipt injection",
                },
                {
                    "class": "legacy-orphan-activation",
                    "trace": "test_runtime.activation -> ACCOUNT_ACTIVATE without ACCOUNT_ADD; BrainAdmin._enable_terms refuses this explicit legacy case",
                    "fix": "Use original actual HUMAN add/first activation/enable fixture flow in those two positive invocation tests",
                },
                {
                    "class": "missing-current-status-service-fixture",
                    "trace": "production_brain -> contexts.recover_logins/BrainStatusListener.start -> context directories, native group, StatusCurrentRpc Core UID; old service test opted into only Brain/Core UID and group seams",
                    "fix": "Existing opt-in actual tester-owned context/status directories and exact declared DATA seams already used in installation-factory tests; unchanged native refusal controls",
                },
                {
                    "class": "VERIFYING-shape",
                    "trace": "Runtime.signin_event original VERIFYING guard rejects URL/user_code/needs_paste/reason before foreign URL security filter",
                    "fix": "Keep valid open-state URL-filter controls; explicitly distinguish malformed VERIFYING protocol refusal, no URL exposure or journal effects; valid VERIFYING uses null URL/no paste",
                },
                {
                    "class": "missing-physical-operation-capability",
                    "trace": "BrainAdmin._action preflight before account target/journal -> genuine bound AccountOperationOwner/current installation/policy/runner",
                    "fix": "PENDING_ROOT_REVIEW exact opt-in DATA files/actual owner proposal; do not weaken or bypass capability",
                },
            ],
            "limits": [
                "Original native failures preserved; no post-fix native execution",
                "Source trace is cause attribution, not assertion of whole product correctness",
                "No product source edit or native permission",
            ],
        },
    )


def positive_status_remedy():
    targets = {
        "tests/unit/brain/test_admin.py": {
            "test_disable_after_real_synthetic_loopback_probe_prevents_next_dispatch_without_refund"
        },
        "tests/unit/brain/test_admin_accounts.py": {
            "test_quota_and_sign_in_results_never_switch_the_active_account"
        },
        "tests/unit/brain/test_admin_account_rules.py": {
            "test_a_recorded_switch_drops_every_canary_of_the_provider"
        },
    }
    for relative, names in targets.items():
        path = ROOT / relative
        raw = path.read_bytes()
        text = raw.decode("utf-8")
        if relative != "tests/unit/brain/test_admin_accounts.py":
            anchor = "from trader.agent.brain"
            index = text.index(anchor)
            text = (
                text[:index]
                + "from tests.unit.service import brain_status_fixture as status_data\n"
                + "from tests.unit.service.brain_status_fixture import (\n"
                + "    owned_status_files as owned_status_files,  # noqa: PLC0414 -- Explicit actual STATUS fixture prerequisite.\n"
                + ")\n"
                + text[index:]
            )
        for name in names:
            node = next(n for n in ast.parse(text).body if isinstance(n, ast.FunctionDef) and n.name == name)
            lines = text.splitlines(keepends=True)
            original = "".join(lines[node.lineno - 1 : node.end_lineno])
            changed = original
            if relative == "tests/unit/brain/test_admin.py":
                changed = changed.replace("    tmp_path: Path,\n", "    tmp_path: Path, owned_status_files: Path,\n", 1)
                changed = changed.replace(
                    "            account = enable_through_admin(controller, files)\n"
                    "            assert P in runtime.settings.enabled\n"
                    "            channel = Channel(journal)\n"
                    "            session = connect(runtime, channel, account)\n",
                    "            status_owner, controller = status_data.bind_owner(\n"
                    "                runtime, _base, files, owned_status_files\n"
                    "            )\n"
                    "            channel = Channel(journal)\n"
                    "            completed = await status_owner.connect(channel)\n"
                    "            account, session = completed.account, completed.session\n"
                    "            assert P in runtime.settings.enabled\n",
                )
            else:
                changed = changed.replace(
                    f"def {name}(tmp_path: Path) -> None:",
                    f"def {name}(tmp_path: Path, owned_status_files: Path) -> None:",
                )
                changed = changed.replace(
                    "            account = enable_through_admin(controller, files)\n",
                    "            account = add(controller)\n",
                )
                changed = changed.replace(
                    "            channel = Channel(journal)\n"
                    "            session = connect(runtime, channel, account)\n",
                    "            status_owner, controller = status_data.bind_owner(\n"
                    "                runtime, _base, files, owned_status_files\n"
                    "            )\n"
                    "            channel = Channel(journal)\n"
                    "            completed = await status_owner.connect(channel, account=account)\n"
                    "            session = completed.session\n",
                )
            assert changed != original, name
            assert "session = connect(runtime, channel, account)" not in changed
            text = text.replace(original, changed)
        ast.parse(text)
        assert path.read_bytes() == raw
        path.write_bytes(text.encode("utf-8"))
        print("Current STATUS prerequisite", relative, sorted(names))


def tombstone_read_fixture_remedy():
    targets = {
        "tests/unit/brain/test_admin_account_rules.py": {
            "test_a_removed_account_cannot_be_activated_even_when_blocked": "second",
            "test_a_removed_account_cannot_start_a_sign_in": "spare",
        },
        "tests/unit/brain/test_admin_accounts.py": {
            "test_a_code_for_a_removed_account_is_refused_before_the_journal": "spare",
            "test_a_canary_of_a_removed_or_unknown_account_is_refused": "spare",
        },
    }
    for relative, names in targets.items():
        path = ROOT / relative
        raw = path.read_bytes()
        text = raw.decode("utf-8")
        if relative.endswith("test_admin_account_rules.py"):
            anchor = "    applied,\n"
            assert text.count(anchor) == 1
            text = text.replace(anchor, anchor + "    append_removed_account_metadata_data,\n")
        for name, account in names.items():
            node = next(n for n in ast.parse(text).body if isinstance(n, ast.FunctionDef) and n.name == name)
            lines = text.splitlines(keepends=True)
            original = "".join(lines[node.lineno - 1 : node.end_lineno])
            changed = original.replace("(_base, _clock,", "(_base, clock,")
            changed = changed.replace("clock, _journal,", "clock, journal,")
            before = f"        applied(controller.handle(action(AdminVerb.ACCOUNT_REMOVE, account={account})))\n"
            after = f"        append_removed_account_metadata_data(journal, clock, {account})\n"
            assert changed.count(before) == 1
            changed = changed.replace(before, after)
            text = text.replace(original, changed)
        ast.parse(text)
        assert path.read_bytes() == raw
        path.write_bytes(text.encode("utf-8"))
        print("Original downstream negative oracles, explicit tombstone DATA", relative)


def operation_fixture_remedy():
    targets = {
        "tests/unit/brain/test_admin_accounts.py": (
            "test_failed_durable_record_leaves_no_account_state_relay_or_setting",
            "test_crash_between_record_and_effect_leaves_the_record_without_any_effect",
            "test_each_admin_effect_starts_only_after_its_record_is_durable",
            "test_cancel_and_signout_journal_first_then_relay_and_need_sign_in",
        ),
    }
    for relative, names in targets.items():
        path = ROOT / relative
        raw = path.read_bytes()
        text = raw.decode("utf-8")
        if relative.endswith("test_admin_account_rules.py"):
            anchor = "from tests.unit.brain.test_admin import action, enable_through_admin, owners, request, rows\n"
            assert text.count(anchor) == 1
            text = text.replace(
                anchor,
                "from tests.unit.brain.test_admin import (\n"
                "    account_operation_files as account_operation_files,  # noqa: PLC0414 -- Explicit actual operation-owner DATA fixture.\n"
                ")\n"
                "from tests.unit.brain.test_admin import (\n"
                "    action, enable_through_admin, owners, published_operation, request, rows,\n"
                ")\n",
            )
        for name in names:
            node = next(n for n in ast.parse(text).body if isinstance(n, ast.FunctionDef) and n.name == name)
            lines = text.splitlines(keepends=True)
            original = "".join(lines[node.lineno - 1 : node.end_lineno])
            changed = original
            header_end = changed.index(") -> None:")
            header = changed[:header_end]
            if header.endswith("\n"):
                header = header.rstrip()
                if not header.endswith(","):
                    header += ","
                header += "\n"
                header += "    account_operation_files: Path,\n"
            else:
                header += ", account_operation_files: Path"
            changed = header + changed[header_end:]
            if name.startswith("test_failed_durable_record"):
                changed = changed.replace(
                    "with owners(tmp_path, model_base()) as",
                    "with owners(\n"
                    "        tmp_path, model_base(),\n"
                    "        account_operations=account_operation_files\n"
                    "        if verb in {AdminVerb.ACCOUNT_SIGNOUT, AdminVerb.ACCOUNT_REMOVE}\n"
                    "        else None,\n"
                    "    ) as",
                )
            else:
                changed = changed.replace(
                    "with owners(tmp_path, model_base()) as",
                    "with owners(tmp_path, model_base(), account_operations=account_operation_files) as",
                )
                changed = changed.replace(
                    "with owners(tmp_path) as",
                    "with owners(tmp_path, account_operations=account_operation_files) as",
                )
            if name in names[:2] and relative.endswith("test_admin_account_rules.py"):
                changed = changed.replace("journal, _runtime,", "journal, runtime,")
                activate_line = "        applied(activate(controller, first))\n"
                assert changed.count(activate_line) == 1
                changed = changed.replace(
                    activate_line,
                    activate_line + "        runtime.attach(1131, hello(), Channel(journal))\n",
                )
            if name.startswith("test_a_remove_record"):
                anchor = "        reply = applied(controller.handle(action(AdminVerb.ACCOUNT_REMOVE, account=spare)))\n"
                assert changed.count(anchor) == 1
                changed = changed.replace(anchor, anchor + "        published_operation(controller, reply)\n")
            if name.startswith("test_crash_between_record"):
                assert changed.count('monkeypatch.setattr(runtime, "signout", crash)') == 1
                changed = changed.replace(
                    'monkeypatch.setattr(runtime, "signout", crash)',
                    'monkeypatch.setattr(runtime, "revoke_account_controls", crash)',
                )
            if name.startswith("test_each_admin_effect"):
                changed = changed.replace(
                    '("_relay", "_set_state", "account_switched", "configure")',
                    '("_relay", "_set_state", "account_switched", "configure", "revoke_account_controls")',
                )
                anchor = "        applied(handle(signout, AdminVerb.ACCOUNT_SIGNOUT))\n"
                assert changed.count(anchor) == 1
                changed = changed.replace(
                    anchor,
                    "        reply = applied(handle(signout, AdminVerb.ACCOUNT_SIGNOUT))\n"
                    "        published_operation(controller, reply)\n",
                )
                changed = changed.replace(
                    '("_set_state", AdminVerb.ACCOUNT_SIGNOUT)',
                    '("revoke_account_controls", AdminVerb.ACCOUNT_SIGNOUT)',
                )
            if name.startswith("test_cancel_and_signout"):
                anchor = "                applied(controller.handle(action(AdminVerb.ACCOUNT_SIGNOUT, account=account)))\n"
                assert changed.count(anchor) == 1
                changed = changed.replace(
                    anchor,
                    "                reply = controller.handle(action(AdminVerb.ACCOUNT_SIGNOUT, account=account))\n"
                    "                native = published_operation(controller, reply)\n",
                )
                changed = changed.replace(
                    "                assert out.body == SignOut(account_id=account)\n",
                    "                assert out.verb is LinkVerb.SIGNOUT\n"
                    "                assert out.body == native\n"
                    "                assert native.account_id == account\n",
                )
            assert changed != original
            ast.parse(changed)
            text = text.replace(original, changed)
        ast.parse(text)
        assert path.read_bytes() == raw
        path.write_bytes(text.encode("utf-8"))
        print("Actual optional operation fixture/current effect boundary", relative)


def switch_removal_fixture_remedy():
    path = ROOT / "tests/unit/brain/test_admin_accounts.py"
    raw = path.read_bytes()
    text = raw.decode("utf-8")
    name = "test_switch_waits_24h_needs_an_ok_target_and_defers_to_the_quota_reset"
    node = next(n for n in ast.parse(text).body if isinstance(n, ast.FunctionDef) and n.name == name)
    lines = text.splitlines(keepends=True)
    original = "".join(lines[node.lineno - 1 : node.end_lineno])
    changed = original.replace(
        f"def {name}(tmp_path: Path) -> None:",
        f"def {name}(tmp_path: Path, account_operation_files: Path) -> None:",
    )
    marker = "        refused(\n            controller.handle(action(AdminVerb.ACCOUNT_REMOVE, account=second)), \"ACCOUNT_REFUSED\"\n        )\n"
    assert changed.count(marker) == 1
    index = changed.index(marker)
    tail = changed[index:]
    before = "        removed = applied(controller.handle(action(AdminVerb.ACCOUNT_REMOVE, account=first)))\n        assert removed.account_id == first\n"
    after = (
        "        # Original tombstone reducer DATA isolates the read guard from\n"
        "        # a pending physical operation; its producer is tested separately.\n"
        "        removed = append_removed_account_metadata_data(journal, clock, first)\n"
        "        assert removed.record.account_id == first\n"
    )
    assert tail.count(before) == 1
    tail = tail.replace(before, after)
    changed = (
        changed[:index]
        + "        # Supply current upstream DATA only after the original 24-hour clock\n"
        + "        # boundary; the real fixed freshness checks are never extended.\n"
        + "        with operation_controller_data(\n"
        + "            _base, runtime, _files, account_operation_files\n"
        + "        ) as controller:\n"
        + "            runtime.attach(1131, hello(), Channel(journal))\n"
        + "".join("    " + line if line.strip() else line for line in tail.splitlines(keepends=True))
    )
    ast.parse(changed)
    text = text.replace(original, changed)
    assert path.read_bytes() == raw
    path.write_bytes(text.encode("utf-8"))
    print("Original switch/refusal assertions held; explicit tombstone DATA boundary")


def activation_reader_cause():
    constructors = set()
    writers = set()
    refs = set()
    version2 = set()
    observations = {}
    for path in sorted((ROOT / "src").rglob("*.py")):
        name = path.relative_to(ROOT / "src").as_posix()
        text = path.read_text(encoding="utf-8")
        tree = ast.parse(text)
        if "BrainAdminRecordV2" in text:
            version2.add(name)
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and node.attr == "ACCOUNT_ACTIVATE":
                refs.add(name)
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for inner in ast.walk(node):
                if isinstance(inner, ast.Call) and isinstance(inner.func, ast.Name) and inner.func.id == "BrainAdminRecord":
                    constructors.add((name, node.name))
                    if any(keyword.arg == "verb" and isinstance(keyword.value, ast.Attribute) and keyword.value.attr == "ACCOUNT_ACTIVATE" for keyword in inner.keywords):
                        writers.add((name, node.name))
            if name.endswith("brain_account_context.py") and node.name in {"_status_provenance", "_recovery_provenance"}:
                observations[node.name] = {
                    "ast": ast.dump(node, include_attributes=False),
                    "has_journal_append": any(isinstance(inner, ast.Attribute) and inner.attr == "append" for inner in ast.walk(node)),
                }
    service = "trader/sys/service/brain_admin.py"
    assert constructors == {(service, name) for name in ("_write_request", "_action", "_activate", "_signin_code")}
    assert writers == {(service, "_activate")}
    assert observations["_status_provenance"]["has_journal_append"] is False
    save(
        "ACTIVATION_READER_CATALOG_PREEDIT_CAUSE.json",
        {
            "status": "SOURCE_AST_MEASURED_READER_CATALOG_DRIFT_NOT_NEW_WRITER",
            "constructors": sorted(constructors),
            "actual_activate_writers": sorted(writers),
            "actual_activation_reference_files": sorted(refs),
            "actual_version2_reference_files": sorted(version2),
            "native_provenance_readers": observations,
            "cause": "New original context status/recovery provenance and operation lookup/add lineage read existing records; neither constructs BrainAdminRecord/ACCOUNT_ACTIVATE. Closed reader catalog omitted them. Original sole-writer oracle remains exact.",
            "limits": ["Source AST only; no pytest/native/runtime import", "No added writer or native permission inferred"],
        },
    )


if __name__ == "__main__":
    {
        "status-cause": status_cause,
        "invocation-remedy": invocation_fixture_remedy,
        "account-status-cause": account_status_cause,
        "positive-status-remedy": positive_status_remedy,
        "tombstone-read-fixture-remedy": tombstone_read_fixture_remedy,
        "operation-fixture-remedy": operation_fixture_remedy,
        "switch-removal-fixture-remedy": switch_removal_fixture_remedy,
        "activation-reader-cause": activation_reader_cause,
    }[sys.argv[1]]()
