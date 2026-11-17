"""Invocation-only acceleration of the original private source fence.

No configuration body is read. Configured/unsupported Git storage uses original
Git identity queries on every fence. Fixed public fact data remains byte-checked
at every original fence; only repeated decoding/hashing is avoided.
"""
import contextlib
import hashlib
import os
from pathlib import Path
import re
import stat
import subprocess


def _file(path, *, contents=True):
    """Exact presence/regular-file snapshot; no symlink or torn read accepted."""
    try:
        before = path.lstat()
    except FileNotFoundError:
        return None
    if stat.S_ISLNK(before.st_mode):
        raise RuntimeError("HOLD fast metadata symlink")
    identity = (before.st_dev, before.st_ino, before.st_mode, before.st_size,
                before.st_mtime_ns, before.st_ctime_ns)
    if not contents:
        if not (stat.S_ISREG(before.st_mode) or stat.S_ISDIR(before.st_mode)):
            raise RuntimeError("HOLD metadata type")
        return identity
    if not stat.S_ISREG(before.st_mode):
        raise RuntimeError("HOLD fast metadata regular file required")
    raw = path.read_bytes()
    after = path.lstat()
    if identity != (after.st_dev, after.st_ino, after.st_mode, after.st_size,
                    after.st_mtime_ns, after.st_ctime_ns):
        raise RuntimeError("HOLD fast metadata changed during read")
    return identity, raw


def _operation(function):
    return (function, function.__code__, function.__globals__, function.__closure__,
            tuple(cell.cell_contents for cell in function.__closure__ or ()),
            function.__defaults__, function.__kwdefaults__)


def _same_operation(function, original):
    now = _operation(function)
    return (all(now[n] is original[n] for n in (0, 1, 2, 3, 5, 6))
            and len(now[4]) == len(original[4])
            and all(a is b for a, b in zip(now[4], original[4])))


class GitMetadataFence:
    """Finite metadata witness; unsupported config/storage keeps original Git."""

    def __init__(self, policy, raw_git):
        self.policy, self.raw_git = policy, raw_git
        self.environment = dict(os.environ)
        self.values = {("rev-parse", "HEAD"): policy.head + "\n",
                       ("rev-parse", "origin/main"): policy.default + "\n",
                       ("ls-files", "--stage", "-z"): policy.index}
        self.paths = {}
        self.shared_names = ()
        self.mode = "ORIGINAL_GIT_FALLBACK"
        self.reason = "unresolved metadata"
        self.pending_pair = None
        try:
            root = Path(raw_git(policy.wt, "rev-parse", "--show-toplevel").strip())
            gitdir = Path(raw_git(policy.wt, "rev-parse", "--absolute-git-dir").strip())
            common = Path(raw_git(policy.wt, "rev-parse", "--path-format=absolute", "--git-common-dir").strip())
            index = Path(raw_git(policy.wt, "rev-parse", "--path-format=absolute", "--git-path", "index").strip())
            backend = raw_git(policy.wt, "rev-parse", "--show-ref-format").strip()
            shared = raw_git(policy.wt, "rev-parse", "--shared-index-path").strip()
        except subprocess.CalledProcessError:
            self.reason = "Git metadata resolution unsupported"
            return
        if not all(p.is_absolute() for p in (root, gitdir, common, index)):
            self.reason = "nonabsolute Git-resolved path"
            return
        self.root, self.gitdir, self.common, self.index_path = root, gitdir, common, index
        dotgit = root / ".git"
        dotgit_mode = dotgit.lstat().st_mode
        self._remember(dotgit, contents=stat.S_ISREG(dotgit_mode))
        for path in (gitdir / "commondir", gitdir / "gitdir", gitdir / "HEAD", index,
                     common / "packed-refs", common / "refs/remotes/origin/main"):
            self._remember(path)
        self._ref_chain(gitdir / "HEAD")
        self._ref_chain(common / "refs/remotes/origin/main")
        configs = [common / "config", gitdir / "config.worktree"]
        global_config = os.environ.get("GIT_CONFIG_GLOBAL")
        if global_config:
            configs.append(Path(global_config))
        else:
            configs.extend([Path.home() / ".gitconfig",
                            Path(os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config"))) / "git/config"])
        # Only metadata of config files, never their bodies. Existence is enough
        # to require original Git queries, since stat-only cannot seal semantics.
        config_present = False
        for path in configs:
            self._remember(path, contents=False)
            config_present |= self.paths[path][1] is not None
        self._remember(common / "reftable", contents=False)
        self.shared_names = self._shared_names()
        if backend != "files" or shared or self.shared_names or (common / "reftable").exists():
            self.reason = "unsupported reftable/split-index storage"
        else:
            self.mode, self.reason = "COMBINED_GIT_REFS", "one real Git ref resolution per original fence; raw complete index held"
        self.full_check()

    def _remember(self, path, *, contents=True):
        value = _file(path, contents=contents)
        prior = self.paths.get(path)
        if prior is not None and prior != (contents, value):
            raise RuntimeError("HOLD metadata path changed during binding")
        self.paths[path] = contents, value

    def _ref_chain(self, path):
        seen = set()
        for _ in range(8):
            if path in seen:
                raise RuntimeError("HOLD cyclic Git symbolic ref")
            seen.add(path)
            self._remember(path)
            value = self.paths[path][1]
            if value is None:
                return
            raw = value[1]
            if not raw.startswith(b"ref: "):
                return
            name = raw[5:].decode("ascii").strip()
            if (not re.fullmatch(r"refs/[A-Za-z0-9_./-]+", name)
                    or any(part in ("", ".", "..") for part in name.split("/"))):
                raise RuntimeError("HOLD unsupported Git ref spelling")
            path = self.common / name
        raise RuntimeError("HOLD Git symbolic ref depth")

    def _shared_names(self):
        return tuple(sorted(p.name for p in self.gitdir.iterdir() if p.name.startswith("sharedindex.")))

    def check(self):
        if dict(os.environ) != self.environment:
            raise RuntimeError("HOLD Git process environment changed")
        for path, (contents, original) in self.paths.items():
            if _file(path, contents=contents) != original:
                raise RuntimeError("HOLD direct Git metadata drift")
        if self.paths and self._shared_names() != self.shared_names:
            raise RuntimeError("HOLD split index metadata appeared")

    def full_check(self):
        self.check()
        for args, expected in self.values.items():
            if self.raw_git(self.policy.wt, *args, binary=isinstance(expected, bytes)) != expected:
                raise RuntimeError("HOLD original Git identity crosscheck")
        if self.raw_git(self.policy.wt, "merge-base", self.policy.default, self.policy.head).strip() != self.policy.base:
            raise RuntimeError("HOLD original default merge-base crosscheck")

    def query(self, wt, *args, binary=False):
        expected = self.values.get(tuple(args)) if wt == self.policy.wt else None
        if expected is None:
            return self.raw_git(wt, *args, binary=binary)
        self.check()
        if self.mode != "COMBINED_GIT_REFS":
            value = self.raw_git(wt, *args, binary=binary)
        else:
            if tuple(args) == ("rev-parse", "HEAD"):
                self.pending_pair = None
                pair = self.raw_git(wt, "rev-parse", "HEAD", "origin/main").splitlines()
                if pair != [self.policy.head, self.policy.default]:
                    raise RuntimeError("HOLD combined current refs changed")
                self.check()
                self.pending_pair = tuple(pair)
            elif tuple(args) == ("rev-parse", "origin/main"):
                if self.pending_pair != (self.policy.head, self.policy.default):
                    raise RuntimeError("HOLD missing current-fence ref result")
            else:
                if self.pending_pair != (self.policy.head, self.policy.default):
                    raise RuntimeError("HOLD incomplete original fence sequence")
                self.pending_pair = None
            value = expected
            if binary and isinstance(value, str):
                value = value.encode("utf-8")
            elif not binary and isinstance(value, bytes):
                value = value.decode("utf-8", errors="replace")
        return value


class FixedProviderFence:
    def __init__(self, provider):
        self.provider = provider
        self.validate_original = provider["validate"]
        self.fact_original = provider["fact"]
        self.function_roles = (_operation(self.validate_original), _operation(self.fact_original))
        self.fields = tuple((name, provider[name]) for name in ("OID", "RAW_SHA256", "SIZE", "HEAD", "TREE", "RESULT_SHA", "BEFORE_SHA", "PINS", "LIMITATIONS"))
        self.pins = tuple(provider["PINS"].items())
        self.source = Path(provider["__file__"])
        self.helper = Path(__file__)
        self.helper_raw = globals().get("__source_bytes__")
        if self.helper_raw is None or self.helper.read_bytes() != self.helper_raw:
            raise RuntimeError("HOLD fast helper source identity")
        self.source_raw = self.source.read_bytes()
        if hashlib.sha256(self.source_raw).hexdigest() != "b5664392da547e0e56a8f59ac8c0655330dbb9bd75c6ea0e0885dbbf5ed490e4":
            raise RuntimeError("HOLD provider source identity")
        self.directory = self.source.parent.parent / "data"
        self.validate_original()
        self.data = {}
        for name, (digest, size) in self.pins:
            found = _file(self.directory / name)
            if found is None or len(found[1]) != size or hashlib.sha256(found[1]).hexdigest() != digest:
                raise RuntimeError("HOLD initial fixed data identity")
            self.data[name] = found[1]
        self.validate_original()
        self.fast_validate = self.check

    def check(self):
        if (self.provider["validate"] is not self.fast_validate
                or not _same_operation(self.validate_original, self.function_roles[0])
                or not _same_operation(self.provider["fact"], self.function_roles[1])
                or any(self.provider[name] is not value for name, value in self.fields)
                or tuple(self.provider["PINS"].items()) != self.pins
                or self.source.read_bytes() != self.source_raw
                or self.helper.read_bytes() != self.helper_raw):
            raise RuntimeError("HOLD fixed provider origin changed")
        if self.directory.is_symlink() or not self.directory.is_dir():
            raise RuntimeError("HOLD fixed data directory changed")
        for name, expected in self.data.items():
            found = _file(self.directory / name)
            if found is None or found[1] != expected:
                raise RuntimeError("HOLD fixed data bytes changed")


@contextlib.contextmanager
def installed(namespace, policy, provider):
    original_git = namespace["_raw_git"]
    git_fence = GitMetadataFence(policy, original_git)
    facts = FixedProviderFence(provider)
    fast_git = git_fence.query
    namespace["_raw_git"] = fast_git
    provider["validate"] = facts.fast_validate
    try:
        facts.check()
        yield {"git_mode": git_fence.mode, "git_reason": git_fence.reason}
    finally:
        changed = (namespace["_raw_git"] is not fast_git or provider["validate"] is not facts.fast_validate)
        namespace["_raw_git"] = original_git
        provider["validate"] = facts.validate_original
        git_fence.full_check()
        facts.validate_original()
        if changed:
            raise RuntimeError("HOLD fast fence binding changed")
