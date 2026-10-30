from pathlib import Path
import hashlib
import json
import re
import subprocess
import tomllib

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/account-custody-v1"
packets = [
    (base / "core-producer/ready-static.json", "8c7546f074626db73724d9dbb1f265c090b1714d7f91b23cf2bb600f993767aa", "source"),
    (base / "helper/ready-static.json", "55735e0e1aa9198560a2d5c6735f5881d6f0722dfdab2a6d6fd1d9c5e3680294", "source_sha256"),
    (base / "safebox/READY.json", "d7822d4d978eae1dbc9827b4d332248dd3e9d89834306a818ceb993000ea616e", "owned_source"),
]
pins = {}
for path, pin, key in packets:
    assert hashlib.sha256(path.read_bytes()).hexdigest() == pin, path
    packet = json.loads(path.read_text(encoding="utf-8"))
    for name, value in packet[key].items():
        digest = value if isinstance(value, str) else value["sha256"]
        assert hashlib.sha256((repo / name).read_bytes()).hexdigest() == digest, name
        assert b"\r" not in (repo / name).read_bytes()
        pins[name] = digest
assert len(pins) == 11
mf = repo / "src/trader_safebox/data/MANIFEST.toml"
original_mf = mf.read_bytes()
before_mf = tomllib.loads(original_mf.decode("utf-8"))
manifest = original_mf.decode("utf-8")
sb_paths = [name for name in pins if name.startswith(("src/trader_safebox/", "tests/safebox/"))]
assert len(sb_paths) == 4
for name in sb_paths:
    pattern = re.compile(r'(\[\[file\]\]\npath = "' + re.escape(name) + r'"\nkind = "FILE"\nsha256 = ")[0-9a-f]{64}(")')
    matches = list(pattern.finditer(manifest))
    if matches:
        assert len(matches) == 1
        manifest = pattern.sub(lambda match: match[1] + pins[name] + match[2], manifest)
    else:
        assert not any(row["path"] == name for row in before_mf["file"])
        manifest += '\n[[file]]\npath = "' + name + '"\nkind = "FILE"\nsha256 = "' + pins[name] + '"\n'
after_mf = tomllib.loads(manifest)
before_rows = {row["path"]: row for row in before_mf["file"]}
after_rows = {row["path"]: row for row in after_mf["file"]}
for name, row in before_rows.items():
    if name not in sb_paths:
        assert after_rows[name] == row, name
assert {key: value for key, value in before_mf.items() if key != "file"} == {key: value for key, value in after_mf.items() if key != "file"}
for row in after_mf["file"]:
    assert hashlib.sha256((repo / row["path"]).read_bytes()).hexdigest() == row["sha256"], row["path"]
assert mf.read_bytes() == original_mf
mf.write_text(manifest, encoding="utf-8", newline="\n")
clock = {
    "format": "p6.private-helper-clock-v2-claim.v1",
    "scope": "SI IMAGE trust anchors385/458-460/792 and private helper; engineering metadata refinement, not MATRIX/public raw6/R7/AttestFrame/INVARIANT amendment. TW2 remains byteexact; no ctypes/cffi/native-import/subprocess escape in SAFE_BOX.",
    "request": {"helper_mode": "CLOCK", "helper_version": 2, "nonce": "<fresh64lowerhex>"},
    "reply_fields": ["helper_reply", "helper_version", "nonce", "peer_pid", "peer_uid", "peer_start_ticks", "boot_id", "time_namespace", "measured_mono_ns", "peer_proc_dev", "peer_proc_ino", "peer_ns_dev", "peer_ns_ino"],
    "reply_constants": {"helper_reply": "CLOCK", "helper_version": 2, "peer_uid": 1120},
    "root": "Authenticate same AF_UNIX SO_PEERCRED1120/pid>0 before input; request supplies NO pid/uid/path/domain. Native protected proc/fstatfs/openat2 +held root/process/ns descriptors, own mountinfo for peer path, status real/effective/saved/fsuid1120, process start ticks and pidfd liveness/context beforeafter; Root current-domain MUST equal peer current-domain before Root monotonic stamp. all3absent nativeverified both =>conditionalglobal; present-time read denied/unknown/unsupported/partial/mutating/different domain HELD, no capability/setns addition. Recheck socket peer before reply.",
    "no_launch": "Intercept bounded strict CLOCK before policy.resolve/UID notice/CLI lease/sweep. Return distinct ClockObservation metadata, never Exit/raw wait/cleanup success or SCM_RIGHTS. Existing no-UID EOF retirement and worker limits unchanged. Native failure fixed HELD, no filewrite/provision/provider/paid request.",
    "client": "Actual uid1120 +rootuid0/pid>0 SO_PEERCRED before bytes; canonical closed duplicate-free reply/nonce/native own pid+start/boot and own process/ns fd/path anchors; rootmono lies in own Clock before/after bracket only after validated domain. Root certificate is DATA from actual native owner, no verified boolean.",
    "concurrency": "NEVER nested CLOCK after opening credential helper stream. Initial bind/for_call may refresh via CLOCK before credential connection. HelperClient refreshes/checks before connect, then post-root-auth/prebytes revalidate uses cached proof ONLY; expired/missing/changed anchor refuses/close, no fallback or RPC while credential worker waits. Cache lives <=existing helper frame_timeout_ms and actual same local process/boot/domain/anchors. No helper worker count/CLI capacity/budget/time increase.",
    "identity_port": "Shared SAFE_BOX identity.py pure DATA ContextIdentity+IdentityPort. HelperClient async measure() performs native Root CLOCK and returns actual own SafeBox Clock reading after verified peer-domain equality; measure_cached() performs local process/boot/ns anchor+existing frame-age checks and returns actual own Clock stamp, NEVER wire. AccountBindings initial reader uses measure, revalidate uses measure_cached; no caller namespace label.",
    "leases": {
        "coreworker": ["deploy/router/brain_clock_probe.py", "tests/unit/deploy/test_brain_clock_probe.py"],
        "helperworker": ["deploy/router/brain_account_homes.py", "deploy/router/brain_root_policy.py", "deploy/router/brain_spawn_helper.py", "tests/unit/deploy/test_brain_account_homes.py"],
        "signedworker": ["src/trader_safebox/attestd/identity.py", "src/trader_safebox/attestd/accounts.py", "src/trader_safebox/attestd/execution.py", "src/trader_safebox/attestd/helper_client.py", "tests/safebox/attestd/test_accounts.py"],
        "ROOT": ["production glue/supervisor/mount/context/MF/grants/docs/Git/native/release"]
    },
    "native_probe_API": "ClockProbe.measure()->ClockStamp(boot_id,time_namespace,monotonic_ns); observe_peer(pid,uid,gid)->PeerStamp(same stamp plus peer_pid/uid/start_ticks/proc_dev/ino/ns_dev/ino). Pure data types belong native probe; ROOT same-loaded Home adapter wraps native values into Home KernelStamp/PeerKernelStamp. No module-import from Core/SAFE_BOX into IMAGE. Actual root UID/main thread required; fixed protected coordinator native guard2449 reused without altering it.",
    "acceptance": "Exact codec/noFD/nonce/foreignUID/PID drift/exit/anchor mutations/expired cache/zero credential bytes, same-stream deadlock prevention, no CLI/UID lease on CLOCK; native Root actual peer and rights limitations preserved. Root actual target rights/UID mapping/P0 still UNRUN. No phase acceptance inferred."
}
clock_path = base / "clock-v2-contract.json"
clock_path.write_text(json.dumps(clock, indent=2) + "\n", encoding="utf-8", newline="\n")
clock_sha = hashlib.sha256(clock_path.read_bytes()).hexdigest()
(base / "first-source-adoption.json").write_text(json.dumps({"source": pins, "manifest_only_exact4_FILE_rows_changed": True, "clock_contract_sha256": clock_sha, "native": "UNRUN", "production_ports_missing_not_READY": True}, indent=2) + "\n", encoding="utf-8", newline="\n")
path = repo / "docs/HANDOFF.md"
original = path.read_bytes()
lines = original.decode("utf-8").splitlines()
i = next(i for i, line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[i] = "- **P6 integrated startup CURRENT CLAIM (ROOT01a187fc / win-naji):** Whole6 OPEN then7then8. IR13 minimal00eacaaf/1950/ZIPbcbc actualrepairB4PASS57c9776e withoriginalrealguardB1FAIL15fc85dd preserved; SAMEbatchreview40889c14 closesIR01-13 at00e (noopenreviewfinding there, notphaseacceptance). Prior clockB143/arch4 andliveB50/arch4 qualified; no passed replay. ActualARM82e attempted195but INFRA_BUSY PR52/no tests/ownrunremoved/sourceheld; production/rootUID/P0/RO targetUNRUN. Accountsource11 nowadopted Core3 ae99c298/0edda177/e3f9e1bd, IMAGE4 a40b5b13/baba54b0/5829f6af/948b72f1, SAFEBOX4 61a5c345/9103aa50/dcb75d7b/a99854c3; strictstaticGREEN. Coregenuinejournalfsync->raw6hashcontext andexactLOGIN12/minttip/retirement, IMAGErootcatalog+durableone-shotleasebeforeHOME, SAFEBOXCoreROreader/privatev2binding implemented; productionCore/Admin/attestd/mount andactualClockproducer remainOPEN. MFONLY2existingFILEhash+2newFILE rows refreshed, oldrows/kinds/deps/TW2/INVARIANT unchanged. Firstnew ordinary39Core+41IMAGE+SAFEBOXliteralnodes andaffectedold23 nativeUNRUN; Root14controls alsoUNRUN. NEW CLOCKprivatev2 CLAIM " + clock_sha + ": nativeRootpeer observer2files/coreworker +metadata-noCLI dispatcher/helperworker +purestdlibidentity/helpercodec/signedworker. RootderivedSO_PEERCREDpeer, actualnativeproc/pidfd/start/descriptor proof/current-domain equality beforeRootmono; strictnonce+ownpid/boot/anchors; postconnectrevalidationcachedONLYwithinexistingframe toavoidnestedhelperRPC/deadlock, no extra CLI/workers/budgets/capabilities. TW2ctypesblock respected, no waiver/importescape/fakeglobal/metadataExit. Nextfirstaccountnative/architecture, implementprivateCLOCKandRootproductionglue. IMAGEselectioncaller/helperbarrier/approvedbaseline/SI9/STATUS/canary/logout/currentartifacts/fullauthoritativegates/mutations/target/verifiedmainmerge/release/deploy remainOPEN. PR48draft/unready/noauto-merge; sync81866LOCK_BUSY respected/no deployment or Kimi message."
i = next(i for i, line in enumerate(lines) if line.startswith("| P6 real account context and per-account HOME |"))
lines[i] = "| P6 real account context and per-account HOME | ROOT01a187fc / three workers / win-naji | SOURCE11/static adopted: Core3 genuinefsync+raw6context+LOGIN12+retirement; IMAGE4 rootleasedper-accountHOME/durableclaim; SAFEBOX4 CoreRO+binding/privateencoder. Exact sourcefirst-source-adoption.json; nativeUNRUN39+41+SBoxnodes/affected23/Root14. ActualidentityNoneHELD, nofakeREADY. Rootproductionglue/mounts and CLOCKnativeproducer next; STATUS/canary/logout remainOPEN. |"
i = next(i for i, line in enumerate(lines) if line.startswith("| P6 IR13 guarded Core clock |"))
lines[i] = "| P6 IR13 guarded Core clock | ROOT01a187fc / win-naji | Boundedrepairqualified00e/1950/ZIPbcbc B4PASS57c9776e andsamebatch40889 closesIR13; originalrealguardbaselineB1FAIL15fc preserved. ONLYnamespace-open flags|O_PATH; entiremoduleASTotherwiseexact/test34eaheld andprotectionsstill0/077/core0/EACCES. Actual1001/P0/ARM protectedCore proof remainsOPEN, notwhole6 acceptance. |"
row = "| P6 native peer CLOCK and Frozen boundary | ROOT01a187fc / coreworker+helperworker+signedworker / win-naji | CLAIM clock-v2-contract.json SHA" + clock_sha + "; native IMAGEobserver2files, existingRootprivate metadata dispatcher4, SAFEBOXpureDATAidentity+codec5. No TW2/INVARIANT/publicschema/MATRIX waiver. Root-current/actualpeer domain mustequal; unknown rights/native denialHELD. Strict peerPID/start/boot/anchors/nonce, cachepostconnect<=existingframe/no nestedRPC/workercapchange. Source/static/native UNRUN. |"
assert not any(line.startswith("| P6 native peer CLOCK and Frozen boundary |") for line in lines)
i = next(i for i, line in enumerate(lines) if line.startswith("| Phase 6 full closure ("))
lines[i] = "| Phase 6 full closure (ChatGPT provider and shared harness) | ROOT01a187fc / win-naji; PR48 | Whole6OPEN. IR01-13reviewCLOSED at00e withactualboundedproofs/originalREDs; accountSOURCE11/staticadopted/firstnativeUNRUN. PrivateCLOCK/actualproducer/factory/mount/STATUS/SI9/approvedbaseline/IMAGEcaller/currentartifact/fullgate/mutation/target/merge/release/deploy remainOPEN. |"
lines.insert(i + 1, row)
i = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[i] = "- 2026-10-30 (ROOT الحالي): نجح إصلاح حمايةCoreفي4حالات وأغلقه المراجع، معحفظالفشل الأصلي. ملفات ربط الحسابات الأحد عشر محفوظة وفحوص مصدرها ناجحة؛ فحصها الأول التالي. يبدأ قياسCLOCKعندخدمةRootدونكسرقيدالخزنة، ولازيادةلسعةالتداول. السادسة كاملة مفتوحة."
assert path.read_bytes() == original
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for command in (["git", "add", *pins, "src/trader_safebox/data/MANIFEST.toml", "docs/HANDOFF.md"], ["git", "commit", "-m", "feat(p6): bind real account contexts to leased per-account CLI homes"], ["git", "push", "origin", "claude/p6-attestd-runkinds"]):
    subprocess.run(command, cwd=repo, check=True)
print(json.dumps({"clock_contract_sha256": clock_sha, "source_files": len(pins)}), flush=True)
