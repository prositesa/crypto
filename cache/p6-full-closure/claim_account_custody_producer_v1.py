from pathlib import Path
import hashlib
import json
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/account-custody-v1"
base.mkdir()
audit = root / ".cache/p6-full-closure/home-account-producer-v2/report.json"
assert hashlib.sha256(audit.read_bytes()).hexdigest() == "b50bd2e373891ec95c052955b5d8bdfb150d6cc608b0cffe7b3dba61b2a8f952"
plans = {
    ".cache/brain-design/PLAN.md": "854c7307d482689a702533fac15ff865ad89749dada4db6f35532d8b91f8b2aa",
    ".cache/linux-design/PLAN.md": "39918b4daaacbcf41361c751b203d5510f044552c6d5f105a37810fe41c552da",
    ".cache/si-design/PLAN.md": "fef05b2e40ea02e62e37617df66406fcff3d31e87b0574bfb7145f1d9bbddd9d",
    "docs/spec/RULES-PRECEDENCE.md": "ebf5124fe6c341c28a9df99a0bc61149d7ff9dc16a6e804531ca6e9ff2f074fe",
}
for name, pin in plans.items():
    assert hashlib.sha256((root / name).read_bytes()).hexdigest() == pin, name
claims = {
    "coreworker": ["src/trader/agent/brain/runtime.py", "src/trader/sys/service/brain_account_context.py", "tests/unit/service/test_brain_account_context.py"],
    "helperworker": ["deploy/router/brain_account_homes.py", "deploy/router/brain_root_policy.py", "deploy/router/brain_spawn_helper.py", "tests/unit/deploy/test_brain_account_homes.py"],
    "signedworker_reserved_after_IR13": ["src/trader_safebox/attestd/accounts.py", "src/trader_safebox/attestd/execution.py", "src/trader_safebox/attestd/helper_client.py", "tests/safebox/attestd/test_accounts.py"],
    "ROOT": ["src/trader/sys/service/brain.py", "src/trader/sys/service/brain_admin.py", "src/trader_safebox/attestd/runtime.py", "deploy/router/supervisor_image.py", "Docker/context/MANIFEST/grants/docs", "all Git/native/qualification/release operations"],
}
abi = {
    "format": "p6.account-custody-implementation-claim.v1",
    "goal": "Actual existing Core journaled account -> protected one-operation context -> admitted attestd -> root-leased per-account HOME. No active-account or official identity inference.",
    "effective_owner": "Same Phase6; Brain171 +AMENDMENT6, SI4.7:786 public raw6 and:792 private root helper, SI4.9:922 closed MATRIX untouched; read-audit b50bd2e. This engineering private envelope does not change CallRun6/R7/AttestFrame/table/peers/recipients/domain/ceilings/INVARIANT.",
    "plans": plans, "write_claims": claims,
    "export": {
        "root": "/run/trader-brain-context", "mount": "distinct CoreRW/attestdRO/IMAGErootRO; never socket-only or observed-install mount",
        "root_custody": "root0:0/0755; calls and login dirs1001:1001/0755; regular canonicalASCII+LF files1001:1001/0444/nlink1; protected held-dir/native mount/no-follow/path+fd beforeafter identity excluding onlyatime; failure refuses",
        "cap_bytes": 8192,
        "call_filename": "calls/<strict_actual_call_id>.<raw6_sha256>.json",
        "call_fields": ["format", "call_id", "call_payload_sha256", "provider_id", "runner_uid", "account_id", "kind", "model", "episode_id", "boot_id", "time_namespace", "issued_mono_ns", "expires_mono_ns", "start_nonce", "request_sha256", "dispatch_record_hash", "invocation_record_hash"],
        "call_format": "brain.account-call-context.v1",
        "login_filename": "login/<provider_id>.json",
        "login_fields": ["format", "provider_id", "runner_uid", "account_id", "core_signin_session_id", "account_add_record_hash", "signin_admin_record_hash", "boot_id", "time_namespace", "issued_mono_ns", "expires_mono_ns", "start_nonce"],
        "login_format": "brain.account-login-context.v1",
        "lifetime": "actual existing Core issue/deadline, narrowed to min(actual deadline, issued+300000ms); staging ceiling is ROOTengineering and never extends existing sign-in/call/HUMAN deadline; only exact matching measured boot/time domain",
        "authority": "CALL publish only after actual AiInvocationRecord fsync before send; digest independently equals unchanged actual canonical raw6 body, no stream prefix/LF. LOGIN only actual fsynced Core AccountAdd/SignInStart/pending session, retire at cancel/terminal/sessionloss. No actor=true/lastlogin/providerglobalactive/ordinal-as-credential-generation.",
    },
    "private_helper_v2": {
        "schema": "Existing private payload plus exact fields helper_version=2, account_id, context_ref, context_sha256; envelope version separate from existing v1 SCM_RIGHTS/completion protocol.",
        "context_ref": "strict generated relative calls/<callid>.<payloadsha>.json or login/<provider>.json ONLY, not caller HOME or general path",
        "mode": "Credential-using LOGIN/CALL require v2+matching context. VERSION retains existing frozen installation-probe path and bounds; uncorrelated STATUS/LOGOUT/REMOVE stay HELD until their genuine separate context/ABI, not fake READY. No legacy unbound credential launch fallback.",
        "validation": "Root independently reads protected Core context from own RO view, binds format/mode/provider/account/kind/model/purpose/freshness and exact context SHA; attestd also checks raw6 SHA/callid/provider/runnerUID/lineage before render/helper sideeffects under existing SlotPool.",
    },
    "root_home": {
        "home": "/home/ai/<provider-without-_cli>/accounts/<strict_account_id>/home",
        "catalog": "/data/brain/account-homes, root0:0/0700, persistent canonical metadata and durable per-operation claim records; no credential contents/email",
        "custody": "Dedicated exact ai-owned0700 provider/accounts/account/home chain plus heldfd/cataloginode proof. Do not relax existing generic root ancestor judge or credential metadata rules; root never adopts/imports legacy credentials or unmanaged pre-existing homes.",
        "ordering": "resolve only bounded pure selection/RO validation; root UID lock +notice ACK+sweep MUST precede provision/claim/spawn; private leased prepare hook. LOGIN creates only its newly owned empty HOME; CALL opens registered existing HOME only. Revalidate after locks, durable one-shot claim fsync before spawn; uncertain/restart claims HELD, never memory-only replay set/refund/new retry identity.",
    },
    "APIs": {
        "Core": "InvocationContextPublisher Protocol hook only in CoreInvocationProducer after actual append; concrete AccountContextPublisher in service module. Root wires mandatory concrete production owner and actual LOGIN journal hook; workers never import harness/SafeBox from Core.",
        "SAFE_BOX": "AccountBindings.bind(profile,account_id) LOGIN and for_call(bound_call) CALL. Existing AccountBinding may gain ONLY opaque context ref/digest metadata required by private encoder; no caller-home authority or credential generation. Reader verifies exact native uid/custody/RO/context. Root wires RuntimeInputs and HelperExecution.",
        "IMAGE": "AccountHomes.prepare_login/open_existing/check with actual fixed context read/catalog/home proof. RootPolicy/private resolver and helper leased preparation consume it, never bare account label alone.",
    },
    "readonly": "All existing tests initially READONLY; after new native result Root may separately claim fixture-only retarget preserving payload/assertions/coverage. Existing clock IR13/tests and startup/control/selection files not in worker claims. No Git/native/MF/grants/docs by workers.",
    "acceptance": "Source/static/differential/new native/lifecycle+replay+custody controls, then affected old fixtures/architecture, same integrated review/full authoritative gates/target root+RO/P0/signed release/current artifacts required. Component implementation never closes whole6; genuine STATUS/canary/logout/charter/SI9 remain separately OPEN.",
}
(base / "contract.json").write_text(json.dumps(abi, indent=2) + "\n", encoding="utf-8", newline="\n")
pins = {name: hashlib.sha256((repo / name).read_bytes()).hexdigest() for files in claims.values() for name in files if (repo / name).is_file()}
(base / "source-before.json").write_text(json.dumps(pins, indent=2) + "\n", encoding="utf-8", newline="\n")
contract_sha = hashlib.sha256((base / "contract.json").read_bytes()).hexdigest()
row = "| P6 real account context and per-account HOME | ROOT01a187fc / coreworker+helperworker; signedworker afterIR13 / win-naji | CLAIM same6 actual prerequisite, auditb50bd2e and canonical.cache/account-custody-v1/contract.json SHA" + contract_sha + ". Three disjoint leases: Corepublisher+runtimehook3, IMAGErootcatalog/privatev2/leasedprepare4, SAFE_BOXreader/privateencoder4 reserved afterIR13. Rootproductionglue/docs/grants/native. CallRun6/R7/AttestFrame/MATRIX unchanged; realjournal context/raw6digest andsingle-operationrootclaim bind plannedper-accountHOME, no globalactive/STATUS/authclaim. Oldtests initiallyREADONLY; source/static/nativeUNRUN. |"
for checkout, prefix in ((repo, "- **P6 integrated startup CURRENT CLAIM"), (root, "- **Phase 6 CURRENT FULL CLOSURE")):
    path = checkout / "docs/HANDOFF.md"
    original = path.read_bytes()
    lines = original.decode("utf-8").splitlines()
    assert not any(line.startswith("| P6 real account context and per-account HOME |") for line in lines)
    i = next(i for i, line in enumerate(lines) if line.startswith("| Phase 6 full closure ("))
    lines.insert(i + 1, row)
    i = next(i for i, line in enumerate(lines) if line.startswith(prefix))
    lines[i] += " NEW same6 genuineaccountproducer CLAIM contract" + contract_sha[:16] + " (Corejournal->protectedcontext->attestd->rootleasedper-accountHOME), disjointsource3+4 nowreleased; SAFE_BOX4reserved afterIR13. Rootglue+targetpending, no unrelatedphaseexpansion; officialrouter waits clean adopted source."
    i = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
    lines[i] += " وبالتوازي بدأ ربط سياق الحسابات وHOMEالمنفصل وفق الخطة، دون تغيير رسائلCallRunأوسلطةالتداول."
    assert path.read_bytes() == original
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    branch = "claude/p6-attestd-runkinds" if checkout == repo else "main"
    for command in (["git", "add", "docs/HANDOFF.md"], ["git", "commit", "-m", "docs(p6): claim real account context and leased HOME producers"], ["git", "push", "origin", branch]):
        subprocess.run(command, cwd=checkout, check=True)
print(contract_sha, flush=True)
