from pathlib import Path
import hashlib
import importlib.util
import json
import os
import stat

R = Path("C:/Users/NSDAA/CRYPTO")
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
P = B / "router-target-selector-formal7-preparation-v1/formal-v2"
C = P / "current26e-preparation-v1"
O = C / "b-legs-preparation-v1/actual-b-full7-b-v1"
ROOT = B / "router-target-selector-b-archive-repair-v1"
T = ROOT / "r1"
D = Path(__file__).parent
SOURCE = {"head": "41a7dcedfafbb21a93f618e206925989a8153444", "tree": "b8a630efb05eee4eac333963ae540b37483fa6bd", "count": 2487}


def native(path): return "\\\\?\\" + str(path) if os.name == "nt" else str(path)
def sha(raw): return hashlib.sha256(raw).hexdigest()


def read(path):
    with open(native(path), "rb") as stream: return stream.read()


def signature(info): return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_mode


def census(folder):
    files, dirs, todo = {}, set(), [folder]
    while todo:
        base = todo.pop()
        with os.scandir(native(base)) as entries:
            for entry in entries:
                assert entry.name.casefold() != "bootstrap.toml" and entry.name not in (".", "..")
                path = base / entry.name
                # Windows DirEntry.stat may have st_nlink/ino/dev placeholders.
                info = os.lstat(native(path))
                assert not stat.S_ISLNK(info.st_mode) and not getattr(info, "st_file_attributes", 0) & 0x400
                relative = path.relative_to(folder).as_posix()
                if stat.S_ISDIR(info.st_mode):
                    dirs.add(relative); todo.append(path)
                else:
                    assert stat.S_ISREG(info.st_mode) and info.st_nlink == 1
                    files[relative] = signature(info)
    return files, dirs


repair_raw = read(T / "RESULT.json")
assert sha(repair_raw) == "f532cbe461a9431473c16784e70052c76bda2303f5dfde1194389adcc57160a8"
repair = json.loads(repair_raw)
assert repair["status"] == "ARCHIVE_COPIES_AND_ORIGINAL_B_RECEIPTS_QUALIFIED" and repair["primary_error"] is None and not repair["after_errors"]
assert repair["old_results_rewritten"] is False and repair["component_acceptance"] is False
assert sha(read(P / "DISPATCHER.py")) == "f4d6ff4d9ee27eb3b9390776d879a6a52f60e54971af977984ff41150876b209"
spec = importlib.util.spec_from_file_location("pure_b_artifact_checks", P / "DISPATCHER.py")
f4 = importlib.util.module_from_spec(spec); spec.loader.exec_module(f4)
release = json.loads(read(O / "RELEASE.json"))
assert release["origin_main"] == release["default_merge_base"] == "26e25763635393fbf231bfbbd94b194acb3bc5be"
current = json.loads(read(C / "BEFORE.hashes.json"))
checks = {}
for key, leaf in (("x86B", "x"), ("armB", "n")):
    work = R / ".claude/worktrees" / ("p6-target206-b-full7-b-v1-" + key.lower() + "-" + SOURCE["head"][:9])
    label = "FORMAL206-" + key + "-" + SOURCE["head"][:9]
    source, dest = work / ".cache/linux-gate" / label, T / leaf
    sm, sd = census(source); dm, dd = census(dest); manifest = repair["copied"][key]
    assert set(sm) == set(dm) == set(manifest) and sd == dd
    hashes = {name: sha(read(source.joinpath(*name.split("/")))) for name in sm}
    assert hashes == manifest and all(sha(read(dest.joinpath(*name.split("/")))) == value for name, value in hashes.items())
    assert census(source) == (sm, sd) and census(dest) == (dm, dd)
    receipt = json.loads(read(dest / "receipt.json")); old_job = json.loads(read(O / key / "RESULT.json"))
    assert old_job["qualified"] is False and old_job["exit"] == 0 and old_job["primary_error"] is None
    assert all(set(error) == {"archive"} and "[WinError 206]" in error["archive"]["message"] for error in old_job["finalization_errors"])
    assert all(receipt[side][name] == SOURCE[name] for side in ("before", "after") for name in ("head", "tree"))
    assert receipt["before"]["tracked_files"] == receipt["after"]["tracked_files"] == 2487
    assert receipt["before"]["tracked_index_sha256"] == receipt["after"]["tracked_index_sha256"]
    assert receipt["identity"] == "PROVEN_CLEAN_AND_UNCHANGED" and receipt["exit"] == 0 and receipt["label"] == label
    assert sha(read(R / ".cache/integration/receipts" / (label + ".json"))) == manifest["receipt.json"] == old_job["receipt_sha256"]
    summary_name = next(name for name in manifest if name.endswith("/summary.json"))
    summary = json.loads(read(dest.joinpath(*summary_name.split("/"))))
    if key == "armB":
        inner_name = next(name for name in manifest if name.endswith("/router-result.json"))
        inner = json.loads(read(dest.joinpath(*inner_name.split("/"))))
        f4.join_native(summary, inner, receipt, target=f4.TARGETS[key], leg="B", scope=release["actual_affected_paths"], count=2487, label=label)
        report = inner["steps"]["pytest-B"]["report"]
        assert report["outcomes"] == {"passed": 1983}
    else:
        assert summary["verdict"] == "GREEN" and not summary["findings"] and all(step["exit"] == 0 for step in summary["steps"].values())
        report = summary["steps"]["pytest-B"]["report"]
        f4.check_x86_report(report)
        assert report["outcomes"] == {"passed": 1982, "skipped": 1}
        assert receipt["scope"] == {"base": release["default_merge_base"], "delta": False, "required": release["actual_affected_paths"]}
    before = json.loads(read(O / (key + "-before.hashes.json"))); after = json.loads(read(O / (key + "-after.hashes.json")))
    bm = json.loads(read(O / (key + "-before.metadata.json"))); am = json.loads(read(O / (key + "-after.metadata.json")))
    assert before == after == current and len(before) == 2487 and bm == am and bm["source"] == SOURCE
    assert all(before[name] == pin for name, pin in f4.SOURCE3.items())
    checks[key] = {"file_count": len(sm), "all_source_copy_bytes_match_manifest": True, "all_directory_names_equal": True,
                   "source_copy_metadata_held": True, "receipt_sha256": manifest["receipt.json"], "summary_sha256": manifest[summary_name],
                   "outcomes": report["outcomes"], "strict_source_scope_report_join": True,
                   "all2487_RAW_before_after_current_equal": True, "old_qualified_false_preserved": old_job["qualified"] is False}
assert all(sha(read(Path(path))) == pin for path, pin in repair["original_record_pins"].items())
controller = json.loads(read(O / "RESULT.json"))
assert controller["status"] == "INCOMPLETE_OR_UNQUALIFIED_B_LEGS" and controller["owned_chains_drained"] and not controller["finalization_errors"]
baseline = json.loads(read(O / "baseline/armB.json")); post = json.loads(read(O / "after/armB.json"))
f4.check_metrics(f4.TARGETS["armB"], baseline, idle=True); f4.check_metrics(f4.TARGETS["armB"], post, idle=True)
assert f4.events(baseline) == f4.events(post)
assert all(baseline[key] == post[key] for key in ("mount_namespace", "data", "lock", "venv", "venv_marker"))
result = {"status": "INDEPENDENT_SHORT_ARCHIVES_AND_CURRENT_B_DATA_VERIFIED", "repair_receipt_sha256": sha(repair_raw),
          "source": SOURCE, "per_leg": checks, "native_B_cleanup": {"removed": True,
          "private_absent": post["private"].get("error_type") == "FileNotFoundError", "lock_blank": post["lock_record"]["value"] == "",
          "owned_pytest_processes": post["owned_pytest_processes"], "oom_events": f4.events(post), "stable_data_mount_lock_venv": True},
          "all_original_record_pins_unchanged": True, "old_controller_status_preserved": controller["status"],
          "archive_repair_is_not_test_reexecution": True, "component_final_admission": "ROOT_ONLY", "whole_phase_acceptance": False,
          "observer_no_copy_git_ssh_docker_tests": True, "observer_source_sha256": sha(read(Path(__file__)))}
(D / "RESULT.json").write_bytes((json.dumps(result, indent=2) + "\n").encode("utf-8"))
print(json.dumps({"sha256": sha(read(D / "RESULT.json")), "per_leg": checks, "oom": f4.events(post)}))
