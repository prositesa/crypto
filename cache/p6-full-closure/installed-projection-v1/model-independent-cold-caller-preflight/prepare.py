"""Read-only source/AST audit and cache-only proposal; no source imports/tests."""

from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path

CANONICAL = Path("C:/Users/NSDAA/CRYPTO")
WT = CANONICAL / ".claude/worktrees/wf_9d669769-6a3-9"
OUT = Path(__file__).resolve().parent
PRIOR = CANONICAL / ".cache/p6-full-closure/installed-projection-v1/model-independent-version-preflight/report.json"
CONTRACT = PRIOR.with_name("implementation-contract-v1.json")
REVIEW = PRIOR.with_name("independent-contract-review.json")
PLAN_PATHS = [
    ".cache/brain-design/PLAN.md",
    ".cache/si-design/PLAN.md",
    ".cache/linux-design/PLAN.md",
]
SOURCE_PATHS = [
    "deploy/router/supervisor.py",
    "deploy/router/supervisor_image.py",
    "deploy/router/brain_startup_coordinator.py",
    "deploy/router/brain_startup.py",
    "deploy/router/brain_spawn_helper.py",
    "deploy/router/brain_root_policy.py",
    "deploy/router/brain_runtime_policy.py",
    "deploy/router/brain_clock_probe.py",
    "deploy/router/entrypoint.sh",
    "deploy/router/Dockerfile",
    "deploy/router/.dockerignore",
    "scripts/deploy/build_image_context.py",
    "src/trader/sys/service/brain.py",
    "src/trader/sys/service/brain_installation.py",
    "src/trader/sys/service/server.py",
    "src/trader/agent/brain/runtime.py",
    "src/trader_harness/supervisor/startup.py",
    "src/trader_safebox/attestd/data/deciders.toml",
    "tests/unit/deploy/test_brain_startup_coordinator.py",
    "tests/unit/deploy/test_brain_helper_barrier.py",
    "tests/unit/deploy/test_brain_image.py",
    "tests/unit/deploy/test_brain_account_composition.py",
    "tests/unit/deploy/test_brain_clock_probe.py",
    "tests/unit/deploy/test_image_context.py",
    "tests/unit/deploy/test_entrypoint_static.py",
    "tests/unit/service/test_brain_installation.py",
    "tests/unit/service/test_brain_installation_factory.py",
    "tests/unit/brain/test_runtime.py",
    "tests/unit/brain/test_link_server.py",
]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def save(name: str, value: object) -> None:
    (OUT / name).write_text(
        json.dumps(value, sort_keys=True, indent=2, ensure_ascii=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def pin(path: Path) -> dict[str, object]:
    data = path.read_bytes()
    return {"sha256": sha(data), "bytes": len(data)}


prior_bytes = PRIOR.read_bytes()
assert sha(prior_bytes) == "bfa50a5833ecaea2b87120b23f09fce96c8e8ef8c37393b6250e42cb54205074"
prior = json.loads(prior_bytes.decode("utf-8"))
pins = {relative: pin(WT / relative) for relative in SOURCE_PATHS}
pins.update({relative: pin(CANONICAL / relative) for relative in PLAN_PATHS})
pins[str(PRIOR.relative_to(CANONICAL))] = pin(PRIOR)
pins[str(CONTRACT.relative_to(CANONICAL))] = pin(CONTRACT)
pins[str(REVIEW.relative_to(CANONICAL))] = pin(REVIEW)
assert str(pins[str(REVIEW.relative_to(CANONICAL))]["sha256"]).startswith("d848118f")
for relative in PLAN_PATHS:
    assert pins[relative] == prior["pins"][relative], (relative, "effective plan drift")
for relative in ("deploy/router/supervisor.py", "deploy/router/brain_spawn_helper.py", "deploy/router/brain_startup_coordinator.py", "tests/unit/deploy/test_brain_helper_barrier.py"):
    assert pins[relative] == prior["pins"][relative], (relative, "unexpected frozen Source4/coordinator drift")


def node(relative: str, name: str) -> ast.FunctionDef:
    tree = ast.parse((WT / relative).read_text(encoding="utf-8"))
    matches = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name]
    assert len(matches) == 1, (relative, name)
    return matches[0]


def citation(relative: str, name: str, fact: str) -> dict[str, object]:
    value = node(relative, name)
    return {"path": relative, "function": name, "line": value.lineno, "end": value.end_lineno,
            "ast_sha256": sha(ast.dump(value, include_attributes=False).encode("utf-8")), "fact": fact}


facts = [
    citation("deploy/router/supervisor.py", "_helper_tick", "Polls genuine helper barrier; no installation operation exists here yet."),
    citation("deploy/router/supervisor.py", "_helper_allows", "Currently gates only on protected budget + owned helper/pidfd/endpoint generation, then admits consumers."),
    citation("deploy/router/supervisor.py", "_invalidate_helper", "Retires helper barrier before signalling existing consumers; observation child must join this same retirement fence."),
    citation("deploy/router/supervisor.py", "_reap", "P_ALL WNOWAIT observes and waitpid reaps even non-Service children; explicit observation-owner raw-status dispatch is mandatory, otherwise its status is lost."),
    citation("deploy/router/supervisor.py", "stop", "Current C9 stop starts helper/consumer invalidation without waiting on a blocking VERSION call."),
    citation("deploy/router/supervisor.py", "_stop_tick", "Current applications25s/SSH3s stop remains; new operation cannot silently extend it to the120s helper budget."),
    citation("deploy/router/supervisor.py", "tick", "One responsive loop owns reap/helper progress/service launch/control; synchronous coordinate here would block SSH/control."),
    citation("deploy/router/supervisor.py", "_abort", "Existing descendant abort owns adopted children. New owned process/FD/debt cleanup must be integrated, never forgotten as non-Service data."),
    citation("deploy/router/supervisor_image.py", "run_brain_services", "Actual Root composition publishes/loads policy, owns FD3 listener and constructs Supervisor. Fixed native observation owner belongs here after Source3 owner freezes."),
    citation("deploy/router/brain_startup_coordinator.py", "coordinate", "Legacy explicit-model/all-requested operation is retained exactly. New coordinate_installed is separate, not a weakened success path."),
    citation("deploy/router/brain_startup_coordinator.py", "_projection_structure", "Existing schema accepts1..4 observations, not all supported providers. Missing provider already represents absence."),
    citation("deploy/router/brain_startup_coordinator.py", "_publish", "Actual root0:0/0444/nlink1, protected0755 parent, atomic no-replace initial publication/guarded refresh; never create or bless a mount."),
    citation("deploy/router/brain_startup.py", "_mediator", "Root owns mediator child with timeout+frame+cleanup deadline plus an additional cleanup wait on failure."),
    citation("deploy/router/brain_startup.py", "_mediator_child", "All current operational/authentication/helper errors collapse to child exit1; not a safe per-provider failure classifier."),
    citation("deploy/router/brain_startup.py", "_completed", "Only EXITED/raw wait_status0/cleanup COMPLETE is currently accepted; nonzero and missing cleanup are merged into one error."),
    citation("deploy/router/brain_startup.py", "_decode_mediator", "VERSION_MEDIATOR_FAILED alone does not distinguish an ordinary CLI nonzero from Root peer or unknown cleanup failure."),
    citation("src/trader/sys/service/brain.py", "_installation_specs", "Catalog tree=None remains available to admin; protected installed_specs overlays only actual rows. No READY/book rows are fabricated."),
    citation("src/trader/sys/service/brain.py", "production_brain", "Captures installation exactly once, before journal/admin/server; late file arrival does not change existing runtime._specs."),
    citation("src/trader/agent/brain/runtime.py", "attach", "Real SO_PEERCRED/HELLO admission reads runtime._specs before echo. This is the minimal late-pin refresh fence."),
    citation("src/trader/agent/brain/runtime.py", "_prepare", "Final pre-debit admission uses _specs models/session/report; refreshed installation must not bypass this existing owner path."),
    citation("src/trader/agent/brain/runtime.py", "detach", "Existing real session invalidation clears reports/canaries/signin bindings and preserves uncertain in-flight debit slots. It does not prove CLI cleanup."),
    citation("src/trader/sys/service/brain_installation.py", "installed_specs", "Existing Core-only fixed RO mount/root custody/boot/domain reader; no deploy/SafeBox imports or desired pins needed."),
    citation("src/trader/sys/service/brain_installation.py", "decode_specs", "Each observation must be fresh at consumption time, not just at projection publication. Renewals are necessary with300000ms max age."),
]

existing_selectors = [
    ("tests/unit/deploy/test_brain_startup_coordinator.py", "test_all_requested_actual_observation_calls_precede_one_projection_publication", "Retain legacy all-selected invariant; affected only if shared publication/current-validation code changes."),
    ("tests/unit/deploy/test_brain_startup_coordinator.py", "test_partial_old_mismatched_or_changed_release_never_publishes_success", "Retain all4 legacy failure cases; new subset API cannot change this function/payload/assertions."),
    ("tests/unit/deploy/test_brain_startup_coordinator.py", "test_human_model_selection_is_required_without_default_or_unknown_provider", "Retain model-required coordinate API; model-free new API has a distinct test."),
    ("tests/unit/deploy/test_brain_helper_barrier.py", "test_supervisor_holds_consumers_until_owned_helper_generation_ready", "Helper barrier remains necessary; fresh installation becomes additional production consumer gate."),
    ("tests/unit/deploy/test_brain_helper_barrier.py", "test_helper_death_reaps_old_consumers_before_new_generation", "Observation owner must also retire/reap; new controls add this actual process without replaying full52."),
    ("tests/unit/deploy/test_brain_helper_barrier.py", "test_cleanup_timeout_latches_held_after_real_ready_and_actual_kill_reap", "New operation/debt must join the existing finite cleanup fence."),
    ("tests/unit/deploy/test_brain_helper_barrier.py", "test_control_socket_stays_responsive_during_pending_and_timeout", "Nonblocking observation changes poll input; new slow-child control qualifies responsiveness."),
    ("tests/unit/deploy/test_brain_helper_barrier.py", "test_typed_setup_refusal_keeps_exact_ssh_only_without_default_budget", "New fixed observation owner setup failure must retain exact SSH-only semantics."),
    ("tests/unit/deploy/test_brain_image.py", "test_attestd_start_preserves_root_listener_and_never_takes_vault_pipe", "Concrete unavoidable fixture dependency if actual start adds installation gate: genuine helper readiness alone no longer suffices. No edit until Root lease/actual cause; provide actual protected projection/owned operation mechanics, never True bypass."),
    ("tests/unit/service/test_brain_installation.py", "test_stale_observation_refuses_even_when_projection_was_just_published", "Existing consumer age semantics reused; no weakened freshness."),
    ("tests/unit/service/test_brain_installation.py", "test_only_actual_projection_tree_changes_existing_spec_fields_and_absent_stays_absent", "Subset output already preserves absent provider and all non-tree spec fields."),
    ("tests/unit/service/test_brain_installation_factory.py", "test_factory_uses_owned_clock_ceiling_and_only_observed_hello_with_real_owners", "Current synthetic reader asserts brain directory absent on every invocation. A genuine repeated reader used during attach will require a separately claimed repeat-safe actual-file fixture; do not disable refresh to satisfy it."),
    ("tests/unit/service/test_brain_installation_factory.py", "test_typed_projection_refusal_keeps_catalog_models_and_unverified_administration", "Missing/stale refresh must keep admin/runtime owner health and typed log safety; deduplicate unchanged UNVERIFIED state."),
    ("tests/unit/service/test_brain_installation_factory.py", "test_unavailable_projection_keeps_live_admin_model_edit_without_provider_readiness", "Late refresh cannot create a default model or block ordinary admin edits."),
    ("tests/unit/service/test_brain_installation_factory.py", "test_unexpected_projection_failure_is_not_masked_or_creates_brain_owners", "Unexpected reader defect still propagates; no broad catch makes it a normal missing projection."),
    ("tests/unit/brain/test_runtime.py", "test_production_missing_tree_refuses_hello_and_duplicate_uid_is_not_a_second_runner", "Actual refresh cannot weaken missing pin/duplicate native UID gate."),
    ("tests/unit/brain/test_runtime.py", "test_cancel_before_dispatch_is_removed_without_debit_and_uncertain_delivery_keeps_slot", "Changed installation admission cannot refund/forget uncertain in-flight ownership."),
    ("tests/unit/brain/test_link_server.py", "test_exact_hello_echo_duplicate_uid_and_application_status_on_separate_socket", "New pre-HELLO/channel retirement changes actual listener input; exact HELLO ACK/native owner path remains."),
    ("tests/unit/brain/test_link_server.py", "test_clean_close_between_frames_is_a_detach_but_a_torn_frame_is_refused", "Server lease limited to BrainServer refresh/retirement; keep first-byte frame-deadline semantics."),
    ("tests/unit/deploy/test_brain_clock_probe.py", "test_fixed_guard_digest_is_checked_before_any_module_exec", "Coordinator full-byte digest companion makes this exact source-closure check affected without clock predicate changes."),
    ("tests/unit/deploy/test_brain_account_composition.py", "test_actual_probe_source_is_compiled_from_verified_bytes_without_reloading_home", "Probe literal change requires transitive exact RootPolicy source pin; same-loaded home identity held."),
    ("tests/unit/deploy/test_image_context.py", "test_account_modules_enter_exact_closed25_context_with_original_pins_and_wheels", "Probe literal hash fixture must follow real source, all file/mode/count/wheel assertions held."),
]
selector_proof = []
for relative, name, reason in existing_selectors:
    value = node(relative, name)
    parameters = []
    for decorator in value.decorator_list:
        if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == "parametrize":
            names = ast.literal_eval(decorator.args[0])
            names = names.split(",") if isinstance(names, str) else names
            assert "request" not in {name.strip() for name in names}
            values = decorator.args[1]
            parameters.append({"names": list(names), "literal_count": len(values.elts) if isinstance(values, (ast.List, ast.Tuple)) else None})
    selector_proof.append({"selector": relative + "::" + name, "line": value.lineno,
        "ast_sha256": sha(ast.dump(value, include_attributes=False).encode("utf-8")),
        "parametrize": parameters, "affected_reason_or_reuse": reason})

save("report.json", {
    "format": "p6.model-independent-cold-caller.preflight.v1",
    "state": "CACHE_ONLY_PROPOSAL_NO_SOURCE_LEASE_NO_ACCEPTANCE",
    "owner": "ROOT01a187fc / p6_helper_runtime / win-naji",
    "workspace": str(WT),
    "scope": "Read-only source/plans/AST; writes only this canonical cache. No source/test/docs/Git/native/Docker/SSH/router/provider/model/credential operation or source import.",
    "preflight_dependency": {"path": str(PRIOR.relative_to(CANONICAL)), "sha256": sha(prior_bytes)},
    "effective_plans": "Brain854c7307 AMENDMENT6 + SIfef05b2e SI6A + Linux39918b4d AMENDMENT6. Root IMAGE owns official-CLI spawn; no public CallRun6/R7/AttestFrame/MATRIX/grant/UID/cap/model/approval/charter change.",
    "pins": pins,
    "source3_owner_note": "p6_core_invocation currently owns RootPolicy/startup/Image/new version test. Current WIP source bytes/API can differ from bfa50a; this audit pins observed bytes only, never declares them frozen/qualified. Root must adopt/freeze this dependency before coupled caller qualification. No overlapping source ownership taken.",
    "literal_pin_and_image_closure": {
        "direct": "brain_clock_probe.py _COORDINATOR_SHA35 validates complete coordinator bytes at206, currently2449c4a2. Any coordinator source change requires Root-owned literal-only pin update even with all clock function AST unchanged.",
        "transitive": "That probe byte change requires RootPolicy _PRODUCTION_PROBE_SHA90 update; current Source3 owner owns this file, so Root must claim literal companion only after/disjoint from its freeze. tests/unit/deploy/test_image_context.py test-only fixture currently pins probe91416e3f at158 and needs a separately owned exact literal update. No home55fc or clock predicate/limits change.",
        "kernel": "Supervisor source change requires supervisor_image.KERNEL_SHA41 final exact companion. Source3 Image owner must release before Root narrow composition/pin integration.",
        "context": "Existing Docker COPY coor/runtime/startup0644 and probe0555, router19/closed25 names/locked wheels unchanged. Existing coordinator/probe allowlists are in scripts/deploy/build_image_context.py, deploy/router/.dockerignore, test_entrypoint_static.py and test_image_context.py. Refresh actual source-bound context/MANIFEST/artifact/MF via Root; no new context file or grant.",
        "qualification": "Exact root module/source/pin + image context/manifest/architecture checks become affected. Requalify current impacted probe/factory/sourceidentity controls without replaying unrelated CLOCK8759 or old whole cohorts. Independent reviewer must see literal-only clock-pin companion and exact unchanged clock function AST. New coor import must remain stdlib/no provider process/no IO at import; _clock_domain loader executes full bytes.",
        "search": "Read-only rg searched full coordinator2449/probe91416/kernel788a29 digest and fixed file names across deploy/src/tests/scripts/tools/pyproject; matches recorded here. Initial .dockerignore lookup at WT root was absent; actual closed context file is deploy/router/.dockerignore, now pinned.",
    },
    "actual_facts": facts,
    "recommended_smallest_coupled_goal": {
        "image_source_proposal": ["deploy/router/brain_startup_coordinator.py", "deploy/router/supervisor.py", "deploy/router/supervisor_image.py::run_brain_services + fixed coordinator loader/Kernel protocol (only after current Source3 owner releases)"],
        "core_source_proposal": ["src/trader/sys/service/brain.py", "src/trader/agent/brain/runtime.py", "src/trader/sys/service/server.py::BrainServer only (actual changed-session channel retirement / pre-HELLO refresh fence)"],
        "new_tests_proposal": ["tests/unit/deploy/test_brain_version_cold_start.py", "tests/unit/service/test_brain_installation_refresh.py"],
        "root_glue_only": "Root updates final KERNEL_SHA/closed IMAGE artifact inputs/MF/HANDOFF/native/gates/review; existing coordinator COPY0644 and fixed Root paths already exist. No new router file/list/cap/UID needed.",
        "ownership_split": "IMAGE helper worker: coordinator + supervisor + new cold test. Core owner: brain.py + runtime.py + BrainServer-only server.py + new refresh test. Root: Image narrow composition after Source3 freeze and literal-only clock probe/policy/context companions under recorded nonoverlap. Old tests readonly until exact later fixture-input claim; known unavoidable FD3 and repeat-reader fixture cases named below.",
        "non_goals": "No new arbitrary callback/factory default, HUMAN selection producer, settings model/category, fake READY, signed-in/active/canary inference, paid request, persistent CLI status or accepted phase.",
    },
    "concrete_native_mechanism_PROPOSAL": {
        "operation": "One serial fixed IMAGE Root coordinator process at a time, fork/exec with a real owned pidfd and nonblocking bounded result pipe. It executes fixed /usr/local/bin/python3 -I -B /usr/local/lib/trader-vps/brain_startup_coordinator.py --coordinate-installed with the same frozen Root environment/cwd/prlimit shape as existing IMAGE privileged mechanics. No env/IPC-selected release/path/provider/model/UID.",
        "worker_entry": "New fixed CLI branch loads actual verified_brain_release() then calls coordinate_installed(real_verified_release). Child's constructed release alone is not verification; coordinator rechecks actual signed verifier before/after. Fixed protected module loader checks root ancestry/mode/nlink/path-fd identity/held bytes; no sys.path injection.",
        "result": "Minimal internal bounded completion marker + SHA256 of actual published projection, EOF and actual raw waitpid facts. Exact spelling/codec to freeze in source claim. A zero exit/marker/digest alone is NEVER readiness; parent independently re-reads fixed protected projection and validates current native identities below. Provider stdout/stderr/foreign exception text never enter this marker/log.",
        "generation": "Bind operation to actual barrier.child object/PID/start_ticks, held noninheritable pidfd, protected helper socket held fd/fullidentity, verified release identity and start_mono_ns. Recheck actual Root helper liveness and endpoint before start, after operation, and before each consumer admission. Never use a cached caller Ready bool or current socket existence.",
        "projection_proof": "Parent obtains a typed held InstalledProjectionLease from fixed Root validator: actual fixed path, Root0:0 0444/nlink1 file+0755 protected parent/RW mount, full fd/path identity excluding ONLY atime, canonical closed v1 schema, actual boot/domain, actual verified release/receipt/table, exact digest from owned child, each selected row independently measured >= operation start and fresh now. Return lease contains actual held fd/identity + per-provider expiry, not self-reported verified=True.",
        "kernel_insertion": "After genuine barrier.poll succeeds in _helper_tick and no earlier owned observation debt, start operation without blocking tick. _helper_allows stays helper-only necessary condition; a separate actual installation lease gate in consumer start/_start_tick admits attestd only with >=1 current provider row and each runner only with its own current row. Helper may start before observation; missing owner/channel/budget means consumers HELD, never bypass.",
        "reaping": "Supervisor._reap is the SOLE parent waitid(P_ALL)/waitpid reaper. Recognize exact owned observation PID and deliver REAL unconverted raw waitpid status to ownership record with retained pidfd before generic non-Service reap discards it. No second parent waiter/poll waitpid race, no ECHILD=success or unknownstatus=success. Observer process may own/reap its own mediator children while alive; adopted descendant exit status/provenance routes through Kernel sole reaper after observer death. This is native bookkeeping, not a pluggable success callback. Pipe EOF, bounded frame, real reaping and independent protected projection validation all required.",
        "invalidation": "_invalidate_helper retires installation lease FIRST, starts bounded owned operation/process-group cancellation and dependent stop, then the existing helper signals. No replacement helper/observation can start until previous owned observation and old consumers reaped; unknown cleanup latches HELD and retains native pidfd/FD debt. Only fixed owned PIDs/process groups are signalled; no other active provider UID sweep for an ordinary row error.",
        "shutdown": "stop/_stop_tick/_abort/close include the new operation and adopted mediator descendants. Keep existing C9 applications25s/SSH3s/outer35s bounds; clamp cleanup to the existing stop window, not a new120s shutdown extension. No blocking wait/observe on SSH/control loop. Unconfirmed cleanup is explicit HELD debt, never reported complete by closing/forgetting fd.",
    },
    "coordinate_installed_contract_PROPOSAL": {
        "signature": "coordinate_installed(trusted_release:BrainRelease)->Path; separate from unchanged coordinate(trusted_release,selections)",
        "producer": "Use actual signed policy profiles + installed_providers() current inventory; no settings/models/last-login/desired-pin synthesis. One serial VERSION probe per supported installed provider via real observe_brain_version. Same signed table/tree/custody/current/receipt checks before/after.",
        "subset": "Publish ONE atomic NONEMPTY projection containing only genuinely current qualifying code rows. Existing v1 schema/Core decoder already allow missing providers. Failed/unsupported/missing-pin providers omitted and explicitly UNKNOWN/unpinned; child/parent diagnostics identify incomplete qualification, never all-installed/all-ready. Empty result has no success publication/consumer lease.",
        "legacy": "Original coordinate(selections), model requirements and all-requested/partial-failure tests/assertions/payloads stay exact. No refactoring that changes their atomic all-or-nothing semantics.",
        "provider_local": ["Unsupported parser/profile capability or missing pin => no probe/no row, explicit UNKNOWN; other supported rows remain eligible.", "Known operational VERSION nonzero with authentic raw terminal and cleanup COMPLETE => that provider only, if closed evidence survives mediator.", "Known output parse/missing/wrong version AFTER confirmed exited0/cleanup COMPLETE => provider only; no observation invented."],
        "whole_operation_held": ["Actual signed release/table/receipt identity/current/custody corruption, actual Root CLI tree/custody immutability failure.", "Actual boot/time-domain/helper-child/pidfd/socket-generation change or unknown authentication/transport failure.", "Unconfirmed helper/mediator/operation cleanup, lost raw status/owned process identity, unexpected implementation exception.", "Unsafe/corrupt/foreign existing projection or mount, common protected policy missing/invalid."],
        "common_validation": "Recheck common Root authorities before/after subset publication and independent parent lease admission. On common failure preserve existing bytes as evidence but do not accept prior projection as this attempt's success. Per-row ordinary failure cannot disable unrelated valid providers.",
        "classification_gap": "Current _mediator_child exit1/_decode_mediator VERSION_MEDIATOR_FAILED erases Root-peer versus CLI-exit/cleanup cause. Until a closed typed operational receipt preserves authentic terminal+COMPLETE, this unknown remains globally HELD. Do not parse foreign text or catch all StartupHeldError as row failures. Minimal extra producer API/source requirement belongs to current Source3 owner/Root claim, not this cache lease.",
    },
    "finite_budgets_and_renewal": {
        "existing_protected_values_ms": {"observation_max_age_ms":300000,"version_timeout_ms":10000,"version_frame_timeout_ms":5000,"version_cleanup_timeout_ms":120000,"helper_cleanup_timeout_ms":120000},
        "existing_caps": "Projection64KiB, row4KiB, <=4 currently supported Core providers, helper workers<=3 unchanged. Coordinator probes serially, at most one owned observation process. No added UID/cap/RSS/CLI slot/output/prompt limits.",
        "work_bound": "Use protected observation freshness as whole-operation work ceiling; it may only NARROW total existing per-probe limits. Current worst code path per probe is10000+5000+120000 plus additional120000 cleanup wait =255000ms; four sequential worst cases=1020000ms, so do NOT silently allow that aggregate under300000ms freshness. At deadline cancel/retain debt and return no common success; successful subset still needs actual freshness and cleanup.",
        "cleanup_bound": "Use existing protected helper_cleanup_timeout_ms120000, bounded native nonblocking progress; global stop clamps to remaining existing C9 stop bound. Timeout is not cleanup proof.",
        "expiry": "Per-provider valid_until is measured_mono_ns+min(projection_age, trusted Core/IMAGE age)ms, not published_mono_ns+age. Existing Core decode_specs already enforces measured-age at each read.",
        "renewal_required": "One boot publication expires after300000ms and is NOT continuous operational installation availability. Root must include an actual renewal owner in the coupled claim or explicitly keep continuous readiness incomplete. Never rewrite measured time, reuse desired pins as fresh observations, or accept old-generation files after helper replacement.",
        "safe_renewal_constraints": "Re-observe only through same actual native ownership path; each provider freshness/failure scope independent. Do not restart every healthy provider because one CLI is busy/fails; do not cancel a valid in-flight call/login merely to obtain VERSION. Expiry gates new admission, with existing uncertain call debit/cleanup preserved. Legit busy/slot/cleanup refusal cannot be mistaken for completed observation. Existing current qualified rows may remain usable only until their OWN actual expiry and only with same active native lease/release generation; merging/retaining them requires that held provenance, never arbitrary old-file adoption.",
        "renewal_choice_not_minted": "Exact renewal lead/retry scheduler/held-lease merge ABI is not selected in this read-only audit. No new hidden timing/default or extra helper worker is approved. Source claim must freeze it using existing trusted engineering values and prove no spin/all-provider outage. Cold one-shot plus omitted renewal cannot be labelled whole operational closure.",
        "minimal_concrete_renewal_candidate_for_Root_claim": "Native owner retains actual helper generation ready_mono_ns and held per-provider leases. Reobserve due providers serially before their own expiry using only existing VERSION budgets; expected busy/confirmed operational failure backs off under existing CONFIG_RETRY, not a new caller timer. Same-generation previously genuine rows may be retained only with unchanged Root release/boot/domain/held custody, measured>=actual current helper-ready fence and measured age still valid; timestamps never rewritten. Fresh rows require measured>=their probe start. Changed helper generation discards EVERY old lease and forbids adopting old file regardless of age. Parent keeps per-row retry/debt from closed native results, at most one operation. Exact Root-only generation-stamp/held-lease transfer ABI and retry derivation must be frozen before source; no ordinary failure of one provider removes another still-current valid row or kills its active CLI.",
    },
    "core_refresh_contract_PROPOSAL": {
        "actual_minimal_owner": "Core brain.py creates a named installation owner using existing installed_specs(same_owned_clock,max_age_ms=300000), same actual journal, and catalog cleared to tree=None before overlay. Bind once before runtime/server start; no deploy/SafeBox import or desired pin/state row.",
        "actual_service_lifecycle": "BrainService owns an actual bounded periodic/event-driven reader task, starts/stops/cancels/awaits it with the existing runtime/server, and wakes it at real HELLO/admission need. A Mapping setter or never-called port is insufficient. Use actual owned Clock and an existing finite transport wait/expiry bound, not a new hidden HUMAN timer; exact scheduler derives from current frame/age and is recorded by Root. Core server.py BrainServer-only channel-retirement/pre-HELLO fence is an explicit minimum claimed source dependency; current runtime.detach does NOT close _BrainChannel.writer and cannot be claimed as real channel or CLI cleanup.",
        "narrow_actual_refresh_flow": "1 Real Core reader obtains current protected snapshot. 2 Compute changed/removed tree pins only; keep all other catalog fields/models/settings/charter exact. 3 Gate new admission for changed providers while retaining durable pending slot/debit and existing call drain. 4 BrainServer closes/awaits only the actual mismatched provider sessions using its own _BrainChannel/server/writer/stamp and existing close bound; requires fresh HELLO, no synthetic detach acknowledgement. 5 Runtime installs narrow quiescent update, clears obsolete report/canary bindings, preserves journal/budget/invocation/probe owners. 6 Server real pre-HELLO refresh wakes/awaits same owner; dispatch final fence refuses stale snapshot and wakes owner rather than using an unchecked mutable Mapping. Core admin/listener remain available on ordinary missing/stale rows.",
        "api": "BrainRuntime.bind_installation(owner) before sessions/queue/start; owner exposes same clock/journal and a real protected snapshot read. Runtime.refresh_installation() atomically replaces ONLY catalog tree pins from that read; existing version/parser/model/account/signin metadata remain exact. Exact signatures freeze with Core owner, not a caller Ready bool.",
        "admission": "Fresh read before real attach/SO_PEERCRED HELLO echo solves late tree=None. Before new dispatch debit, forecast eligibility and authenticated signin start, enforce current installation snapshot so stale factory pins cannot silently persist. Keep admin/core service available on typed missing/stale projection, with UNVERIFIED; unexpected reader defects propagate.",
        "existing_sessions": "On removed/changed/expired pin, detach mismatched sessions using actual existing owner path, clear reports/canaries, preserve durable uncertain debit/slot until deadline. No synthetic CLI cleanup, signout, active account, B7 ACK or automatic SignInStart. Native IMAGE independently stops only affected runner on provider-local loss and all consumers on helper/common trust loss.",
        "none_to_observed": "Actual fixed protected projection arrives after factory; same live Core/Admin/server can accept the genuine runner on its next HELLO after fresh protected read. No restart of unrelated Core/admin and no default model needed.",
        "test_fixture_dependency": "Old positive factory reader spy asserts brain directory absent on every call. A new attach refresh necessarily runs after directory creation: exact later fixture-retarget claim required; retain its original ordering assertion for initial factory read and supply actual repeat-safe file fixture thereafter. Never suppress real refresh, weaken custody or fake uid/stat to keep old fixture green.",
    },
    "new_literal_selectors_PROPOSED_NOT_CREATED_OR_AST_QUALIFIED": [
        "tests/unit/deploy/test_brain_version_cold_start.py::test_no_observation_or_consumer_before_owned_helper_ready",
        "tests/unit/deploy/test_brain_version_cold_start.py::test_actual_installed_profiles_need_no_model_settings",
        "tests/unit/deploy/test_brain_version_cold_start.py::test_one_cli_operational_failure_leaves_other_observed_provider_usable",
        "tests/unit/deploy/test_brain_version_cold_start.py::test_common_release_clock_or_helper_change_invalidates_every_lease",
        "tests/unit/deploy/test_brain_version_cold_start.py::test_zero_child_exit_without_fresh_protected_projection_never_admits_consumers",
        "tests/unit/deploy/test_brain_version_cold_start.py::test_live_helper_replacement_retires_operation_before_new_generation",
        "tests/unit/deploy/test_brain_version_cold_start.py::test_stop_cancels_and_reaps_real_owned_observer_and_mediator",
        "tests/unit/deploy/test_brain_version_cold_start.py::test_kernel_sole_reaper_retains_exact_observer_raw_waitstatus",
        "tests/unit/deploy/test_brain_version_cold_start.py::test_unknown_mediator_failure_never_becomes_provider_local_success",
        "tests/unit/deploy/test_brain_version_cold_start.py::test_unknown_cleanup_retains_native_debt_and_ssh_control",
        "tests/unit/deploy/test_brain_version_cold_start.py::test_expired_row_never_reuses_old_generation_or_new_publication_time",
        "tests/unit/deploy/test_brain_version_cold_start.py::test_busy_provider_renewal_does_not_cancel_another_active_provider",
        "tests/unit/deploy/test_brain_version_cold_start.py::test_same_generation_renewal_retains_only_genuine_unexpired_rows_without_rewriting_time",
        "tests/unit/service/test_brain_installation_refresh.py::test_late_protected_projection_refreshes_same_runtime_before_real_hello",
        "tests/unit/service/test_brain_installation_refresh.py::test_partial_projection_keeps_missing_provider_unpinned_and_admin_available",
        "tests/unit/service/test_brain_installation_refresh.py::test_stale_removed_or_changed_pin_refuses_new_admission_without_refunding_debit",
        "tests/unit/service/test_brain_installation_refresh.py::test_refresh_never_changes_models_charter_or_creates_ready_book_rows",
        "tests/unit/service/test_brain_installation_refresh.py::test_changed_pin_closes_actual_old_channel_before_quiescent_new_hello",
        "tests/unit/service/test_brain_installation_refresh.py::test_actual_refresh_task_is_owned_and_cancelled_with_same_service",
        "tests/unit/service/test_brain_installation_refresh.py::test_unexpected_reader_error_is_not_masked_as_missing_installation",
    ],
    "existing_literal_selectors_AST_verified": selector_proof,
    "acceptance_debt": "No tests executed. Root must freeze Source3 ABI/typed failure and renewal ownership; claim exact coupled paths, write meaningful real FD/process + actual-file Core lifecycle controls, qualify native x86/ARM/actual Root0 and Core1001/RO-mount/kernel-context P0/source/artifact identity, integrated review then full phase gates/release/deploy. Existing Source4/new52/old39/Root native evidence reusable only on matching dependencies. This cache report closes no phase or production acceptance.",
})
save("input-pins.json", pins)
save("selector-proof.json", selector_proof)

# The audit did not write source or import it. Detect outside-owned dependency drift.
after = {relative: pin(WT / relative) for relative in SOURCE_PATHS}
drift = {relative:{"before":pins[relative],"after":value} for relative,value in after.items() if value != pins[relative]}
save("validation.json", {"source_imports":False,"source_edits":False,"native_tests":False,"Git":False,"Docker":False,"provider_calls":False,
    "reserved_request_absent_in_literal_selected_params":True,"existing_selectors_ast_valid":True,
    "source_pins_before_after_equal":not drift,"concurrent_declared_source_drift":drift,
    "prior_preflight_sha256_verified":True,"effective_plan_pins_unchanged":True,
    "proposed_new_selectors_not_claimed_collected":True})
save("READY.json", {"state":"CACHE_ONLY_PREFLIGHT_READY_FOR_ROOT_CLAIM_REVIEW","report_sha256":sha((OUT/"report.json").read_bytes()),
    "inputs_sha256":sha((OUT/"input-pins.json").read_bytes()),"selectors_sha256":sha((OUT/"selector-proof.json").read_bytes()),
    "validation_sha256":sha((OUT/"validation.json").read_bytes()),"prepare_sha256":sha(Path(__file__).read_bytes()),
    "source_lease_taken":False,"native_run":False,"remaining_contract_decisions":["Closed typed operational VERSION failure survives mediator without hiding unknown cleanup/authentication","Exact native observation owner and per-provider freshness/renewal provenance scheduling","Core actual late-refresh owner + separately claimed repeat-reader/FD3 fixture inputs"]})
print(json.dumps({"state":"PREFLIGHT_READY","report":str(OUT/"report.json"),"report_sha256":sha((OUT/"report.json").read_bytes()),"READY_sha256":sha((OUT/"READY.json").read_bytes()),"source_drift":drift},sort_keys=True))
