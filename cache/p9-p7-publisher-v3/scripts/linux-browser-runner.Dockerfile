# Browser-only Linux x86 qualification layer. The gate checks the local parent image ID
# and stages only this Dockerfile, the checked-in profile and its verified public inputs.
ARG BASE=trader-linux-test:fdb408989ec3
FROM ${BASE}
USER 0:0

RUN --network=none --mount=type=bind,source=.,target=/browser-inputs,ro <<'INSTALL_PORTAL_BROWSER'
set -eu
/usr/local/bin/python -I - <<'PYTHON'
from hashlib import file_digest
import json
import lzma
import os
from pathlib import Path
from stat import S_IMODE
import subprocess
from tempfile import TemporaryDirectory

inputs = Path("/browser-inputs")
profile = json.loads((inputs / "portal-browser-amd64.json").read_bytes())
status_path = Path("/var/lib/dpkg/status")


def sha256(path):
    with path.open("rb") as artifact:
        return file_digest(artifact, "sha256").hexdigest()


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def verify_file(path, record):
    require(path.is_file() and not path.is_symlink(), f"missing artifact: {path.name}")
    require(path.stat().st_size == record["bytes"], f"wrong artifact size: {path.name}")
    require(sha256(path) == record["sha256"], f"wrong artifact hash: {path.name}")


def paragraphs(text):
    for paragraph in text.split("\n\n"):
        fields = {}
        for line in paragraph.splitlines():
            if line and not line[0].isspace():
                name, separator, value = line.partition(":")
                if separator:
                    fields[name] = value.strip()
        if fields:
            yield fields


def installed_packages():
    return {
        (row["Package"], row["Architecture"]): row["Version"]
        for row in paragraphs(status_path.read_text(encoding="utf-8"))
        if row.get("Status") == "install ok installed"
    }


def signed_index(suite, archive):
    release = inputs / "metadata" / archive["inrelease"]["file"]
    index = inputs / "metadata" / archive["packages"]["file"]
    verify_file(release, archive["inrelease"])
    verify_file(index, archive["packages"])
    # The exact Debian parent supplies its own public archive trust store.
    with TemporaryDirectory(prefix="portal-browser-release-") as directory:
        verified = Path(directory) / "Release"
        subprocess.run(
            [
                "/usr/bin/sqv",
                "--keyring=/usr/share/keyrings/debian-archive-keyring.gpg",
                "--output",
                str(verified),
                "--cleartext",
                str(release),
            ],
            stdout=subprocess.DEVNULL,
            check=True,
        )
        authenticated = verified.read_text(encoding="utf-8")
    header = next(paragraphs(authenticated))
    require(header.get("Codename") == suite, f"wrong archive codename: {suite}")
    packages_sha = authenticated.partition("\nSHA256:\n")[2]
    row = next(
        (
            line.split()
            for line in packages_sha.splitlines()
            if line.split()[-1:] == ["main/binary-amd64/Packages.xz"]
        ),
        (),
    )
    require(
        list(row)
        == [archive["packages"]["sha256"], str(index.stat().st_size), "main/binary-amd64/Packages.xz"],
        f"archive index is not authenticated: {suite}",
    )
    with lzma.open(index, "rt", encoding="utf-8") as index_source:
        return {
            (row["Package"], row["Version"], row["Architecture"]): row
            for row in paragraphs(index_source.read())
        }


require(os.uname().machine == "x86_64", "browser qualification image requires Linux AMD64")
require(
    sha256(status_path) == profile["parent"]["dpkg_status_sha256"],
    "unexpected base runner package state",
)
before = installed_packages()
archives = {
    suite: signed_index(suite, archive)
    for suite, archive in profile["archives"].items()
}
payloads = inputs / "payloads"
packages = profile["packages"]
require(
    {path.name for path in payloads.iterdir()} == {row["file"] for row in packages},
    "unexpected browser build payload set",
)
expected = dict(before)
paths = []
for package in packages:
    identity = (package["name"], package["version"], package["architecture"])
    record = archives[package["repository"]].get(identity)
    require(
        record is not None
        and record["Filename"] == package["filename"]
        and record["SHA256"] == package["sha256"]
        and int(record["Size"]) == package["bytes"],
        f"package does not match its authenticated index: {package['name']}",
    )
    path = payloads / package["file"]
    verify_file(path, package)
    key = (package["name"], package["architecture"])
    require(key not in expected, f"unexpected package upgrade: {package['name']}")
    expected[key] = package["version"]
    paths.append(str(path))

# APT must resolve the verified local archives to absolute paths before calling dpkg.
# Use only the explicit .debs and dpkg status, with no configured repository or cached index.
with TemporaryDirectory(prefix="portal-browser-apt-") as directory:
    work = Path(directory)
    # Let the existing _apt sandbox traverse this root-owned scratch directory.
    work.chmod(0o755)
    source_list = work / "sources.list"
    source_list.touch()
    source_parts = work / "sources.list.d"
    package_lists = work / "lists"
    archive_cache = work / "archives"
    for folder in (source_parts, package_lists, archive_cache):
        folder.mkdir()
        folder.chmod(0o755)
    subprocess.run(
        [
            "/usr/bin/apt-get",
            "--no-install-recommends",
            "--no-remove",
            "--assume-yes",
            f"--option=Dir::Etc::sourcelist={source_list}",
            f"--option=Dir::Etc::sourceparts={source_parts}",
            f"--option=Dir::State::lists={package_lists}",
            f"--option=Dir::Cache::archives={archive_cache}",
            "--option=Dir::Cache::pkgcache=",
            "--option=Dir::Cache::srcpkgcache=",
            "install",
            *paths,
        ],
        env={**os.environ, "DEBIAN_FRONTEND": "noninteractive"},
        check=True,
    )
require(installed_packages() == expected, "installed closure differs from the locked package set")
for binary in profile["binaries"].values():
    path = Path(binary["path"])
    verify_file(path, binary)
    info = path.stat()
    require(
        S_IMODE(info.st_mode) == int(binary["mode"], 8)
        and (info.st_uid, info.st_gid) == (binary["uid"], binary["gid"]),
        f"wrong browser binary custody: {path.name}",
    )
PYTHON
INSTALL_PORTAL_BROWSER

USER 1000:1000
