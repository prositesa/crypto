"""Zip and remove the repository-tree copies and pytest temp roots under Claude's p7-p10 cache folder
(user approval 2026-11-18 «اي»).

Targets: every directory that is a repository copy root (holds pyproject.toml and src/), and every child of a `pt`
directory (pytest temp roots). Each target becomes <target>.zip beside it (zip files are not mirrored), verified
(testzip, member count == file count), then the directory is removed. The protected legacy names
(deploy/router/bootstrap.example.toml, deploy/router/bootstrap.toml) are never read or zipped; they go with the
directory. Logs, JSON and diffs outside the targets stay. Writes a JSON report.
usage: zip_repo_copies.py <root> <report.json> [--dry-run]
"""
import json
import os
import shutil
import stat
import sys
import zipfile

PROT = {"deploy/router/bootstrap.example.toml", "deploy/router/bootstrap.toml"}


def long(p: str) -> str:
    p = os.path.abspath(p)
    return p if p.startswith("\\\\?\\") else "\\\\?\\" + p


def on_error(func, path, _exc):
    os.chmod(path, stat.S_IWRITE)
    func(path)


def targets(root: str) -> list[str]:
    found = []
    for dp, ds, fs in os.walk(long(root)):
        if "pyproject.toml" in fs and "src" in ds:
            found.append(dp)
            ds[:] = []
            continue
        if os.path.basename(dp) == "pt":
            found.extend(os.path.join(dp, d) for d in ds)
            ds[:] = []
    return found


def main() -> None:
    root, report_path = sys.argv[1], sys.argv[2]
    dry = "--dry-run" in sys.argv
    report = {"dry_run": dry, "zipped": [], "failed": [], "files": 0}
    for t in targets(root):
        files = []
        for dp, _ds, fs in os.walk(t):
            for f in fs:
                full = os.path.join(dp, f)
                rel = os.path.relpath(full, t).replace(os.sep, "/")
                if rel in PROT:
                    continue
                files.append((full, rel))
        zpath = t + ".zip"
        if os.path.exists(zpath):
            report["failed"].append({"dir": t, "reason": "zip already exists"})
            continue
        if not dry:
            with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as z:
                for full, rel in files:
                    z.write(full, rel)
            with zipfile.ZipFile(zpath) as z:
                if z.testzip() is not None or len(z.namelist()) != len(files):
                    report["failed"].append({"dir": t, "reason": "zip verification failed"})
                    continue
            shutil.rmtree(t, onerror=on_error)
        report["zipped"].append({"dir": t.replace("\\\\?\\", ""), "files": len(files)})
        report["files"] += len(files)
    json.dump(report, open(report_path, "w", encoding="utf-8"), indent=1)
    print(f"dry_run={dry} targets={len(report['zipped'])} files={report['files']} failed={len(report['failed'])}")


if __name__ == "__main__":
    main()
