"""Stdlib-only installer tests: synthetic wheel and explicit temporary home; no vendor runs."""

from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

MODULE_PATH = Path(__file__).with_name("install_verified_dsh.py")
MODULE_SPEC = importlib.util.spec_from_file_location(
    "verified_dsh_installer_under_test", MODULE_PATH
)
assert MODULE_SPEC and MODULE_SPEC.loader
installer = importlib.util.module_from_spec(MODULE_SPEC)
sys.modules[MODULE_SPEC.name] = installer
MODULE_SPEC.loader.exec_module(installer)


def elf(machine=183):
    header = bytearray(64)
    header[:6] = b"\x7fELF\x02\x01"
    header[18:20] = machine.to_bytes(2, "little")
    return bytes(header) + b"synthetic test binary, never executed"


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.home = self.root / "explicit test home"
        self.home.mkdir()
        self.wheel = self.root / "fixture.whl"
        self.members = {
            name: elf()
            if name in (installer.BINARY, installer.RG)
            else ("synthetic fixture " + name).encode()
            for name in installer.FILES
        }
        self.spec = self.make_wheel(self.members)
        self.downloads = []
        self.calls = []

    def make_wheel(self, members, *, modes=None):
        with zipfile.ZipFile(self.wheel, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, content in members.items():
                info = zipfile.ZipInfo(name)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = ((modes or {}).get(name, stat.S_IFREG | 0o644)) << 16
                archive.writestr(info, content)
        contents = self.wheel.read_bytes()
        return installer.Spec(
            installer.URL,
            len(contents),
            hashlib.sha256(contents).hexdigest(),
            {
                name: (len(value), hashlib.sha256(value).hexdigest())
                for name, value in members.items()
            },
        )

    def downloader(self, spec, target, deadline):
        deadline.remaining()
        self.downloads.append(spec.url)
        shutil.copyfile(self.wheel, target)

    def runner(self, arguments, *, cwd, env, timeout):
        self.calls.append((arguments, cwd, dict(env), timeout))
        self.assertTrue(cwd.is_dir())
        self.assertNotEqual(env["DSH_HOME"], str(self.home / ".dsh"))
        self.assertTrue(Path(env["DSH_HOME"]).is_dir())
        self.assertLessEqual(timeout, 20)
        self.assertNotIn("SYNTHETIC_PROVIDER_API_KEY", env)
        if "HOME" in os.environ:
            self.assertEqual(env["HOME"], os.environ["HOME"])
        if arguments[1:] == ["--version"]:
            return 0, b"0.2.1-rc.2\n", b""
        self.assertEqual(arguments[1:], ["--profile", "headless", "--help"])
        return 0, b"Usage: dsh --profile headless [options] [task...]\n", b""

    def install(self, **overrides):
        options = {
            "spec": self.spec,
            "deadline": installer.Deadline(),
            "downloader": self.downloader,
            "runner": self.runner,
            "host_check": lambda: {"system": "synthetic test host"},
            "publisher": lambda source, target: source.rename(target),
        }
        options.update(overrides)
        return installer.install(self.home, **options)

    def check(self):
        return installer.check_installed(
            self.home,
            spec=self.spec,
            deadline=installer.Deadline(),
            runner=self.runner,
            host_check=lambda: {"test": True},
        )

    @property
    def prefix(self):
        return self.home / ".local/opt" / installer.PREFIX_NAME

    @property
    def launcher(self):
        return self.home / ".local/bin/dsh"

    def assert_unpublished(self):
        self.assertFalse(self.prefix.exists())
        self.assertFalse(self.launcher.exists())
        opt = self.prefix.parent
        if opt.exists():
            self.assertEqual(list(opt.glob(".dsh-stage-*")), [])

    def test_production_pins_and_exact_twenty_member_layout(self):
        self.assertEqual(len(installer.FILES), 20)
        self.assertEqual(installer.WHEEL_SIZE, 96833408)
        self.assertEqual(
            installer.WHEEL_SHA, "71ed869e3e9a0e3ea398521730889d2d7e154767834165f1553755818e3f2a78"
        )
        self.assertEqual(
            installer.FILES[installer.BINARY],
            (320081024, "441f55592f9b24dcc774b98a162a7fe8cf8864a7f0a753936dc9fb3c95bb8381"),
        )

    def test_install_then_idempotent_readback_has_no_second_download(self):
        first = self.install()
        self.assertEqual(first["status"], "installed")
        self.assertEqual(set(first["checks"]), {"version", "help"})
        first_bytes = {
            p.relative_to(self.prefix): p.read_bytes()
            for p in self.prefix.rglob("*")
            if p.is_file()
        }
        self.assertEqual(self.install()["status"], "verified")
        self.assertEqual(len(self.downloads), 1)
        self.assertEqual(len(self.calls), 4)
        self.assertEqual(
            first_bytes,
            {
                p.relative_to(self.prefix): p.read_bytes()
                for p in self.prefix.rglob("*")
                if p.is_file()
            },
        )
        self.assertEqual(self.launcher.read_bytes(), installer.launcher_bytes(self.prefix))

    def test_existing_profile_config_and_env_are_never_opened(self):
        profile = self.home / ".dsh"
        profile.mkdir()
        protected = [profile / name for name in ("config.yml", "credentials.json", "env.sh")]
        for path in protected:
            path.write_bytes(b"existing private sentinel")
        original_open = Path.open

        def guard(path, *args, **kwargs):
            if path == profile or profile in path.parents:
                self.fail("installer attempted access to existing profile")
            return original_open(path, *args, **kwargs)

        with (
            patch.object(Path, "open", guard),
            patch.dict(
                os.environ, {"SYNTHETIC_PROVIDER_API_KEY": "test-value-not-a-real-credential"}
            ),
        ):
            self.assertEqual(self.install()["status"], "installed")
            self.assertEqual(self.check()["status"], "verified")
        for path in protected:
            self.assertEqual(path.read_bytes(), b"existing private sentinel")

    def test_bad_wheel_hash_refuses_before_child_or_publish(self):
        bad = installer.Spec(self.spec.url, self.spec.size, "0" * 64, self.spec.files)
        with self.assertRaises(installer.InstallError):
            self.install(spec=bad)
        self.assertEqual(self.calls, [])
        self.assert_unpublished()

    def test_bad_member_hash_refuses_before_child_or_publish(self):
        rows = dict(self.spec.files)
        rows[installer.BINARY] = (rows[installer.BINARY][0], "0" * 64)
        with self.assertRaises(installer.InstallError):
            self.install(spec=installer.Spec(self.spec.url, self.spec.size, self.spec.sha256, rows))
        self.assertEqual(self.calls, [])
        self.assert_unpublished()

    def test_traversal_absolute_and_windows_paths_refuse(self):
        for name in ("../escape", "/escape", "C:/escape", "a\\escape", "a/./escape"):
            with self.subTest(name=name):
                spec = self.make_wheel({name: b"not allowed"})
                with self.assertRaises(installer.InstallError):
                    self.install(spec=spec)
                self.assert_unpublished()
        self.assertFalse((self.root / "escape").exists())

    def test_symlink_and_fifo_wheel_members_refuse(self):
        for kind in (stat.S_IFLNK, stat.S_IFIFO):
            with self.subTest(kind=kind):
                spec = self.make_wheel(self.members, modes={installer.BINARY: kind | 0o777})
                with self.assertRaises(installer.InstallError):
                    self.install(spec=spec)
                self.assert_unpublished()

    def test_extra_and_duplicate_archive_members_refuse(self):
        import warnings

        for name in ("unapproved/file", installer.BINARY):
            self.spec = self.make_wheel(self.members)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", UserWarning)
                with zipfile.ZipFile(self.wheel, "a") as archive:
                    archive.writestr(name, b"foreign")
            raw = self.wheel.read_bytes()
            spec = installer.Spec(
                self.spec.url, len(raw), hashlib.sha256(raw).hexdigest(), self.spec.files
            )
            with self.assertRaises(installer.InstallError):
                self.install(spec=spec)
            self.assert_unpublished()

    def test_expansion_size_mismatch_refuses_before_writing_member(self):
        rows = dict(self.spec.files)
        rows[installer.BINARY] = (1, rows[installer.BINARY][1])
        with self.assertRaises(installer.InstallError):
            self.install(spec=installer.Spec(self.spec.url, self.spec.size, self.spec.sha256, rows))
        self.assertEqual(self.calls, [])
        self.assert_unpublished()

    def test_wrong_native_elf_architecture_refuses(self):
        self.members[installer.BINARY] = elf(machine=62)
        spec = self.make_wheel(self.members)
        with self.assertRaises(installer.InstallError):
            self.install(spec=spec)
        self.assertEqual(self.calls, [])
        self.assert_unpublished()

    def test_failed_version_and_help_never_publish(self):
        for fail_index in (1, 2):
            calls = []

            def runner(*args, **kwargs):
                calls.append(args)
                if len(calls) == fail_index:
                    return 1, b"", b"failure"
                return self.runner(*args, **kwargs)

            with self.assertRaises(installer.InstallError):
                self.install(runner=runner)
            self.assert_unpublished()

    def test_child_timeout_never_publishes(self):
        def timeout(*args, **kwargs):
            raise subprocess.TimeoutExpired("synthetic child", kwargs["timeout"])

        with self.assertRaises(subprocess.TimeoutExpired):
            self.install(runner=timeout)
        self.assert_unpublished()

    def test_total_deadline_exhaustion_never_publishes(self):
        now = [0.0]
        deadline = installer.Deadline(90, clock=lambda: now[0])

        def downloader(spec, target, budget):
            self.downloader(spec, target, budget)
            now[0] = 90.1

        with self.assertRaises(installer.DeadlineExpired):
            self.install(deadline=deadline, downloader=downloader)
        self.assertEqual(self.calls, [])
        self.assert_unpublished()

    def test_exception_after_actual_rename_rolls_back(self):
        def publisher(source, target):
            source.rename(target)
            raise OSError("synthetic failure after successful rename")

        with self.assertRaises(OSError):
            self.install(publisher=publisher)
        self.assert_unpublished()

    def test_exception_after_prefix_publication_rolls_back(self):
        def fail():
            self.assertTrue(self.prefix.is_dir())
            self.assertFalse(self.launcher.exists())
            raise installer.InstallError("synthetic post-rename failure")

        with self.assertRaises(installer.InstallError):
            self.install(after_publish=fail)
        self.assert_unpublished()

    def test_failure_after_launcher_link_rolls_back_both(self):
        def fail(*_args):
            self.assertTrue(self.prefix.is_dir())
            self.assertTrue(self.launcher.is_file())
            raise installer.InstallError("synthetic final readback failure")

        with patch.object(installer, "validate_tree", fail):
            with self.assertRaises(installer.InstallError):
                self.install()
        self.assert_unpublished()

    def test_existing_unknown_launcher_is_preserved(self):
        self.launcher.parent.mkdir(parents=True)
        self.launcher.write_bytes(b"existing unrelated launcher")
        with self.assertRaises(installer.InstallError):
            self.install()
        self.assertEqual(self.launcher.read_bytes(), b"existing unrelated launcher")
        self.assertFalse(self.prefix.exists())
        self.assertEqual(self.downloads, [])

    def test_existing_unknown_prefix_is_preserved(self):
        self.prefix.mkdir(parents=True)
        note = self.prefix / "unrelated"
        note.write_bytes(b"preserve me")
        with self.assertRaises(installer.InstallError):
            self.install()
        self.assertEqual(note.read_bytes(), b"preserve me")
        self.assertEqual(self.downloads, [])

    def test_concurrent_launcher_creation_is_preserved_and_prefix_rolled_back(self):
        def publish_foreign_launcher():
            self.launcher.write_bytes(b"concurrent unrelated launcher")

        with self.assertRaises(FileExistsError):
            self.install(after_publish=publish_foreign_launcher)
        self.assertEqual(self.launcher.read_bytes(), b"concurrent unrelated launcher")
        self.assertFalse(self.prefix.exists())

    def test_changed_owned_resource_or_extra_file_refuses_idempotent_install(self):
        self.install()
        target = self.prefix / "deepseek_harness_runtime/runtime/linux-arm64/downloads.json"
        before = target.read_bytes()
        target.write_bytes(b"changed")
        with self.assertRaises(installer.InstallError):
            self.install()
        self.assertEqual(target.read_bytes(), b"changed")
        target.write_bytes(before)
        extra = self.prefix / "foreign-extra"
        extra.write_bytes(b"preserve this too")
        with self.assertRaises(installer.InstallError):
            self.check()
        self.assertEqual(extra.read_bytes(), b"preserve this too")

    def test_readback_missing_installation_creates_no_installation_dirs(self):
        with self.assertRaises(installer.InstallError):
            self.check()
        self.assertFalse((self.home / ".local").exists())

    def test_owned_extra_empty_directory_refuses(self):
        self.install()
        extra = self.prefix / "unapproved-empty-directory"
        extra.mkdir()
        with self.assertRaises(installer.InstallError):
            self.check()
        self.assertTrue(extra.is_dir())

    @unittest.skipIf(os.name == "nt", "Windows chmod does not model Unix execute bits")
    def test_owned_launcher_execute_bit_change_refuses(self):
        self.install()
        self.launcher.chmod(0o644)
        with self.assertRaises(installer.InstallError):
            self.check()

    @unittest.skipUnless(os.name == "posix", "production pipe drain is POSIX-only")
    def test_child_timeout_kills_process_group_and_reap_is_bounded(self):
        original_start = subprocess.Popen
        processes = []
        starts = []

        def started(*args, **kwargs):
            starts.append(kwargs)
            process = original_start(*args, **kwargs)
            processes.append(process)
            return process

        before = time.monotonic()
        with patch.object(installer.subprocess, "Popen", side_effect=started):
            with self.assertRaises(subprocess.TimeoutExpired):
                installer.child_run(
                    [sys.executable, "-I", "-c", "import time; time.sleep(10)"],
                    cwd=self.root,
                    env={},
                    timeout=0.2,
                )
        self.assertLess(time.monotonic() - before, 3)
        self.assertTrue(starts[0]["start_new_session"])
        self.assertEqual(starts[0]["stdout"], subprocess.PIPE)
        self.assertIsNotNone(processes[0].poll())

    @unittest.skipUnless(os.name == "posix", "production pipe drain is POSIX-only")
    def test_successful_child_also_cleans_own_descendants_and_bounds_output(self):
        code = (
            "import os,time; pid=os.fork(); "
            "time.sleep(10) if pid==0 else None; "
            "print('parent',flush=True) if pid else None"
        )
        before = time.monotonic()
        status, output, errors = installer.child_run(
            [sys.executable, "-I", "-c", code], cwd=self.root, env={}, timeout=2
        )
        self.assertEqual(status, 0)
        self.assertEqual(output, b"parent\n")
        self.assertEqual(errors, b"")
        self.assertLess(time.monotonic() - before, 2)

    @unittest.skipUnless(os.name == "posix", "production pipe drain is POSIX-only")
    def test_real_live_stdout_and_stderr_overflow_refuse_before_child_exits(self):
        for descriptor in (1, 2):
            with self.subTest(descriptor=descriptor):
                before = time.monotonic()
                code = f"import os,time; os.write({descriptor},b'x'*20000); time.sleep(10)"
                with self.assertRaises(installer.InstallError):
                    installer.child_run(
                        [sys.executable, "-I", "-c", code], cwd=self.root, env={}, timeout=2
                    )
                self.assertLess(time.monotonic() - before, 2)

    @unittest.skipUnless(os.name == "posix", "production alarm is POSIX-only")
    def test_actual_hard_deadline_interrupts_and_reaps_own_child(self):
        before = time.monotonic()
        with self.assertRaises(installer.DeadlineExpired):
            with installer.hard_deadline(0.2):
                installer.child_run(
                    [sys.executable, "-I", "-c", "import time; time.sleep(10)"],
                    cwd=self.root,
                    env={},
                    timeout=5,
                )
        self.assertLess(time.monotonic() - before, 3)

    def test_install_final_actual_launcher_replacement_refuses_and_preserves_foreign(self):
        original_link = os.link

        def link_then_replace(source, destination):
            original_link(source, destination)
            foreign = self.root / "foreign-launcher"
            foreign.write_bytes(b"concurrent foreign replacement")
            os.replace(foreign, destination)

        with patch.object(installer.os, "link", side_effect=link_then_replace):
            with self.assertRaises(installer.InstallError):
                self.install()
        self.assertEqual(self.launcher.read_bytes(), b"concurrent foreign replacement")
        self.assertFalse(self.prefix.exists())

    def test_check_final_tree_mutation_during_real_runner_delegate_refuses(self):
        self.install()
        target = self.prefix / "deepseek_harness_runtime/runtime/linux-arm64/downloads.json"

        def runner(*args, **kwargs):
            result = self.runner(*args, **kwargs)
            if args[0][1:] == ["--profile", "headless", "--help"]:
                target.write_bytes(b"concurrent resource modification")
            return result

        with self.assertRaises(installer.InstallError):
            installer.check_installed(
                self.home,
                spec=self.spec,
                deadline=installer.Deadline(),
                runner=runner,
                host_check=lambda: {"test": True},
            )
        self.assertEqual(target.read_bytes(), b"concurrent resource modification")
        self.assertTrue(self.launcher.is_file())

    def test_check_final_launcher_replacement_during_real_runner_delegate_refuses(self):
        self.install()

        def runner(*args, **kwargs):
            result = self.runner(*args, **kwargs)
            if args[0][1:] == ["--profile", "headless", "--help"]:
                foreign = self.root / "foreign-launcher"
                foreign.write_bytes(b"concurrent replacement during help")
                os.replace(foreign, self.launcher)
            return result

        with self.assertRaises(installer.InstallError):
            installer.check_installed(
                self.home,
                spec=self.spec,
                deadline=installer.Deadline(),
                runner=runner,
                host_check=lambda: {"test": True},
            )
        self.assertEqual(self.launcher.read_bytes(), b"concurrent replacement during help")
        self.assertTrue(self.prefix.is_dir())

    def test_check_final_prefix_replacement_during_runner_preserves_foreign(self):
        self.install()

        def runner(*args, **kwargs):
            result = self.runner(*args, **kwargs)
            if args[0][1:] == ["--profile", "headless", "--help"]:
                self.prefix.rename(self.root / "retained-original-prefix")
                self.prefix.mkdir()
                (self.prefix / "foreign").write_bytes(b"preserve new prefix")
            return result

        with self.assertRaises(installer.InstallError):
            installer.check_installed(
                self.home,
                spec=self.spec,
                deadline=installer.Deadline(),
                runner=runner,
                host_check=lambda: {"test": True},
            )
        self.assertEqual((self.prefix / "foreign").read_bytes(), b"preserve new prefix")

    def test_http_redirect_handler_refuses_without_following(self):
        with patch.object(installer.urllib.request, "build_opener") as build:
            build.return_value.open.side_effect = installer.InstallError("stop before request")
            with self.assertRaises(installer.InstallError):
                installer.download(self.spec, self.root / "not-created", installer.Deadline())
        handler = build.call_args.args[0]
        with self.assertRaises(installer.InstallError):
            handler.redirect_request(None, None, 302, "Found", {}, "https://other.invalid/")

    def test_host_rejection_precedes_download_and_publication(self):
        def reject():
            raise installer.InstallError("synthetic unsupported host")

        with self.assertRaises(installer.InstallError):
            self.install(host_check=reject)
        self.assertEqual(self.downloads, [])
        self.assert_unpublished()

    def test_actual_platform_checks_linux_arm64_and_glibc_floor(self):
        cases = [
            ("Windows", "aarch64", "glibc 2.36", False),
            ("Linux", "x86_64", "glibc 2.36", False),
            ("Linux", "aarch64", "musl 1.2", False),
            ("Linux", "aarch64", "glibc 2.27", False),
            ("Linux", "aarch64", "glibc 2.28", True),
        ]
        for system, machine, libc, allowed in cases:
            with self.subTest(system=system, machine=machine, libc=libc):
                with (
                    patch.object(installer.platform, "system", return_value=system),
                    patch.object(installer.platform, "machine", return_value=machine),
                    patch.object(installer.os, "confstr", return_value=libc, create=True),
                ):
                    if allowed:
                        self.assertEqual(installer.platform_check()["libc"], libc)
                    else:
                        with self.assertRaises(installer.InstallError):
                            installer.platform_check()

    def test_http_download_exact_size_truncation_overflow_redirect_and_deadline(self):
        class Response(io.BytesIO):
            headers = {}

            def geturl(self):
                return installer.URL

        spec = installer.Spec(installer.URL, 3, "unused", {})
        for raw, length, allowed in (
            (b"abc", None, True),
            (b"ab", None, False),
            (b"abcd", None, False),
            (b"abc", "4", False),
        ):
            with self.subTest(raw=raw, length=length):
                response = Response(raw)
                response.headers = {} if length is None else {"Content-Length": length}
                target = self.root / "download.part"
                target.unlink(missing_ok=True)
                with patch.object(installer.urllib.request, "build_opener") as opener:
                    opener.return_value.open.return_value = response
                    if allowed:
                        installer.download(spec, target, installer.Deadline())
                        self.assertEqual(target.read_bytes(), raw)
                    else:
                        with self.assertRaises(installer.InstallError):
                            installer.download(spec, target, installer.Deadline())
        with patch.object(installer.urllib.request, "build_opener") as opener:
            with self.assertRaises(installer.DeadlineExpired):
                installer.download(spec, self.root / "expired", installer.Deadline(-1))
            opener.return_value.open.assert_not_called()

    def staged_wheel(self):
        path = self.home / "ai-setup" / installer.WHEEL_NAME
        path.parent.mkdir(exist_ok=True)
        shutil.copyfile(self.wheel, path)
        return path

    def install_staged(self):
        return self.install(
            downloader=lambda spec, target, deadline: installer.copy_staged(
                self.home, spec, target, deadline
            )
        )

    def test_actual_staged_copy_installs_without_network_and_preserves_source(self):
        source = self.staged_wheel()
        original = source.read_bytes()
        with patch.object(installer.urllib.request, "build_opener") as network:
            result = self.install_staged()
        self.assertEqual(result["status"], "installed")
        self.assertEqual(source.read_bytes(), original)
        self.assertEqual(self.downloads, [])
        network.assert_not_called()
        self.assertEqual(self.check()["status"], "verified")

    def test_staged_missing_file_refuses_without_network_or_publish(self):
        with patch.object(installer.urllib.request, "build_opener") as network:
            with self.assertRaises(FileNotFoundError):
                self.install_staged()
        network.assert_not_called()
        self.assertEqual(self.calls, [])
        self.assert_unpublished()

    def test_staged_truncated_and_larger_file_refuse_before_checks(self):
        for suffix in (-1, 1):
            with self.subTest(size_delta=suffix):
                source = self.staged_wheel()
                original = source.read_bytes()
                source.write_bytes(original[:-1] if suffix < 0 else original + b"x")
                with self.assertRaises(installer.InstallError):
                    self.install_staged()
                self.assertEqual(source.stat().st_size, len(original) + suffix)
                self.assertEqual(self.calls, [])
                self.assert_unpublished()

    def test_staged_same_size_bad_hash_refuses_and_preserves_input(self):
        source = self.staged_wheel()
        original = source.read_bytes()
        modified = bytes([original[0] ^ 1]) + original[1:]
        source.write_bytes(modified)
        with self.assertRaises(installer.InstallError):
            self.install_staged()
        self.assertEqual(source.read_bytes(), modified)
        self.assertEqual(self.calls, [])
        self.assert_unpublished()

    @unittest.skipUnless(os.name == "posix", "real symlink semantics require POSIX")
    def test_staged_file_and_parent_symlinks_refuse_without_reading_target(self):
        source = self.staged_wheel()
        source.unlink()
        source.symlink_to(self.wheel)
        with self.assertRaises(installer.InstallError):
            self.install_staged()
        source.unlink()
        source.parent.rmdir()
        source.parent.symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(installer.InstallError):
            self.install_staged()
        self.assertEqual(self.calls, [])
        self.assert_unpublished()

    def test_staged_copy_checks_budget_and_retains_phase_identifier(self):
        self.staged_wheel()
        now = [0.0]
        deadline = installer.Deadline(90, clock=lambda: now[0])

        def acquire(spec, target, budget):
            now[0] = 91.0
            installer.copy_staged(self.home, spec, target, budget)

        with self.assertRaises(installer.DeadlineExpired):
            self.install(deadline=deadline, downloader=acquire)
        self.assertEqual(deadline.phase_id, "wheel-acquire")
        self.assertEqual(self.calls, [])
        self.assert_unpublished()


def seed_previous_v1(home):
    """Explicit public historical fixture, never a claim of router ownership."""
    setup = home / "ai-setup"
    setup.mkdir(exist_ok=True)
    previous_source = MODULE_PATH.parent.parent / "candidates-v4f/install_verified_dsh.py"
    assert hashlib.sha256(previous_source.read_bytes()).hexdigest() == installer.OLD_SOURCE_SHA
    old_source = setup / installer.OLD_WORKER_NAME
    old_source.write_bytes(previous_source.read_bytes())
    old_source.chmod(0o644)
    directory = setup / installer.OLD_JOB_NAME
    directory.mkdir(mode=0o700)
    records = json.loads(MODULE_PATH.with_name("previous-v1-records.json").read_text())
    for name, row in records.items():
        path = directory / name
        path.write_bytes(
            (json.dumps(row["value"], sort_keys=True, allow_nan=False) + "\n").encode()
        )
        path.chmod(0o600)
    lock = directory / "lock"
    lock.write_bytes(b"")
    lock.chmod(0o600)


@unittest.skipUnless(os.name == "posix", "async job metadata and flock are Linux/POSIX-only")
class AsyncJobTests(unittest.TestCase):
    """Synthetic job lifecycle only; no successful vendor, account or model proof."""

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.home = Path(self.temporary.name)
        self.setup = self.home / "ai-setup"
        self.setup.mkdir()
        seed_previous_v1(self.home)
        self.script = self.setup / installer.WORKER_NAME
        self.script.write_bytes(MODULE_PATH.read_bytes())
        self.job = self.setup / installer.JOB_NAME
        self.launches = []

    def identity(self, pid):
        return {
            "pid": pid,
            "uid": os.getuid(),
            "start_ticks": 42,
            "pgid": pid,
            "sid": pid,
            "boot_id": "synthetic-unit-test-boot",
        }

    def launcher(self, argv, *, cwd, env):
        self.launches.append((argv, cwd, dict(env)))
        self.assertEqual(cwd, self.setup)
        self.assertEqual(
            argv, [sys.executable, "-I", "-S", "-B", str(self.script), "--run-staged-install-job"]
        )
        self.assertEqual(set(env), {"PATH", "HOME"} if "HOME" in os.environ else {"PATH"})
        if "HOME" in os.environ:
            self.assertEqual(env["HOME"], os.environ["HOME"])
        return os.getpid()

    def prepare(self):
        return installer.start_staged_job(
            self.home, launcher=self.launcher, identity_reader=self.identity
        )

    def installed(self, _home, **kwargs):
        self.assertGreater(kwargs["deadline"].remaining(), 800)
        return {
            "status": "installed",
            "version": installer.VERSION,
            "binary_sha256": installer.FILES[installer.BINARY][1],
        }

    def verified(self, _home, **kwargs):
        self.assertLessEqual(kwargs["deadline"].remaining(), 90)
        return {
            "status": "verified",
            "version": installer.VERSION,
            "binary_sha256": installer.FILES[installer.BINARY][1],
        }

    def run_job(self, **overrides):
        options = {
            "install_action": self.installed,
            "check_action": self.verified,
            "identity_reader": self.identity,
        }
        options.update(overrides)
        return installer.run_staged_job(self.home, **options)

    def test_started_is_not_success_and_duplicate_start_never_relaunches(self):
        result = self.prepare()
        self.assertEqual(result["status"], "JOB_STARTED")
        self.assertIs(result["installed"], False)
        self.assertFalse((self.job / "result.json").exists())
        self.assertEqual(self.prepare()["status"], "JOB_UNKNOWN")
        self.assertEqual(len(self.launches), 1)
        with installer.job_lock(self.job / "lock"):
            self.assertEqual(
                installer.staged_job_status(self.home, identity_reader=self.identity)["status"],
                "JOB_RUNNING",
            )
            self.assertEqual(self.prepare()["status"], "JOB_RUNNING")
        self.assertEqual(len(self.launches), 1)

    def test_concurrent_starters_launch_exactly_one_worker(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _value: self.prepare(), (1, 2)))
        self.assertEqual(sum(r["status"] == "JOB_STARTED" for r in results), 1)
        self.assertEqual(len(self.launches), 1)

    def test_spawn_failure_is_terminal_without_relaunch_or_directory_removal(self):
        def failed(*_args, **_kwargs):
            raise OSError("synthetic spawn failure")

        result = installer.start_staged_job(
            self.home, launcher=failed, identity_reader=self.identity
        )
        self.assertEqual(result["status"], "JOB_START_FAILED")
        self.assertTrue(self.job.is_dir())
        self.assertEqual(self.prepare()["status"], "JOB_START_FAILED")
        self.assertEqual(self.launches, [])

    def test_foreign_symlink_or_unrecognized_job_objects_are_never_taken_over(self):
        self.job.symlink_to(self.setup, target_is_directory=True)
        self.assertEqual(self.prepare()["status"], "JOB_UNKNOWN")
        self.assertTrue(self.job.is_symlink())
        self.job.unlink()
        self.job.mkdir(mode=0o700)
        foreign = self.job / "foreign"
        foreign.write_bytes(b"preserve foreign bytes")
        self.assertEqual(self.prepare()["status"], "JOB_UNKNOWN")
        self.assertEqual(foreign.read_bytes(), b"preserve foreign bytes")
        self.assertEqual(self.launches, [])

    def test_worker_source_change_refuses_without_installing(self):
        self.prepare()
        self.script.write_bytes(b"foreign replacement source")
        with self.assertRaises(installer.InstallError):
            self.run_job()
        self.assertEqual(installer.staged_job_status(self.home)["status"], "JOB_UNKNOWN")
        self.assertFalse((self.job / "result.json").exists())

    def test_worker_install_failure_persists_failure_and_releases_lock(self):
        self.prepare()

        def failed(_home, **kwargs):
            kwargs["deadline"].phase("wheel-extract")
            raise installer.InstallError("synthetic failure")

        result = self.run_job(install_action=failed)
        self.assertEqual(result["status"], "JOB_FAILED")
        self.assertEqual(result["phase"], "wheel-extract")
        self.assertIsNone(result["install"])
        with installer.job_lock(self.job / "lock"):
            pass
        self.assertEqual(self.prepare()["status"], "JOB_FAILED")
        self.assertEqual(len(self.launches), 1)

    def test_check_failure_keeps_partial_install_receipt_and_published_files(self):
        self.prepare()
        published = self.setup / "synthetic-published-state"

        def installed(home, **kwargs):
            published.write_bytes(b"preserve successful first operation")
            return self.installed(home, **kwargs)

        def failed(_home, **kwargs):
            kwargs["deadline"].phase("final-readback")
            raise installer.InstallError("synthetic check failure")

        result = self.run_job(install_action=installed, check_action=failed)
        self.assertEqual(result["status"], "JOB_FAILED")
        self.assertEqual(result["operation"], "verification")
        self.assertEqual(result["install"]["status"], "installed")
        self.assertIsNone(result["verification"])
        self.assertTrue(published.is_file())

    def test_success_requires_both_operations_and_terminal_readback_is_metadata_only(self):
        self.prepare()
        result = self.run_job()
        self.assertEqual(result["status"], "JOB_SUCCEEDED")
        self.assertEqual(result["install"]["status"], "installed")
        self.assertEqual(result["verification"]["status"], "verified")
        self.assertEqual(list(self.job.glob("*.pending")), [])
        with patch.object(
            installer, "child_run", side_effect=AssertionError("no vendor in status")
        ):
            self.assertEqual(self.prepare()["status"], "JOB_SUCCEEDED")
        self.assertEqual(len(self.launches), 1)

    def test_missing_truncated_or_false_success_receipts_are_unknown_not_retried(self):
        self.prepare()
        status = installer.staged_job_status(
            self.home, identity_reader=lambda _pid: self.identity(os.getpid() + 1)
        )
        self.assertEqual(status["status"], "JOB_UNKNOWN")
        result = self.job / "result.json"
        result.write_bytes(b"{truncated")
        self.assertEqual(self.prepare()["status"], "JOB_UNKNOWN")
        result.unlink()
        owner = installer.small_json(self.job / "job.json")
        installer.publish_json(
            result,
            {
                "status": "JOB_SUCCEEDED",
                "owner": installer.JOB_OWNER,
                "job_id": owner["job_id"],
                "source_sha256": owner["source_sha256"],
                "wheel_sha256": installer.WHEEL_SHA,
                "install": {"status": "installed"},
            },
        )
        self.assertEqual(self.prepare()["status"], "JOB_UNKNOWN")
        self.assertEqual(len(self.launches), 1)

    def test_worker_alarm_timeout_is_terminal_and_limits_cannot_increase(self):
        self.prepare()

        def slow(_home, **kwargs):
            kwargs["deadline"].phase("synthetic-install")
            time.sleep(1)

        result = self.run_job(install_action=slow, install_budget=0.05)
        self.assertEqual(result["status"], "JOB_FAILED")
        self.assertEqual(result["error"], "DeadlineExpired")
        self.assertEqual(result["operation"], "install")
        with self.assertRaises(installer.InstallError):
            self.run_job(install_budget=901)
        self.assertEqual(self.prepare()["status"], "JOB_FAILED")

    def test_start_cli_exit_status_distinguishes_acceptance_from_failure_and_unknown(self):
        for status in (
            "JOB_STARTED",
            "JOB_RUNNING",
            "JOB_SUCCEEDED",
            "JOB_FAILED",
            "JOB_START_FAILED",
            "JOB_UNKNOWN",
        ):
            with self.subTest(status=status):
                output = io.StringIO()
                with (
                    patch.object(sys, "argv", ["installer", "--start-staged-install"]),
                    patch.object(Path, "home", return_value=self.home),
                    patch.object(installer, "start_staged_job", return_value={"status": status}),
                    patch.object(sys, "stdout", output),
                ):
                    result = installer.main()
                self.assertEqual(
                    result, 0 if status in ("JOB_STARTED", "JOB_RUNNING", "JOB_SUCCEEDED") else 1
                )
                self.assertEqual(json.loads(output.getvalue())["status"], status)

    def test_repeated_start_cli_preserves_historical_worker_diagnostics(self):
        historical = {
            "status": "JOB_FAILED",
            "phase": "wheel-extract",
            "phases": [{"phase": "wheel-extract", "elapsed_seconds": 7.25}],
            "elapsed_seconds": 900.1,
        }
        expected = json.loads(json.dumps(historical))
        output = io.StringIO()
        with (
            patch.object(sys, "argv", ["installer", "--start-staged-install"]),
            patch.object(Path, "home", return_value=self.home),
            patch.object(installer, "start_staged_job", return_value=historical),
            patch.object(sys, "stdout", output),
        ):
            self.assertEqual(installer.main(), 1)
        self.assertEqual(json.loads(output.getvalue()), expected)
        self.assertEqual(historical, expected)

    def test_real_status_lock_contention_waits_then_installs_and_checks_exactly_once(self):
        self.prepare()
        lock_held, blocked, release = (threading.Event() for _ in range(3))
        calls = []
        original_lock = installer.job_lock
        main_thread = threading.get_ident()

        @contextlib.contextmanager
        def observed_lock(path):
            with contextlib.ExitStack() as stack:
                try:
                    stack.enter_context(original_lock(path))
                except BlockingIOError:
                    blocked.set()
                    raise
                if threading.get_ident() != main_thread:
                    lock_held.set()
                    self.assertTrue(release.wait(3), "test release barrier timed out")
                yield

        def poll():
            return installer.staged_job_status(self.home, identity_reader=self.identity)

        def release_after_worker_contention():
            self.assertTrue(blocked.wait(3), "worker never encountered actual held flock")
            self.assertEqual(calls, [])
            release.set()

        def installed(home, **kwargs):
            self.assertTrue(release.is_set())
            calls.append("install")
            return self.installed(home, **kwargs)

        def verified(home, **kwargs):
            calls.append("check")
            return self.verified(home, **kwargs)

        with patch.object(installer, "job_lock", observed_lock):
            with ThreadPoolExecutor(max_workers=2) as pool:
                status = pool.submit(poll)
                self.assertTrue(lock_held.wait(3), "status never entered actual flock")
                releasing = pool.submit(release_after_worker_contention)
                try:
                    result = self.run_job(install_action=installed, check_action=verified)
                finally:
                    release.set()
                releasing.result(timeout=3)
                self.assertEqual(status.result(timeout=3)["status"], "JOB_UNKNOWN")
        self.assertTrue(blocked.is_set())
        self.assertEqual(calls, ["install", "check"])
        self.assertEqual(result["status"], "JOB_SUCCEEDED")
        self.assertEqual(self.prepare()["status"], "JOB_SUCCEEDED")
        self.assertEqual(len(self.launches), 1)

    def test_worker_status_contention_wait_has_fixed_five_second_bound(self):
        self.prepare()
        with (
            installer.job_lock(self.job / "lock"),
            patch.object(installer.time, "monotonic", side_effect=[100.0, 105.0]),
            patch.object(installer.time, "sleep") as sleep,
        ):
            with self.assertRaises(installer.InstallError):
                with installer.worker_job_lock(self.job / "lock"):
                    self.fail("worker entered an unavailable lock")
            sleep.assert_not_called()
        self.assertFalse((self.job / "result.json").exists())
        self.assertEqual(self.prepare()["status"], "JOB_UNKNOWN")
        self.assertEqual(len(self.launches), 1)

    def test_blocking_io_error_inside_install_is_terminal_and_not_retried(self):
        self.prepare()
        calls = []

        def failed(_home, **_kwargs):
            calls.append("install")
            raise BlockingIOError("synthetic installation error after owning lock")

        result = self.run_job(install_action=failed)
        self.assertEqual(calls, ["install"])
        self.assertEqual(result["status"], "JOB_FAILED")
        self.assertEqual(result["error"], "BlockingIOError")
        self.assertEqual(self.prepare()["status"], "JOB_FAILED")

    def test_known_process_identity_uses_exact_leader_task_metadata(self):
        pid = os.getpid()
        base = Path("/proc") / str(pid)
        leader = base / "task" / str(pid) / "stat"
        real_read = Path.read_text
        fields = real_read(leader, encoding="utf-8").rsplit(")", 1)[1].split()
        seen = []

        def read(target, *args, **kwargs):
            seen.append(target)
            if target == base / "stat":
                self.fail("identity must not use the emulated self-stat projection")
            return real_read(target, *args, **kwargs)

        with patch.object(Path, "read_text", read):
            identity = installer.process_identity(pid)
        self.assertIn(leader, seen)
        self.assertEqual(identity["pid"], pid)
        self.assertEqual(identity["uid"], os.getuid())
        self.assertEqual(identity["start_ticks"], int(fields[19]))
        self.assertEqual(identity["pgid"], os.getpgid(pid))
        self.assertEqual(identity["sid"], os.getsid(pid))
        self.assertEqual(
            identity["boot_id"],
            real_read(Path("/proc/sys/kernel/random/boot_id"), encoding="ascii").strip(),
        )

    def test_missing_leader_identity_refuses_without_fallback(self):
        pid = os.getpid()
        leader = Path("/proc") / str(pid) / "task" / str(pid) / "stat"
        real_read = Path.read_text

        def read(target, *args, **kwargs):
            if target == leader:
                raise FileNotFoundError("synthetic missing known process leader")
            return real_read(target, *args, **kwargs)

        with patch.object(Path, "read_text", read):
            with self.assertRaises(FileNotFoundError):
                installer.process_identity(pid)


@unittest.skipUnless(os.name == "posix", "fixed previous-job guards require Linux/POSIX")
class RecoveryDiagnosticTests(unittest.TestCase):
    """Synthetic public historical v1 fixture; never router authority or a retry."""

    setUp = AsyncJobTests.setUp
    identity = AsyncJobTests.identity
    launcher = AsyncJobTests.launcher
    prepare = AsyncJobTests.prepare
    installed = AsyncJobTests.installed
    verified = AsyncJobTests.verified
    run_job = AsyncJobTests.run_job

    def previous_bytes(self):
        old = self.setup / installer.OLD_JOB_NAME
        return {path.name: path.read_bytes() for path in old.iterdir()}

    def test_exact_previous_guard_reads_without_mutation_or_publication(self):
        before = self.previous_bytes()
        result = installer.recovery_preconditions(self.home)
        self.assertEqual(result["previous_job_id"], installer.OLD_JOB_ID)
        self.assertTrue(result["old_lock_free"])
        self.assertTrue(result["publication_absent"])
        self.assertEqual(self.previous_bytes(), before)
        self.assertFalse(self.job.exists())
        self.assertEqual(self.launches, [])

    def test_each_pinned_previous_record_mismatch_refuses_before_new_job(self):
        for name in installer.OLD_RECORDS:
            with self.subTest(name=name):
                path = self.setup / installer.OLD_JOB_NAME / name
                original = path.read_bytes()
                modified = bytes([original[0] ^ 1]) + original[1:]
                path.write_bytes(modified)
                with self.assertRaises(installer.InstallError):
                    self.prepare()
                self.assertEqual(path.read_bytes(), modified)
                self.assertFalse(self.job.exists())
                self.assertEqual(self.launches, [])
                path.write_bytes(original)

    def test_changed_previous_source_refuses_without_allocating_job(self):
        path = self.setup / installer.OLD_WORKER_NAME
        original = path.read_bytes()
        path.write_bytes(b"foreign previous source")
        with self.assertRaises(installer.InstallError):
            self.prepare()
        self.assertFalse(self.job.exists())
        self.assertEqual(path.read_bytes(), b"foreign previous source")
        self.assertEqual(self.launches, [])
        path.write_bytes(original)

    def test_previous_pending_or_foreign_extra_refuses_without_removal(self):
        old = self.setup / installer.OLD_JOB_NAME
        for name in ("result.json.pending", "foreign"):
            with self.subTest(name=name):
                path = old / name
                path.write_bytes(b"preserve these public fixture bytes")
                with self.assertRaises(installer.InstallError):
                    self.prepare()
                self.assertTrue(path.is_file())
                self.assertFalse(self.job.exists())
                self.assertEqual(self.launches, [])
                path.unlink()

    def test_previous_record_symlink_is_refused_and_never_followed(self):
        path = self.setup / installer.OLD_JOB_NAME / "result.json"
        path.unlink()
        path.symlink_to(self.setup / "unread-missing-target")
        with self.assertRaises(OSError):
            self.prepare()
        self.assertTrue(path.is_symlink())
        self.assertFalse(self.job.exists())
        self.assertEqual(self.launches, [])

    def test_nonempty_old_lock_and_wrong_directory_mode_refuse_before_allocation(self):
        old = self.setup / installer.OLD_JOB_NAME
        lock = old / "lock"
        lock.write_bytes(b"foreign-lock-bytes")
        with self.assertRaises(installer.InstallError):
            self.prepare()
        self.assertEqual(lock.read_bytes(), b"foreign-lock-bytes")
        self.assertFalse(self.job.exists())
        lock.write_bytes(b"")
        old.chmod(0o755)
        try:
            with self.assertRaises(installer.InstallError):
                self.prepare()
            self.assertFalse(self.job.exists())
        finally:
            old.chmod(0o700)

    def test_busy_previous_lock_is_unknown_without_new_job_or_retry(self):
        old = self.setup / installer.OLD_JOB_NAME
        with installer.job_lock(old / "lock"):
            result = self.prepare()
        self.assertEqual(result["status"], "JOB_UNKNOWN")
        self.assertEqual(result["phase"], "previous-lock-busy")
        self.assertFalse(self.job.exists())
        self.assertEqual(self.launches, [])

    def test_either_existing_publication_is_preserved_and_refused(self):
        for path in (
            self.home / ".local/opt" / installer.PREFIX_NAME,
            self.home / ".local/bin/dsh",
        ):
            with self.subTest(path=path):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"foreign publication")
                with self.assertRaises(installer.InstallError):
                    self.prepare()
                self.assertEqual(path.read_bytes(), b"foreign publication")
                self.assertFalse(self.job.exists())
                self.assertEqual(self.launches, [])
                path.unlink()

    def test_worker_rechecks_changed_previous_evidence_inside_budget_and_saves_failure(self):
        self.prepare()
        old = self.setup / installer.OLD_JOB_NAME / "result.json"
        old.write_bytes(b"changed after accepted v5 launch")
        called = []
        result = self.run_job(install_action=lambda *_args, **_kwargs: called.append(True))
        self.assertEqual(result["status"], "JOB_FAILED")
        self.assertEqual(result["phase"], "recovery-preconditions")
        self.assertIsNone(result["install"])
        self.assertIsNone(result["verification"])
        self.assertEqual(called, [])
        self.assertEqual(len(self.launches), 1)
        self.assertEqual(self.prepare(), result)
        self.assertEqual(old.read_bytes(), b"changed after accepted v5 launch")

    def test_successful_v5_history_is_returned_even_after_prefix_exists(self):
        before = self.previous_bytes()
        self.prepare()
        result = self.run_job()
        prefix = self.home / ".local/opt" / installer.PREFIX_NAME
        prefix.mkdir(parents=True)
        self.assertEqual(self.prepare(), result)
        self.assertEqual(result["status"], "JOB_SUCCEEDED")
        self.assertEqual(len(self.launches), 1)
        self.assertEqual(self.previous_bytes(), before)


class ProbeDiagnosticTests(unittest.TestCase):
    def test_direct_install_cli_cannot_bypass_recovery(self):
        for mode in ("--install", "--install-staged"):
            with self.subTest(mode=mode):
                output = io.StringIO()
                with (
                    patch.object(sys, "argv", ["installer", mode]),
                    patch.object(sys, "stdout", output),
                    patch.object(installer, "install") as install,
                ):
                    self.assertEqual(installer.main(), 1)
                install.assert_not_called()
                self.assertEqual(json.loads(output.getvalue())["status"], "failed")

    def test_partial_version_then_help_timeout_is_labeled_and_private(self):
        canary = "PUBLIC-DIAGNOSTIC-RAW-TEXT-MUST-NOT-BE-RETAINED"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            scratch = root / "scratch"
            scratch.mkdir()
            deadline = installer.Deadline()
            calls = []

            def runner(arguments, **kwargs):
                calls.append((arguments, kwargs["timeout"]))
                if arguments[1:] == ["--version"]:
                    return 0, installer.VERSION.encode() + b"\n", b""
                error = subprocess.TimeoutExpired([canary], kwargs["timeout"])
                error._dsh_child_diagnostic = {
                    "stage": "drain",
                    "stdout_text": canary,
                    "stdout_bytes": 7,
                    "stdout_sha256": hashlib.sha256(b"public").hexdigest(),
                }
                raise error

            with self.assertRaises(subprocess.TimeoutExpired):
                installer.smoke(root, scratch, deadline, runner)
            self.assertEqual(len(calls), 2)
            self.assertLessEqual(calls[0][1], 15)
            self.assertLessEqual(calls[1][1], 20)
            self.assertEqual([p["check"] for p in deadline.probes], ["version", "help"])
            self.assertEqual([p["status"] for p in deadline.probes], ["passed", "failed"])
            self.assertEqual(deadline.probes[1]["child"]["stage"], "drain")
            self.assertNotIn(canary, json.dumps(deadline.probes))
            self.assertNotIn("stdout_text", deadline.probes[1]["child"])

    def test_resource_helper_is_best_effort_without_import_side_effect_failure(self):
        usage = installer.diagnostic_usage()
        self.assertIs(type(usage["available"]), bool)
        self.assertNotIn("environment", usage)
        self.assertNotIn("argv", usage)

    def test_resource_unavailability_does_not_replace_the_runner_failure(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            scratch = root / "scratch"
            scratch.mkdir()
            deadline = installer.Deadline()

            def runner(*_args, **_kwargs):
                raise subprocess.TimeoutExpired("synthetic public command", 15)

            with patch.dict(sys.modules, {"resource": None}):
                with self.assertRaises(subprocess.TimeoutExpired):
                    installer.smoke(root, scratch, deadline, runner)
            self.assertFalse(deadline.probes[0]["resources_before"]["available"])
            self.assertFalse(deadline.probes[0]["resources_after"]["available"])
            self.assertEqual(deadline.probes[0]["error"], "TimeoutExpired")

    def test_resource_helper_never_swallows_the_hard_deadline(self):
        def expired(_kind):
            raise installer.DeadlineExpired("synthetic hard deadline")

        fake = type(
            "SyntheticResource",
            (),
            {"RUSAGE_SELF": 0, "RUSAGE_CHILDREN": 1, "getrusage": staticmethod(expired)},
        )()
        with patch.dict(sys.modules, {"resource": fake}):
            with self.assertRaises(installer.DeadlineExpired):
                installer.diagnostic_usage()

    @unittest.skipUnless(os.name == "posix", "owned EOF/wait proof is POSIX-only")
    def test_real_closed_pipes_then_wait_timeout_is_labeled_wait(self):
        original_popen = subprocess.Popen
        processes = []

        def ready_process(*args, **kwargs):
            process = original_popen(*args, **kwargs)
            processes.append(process)
            # Establish the real EOF/alive prerequisite before the runner timer starts.
            with installer.selectors.DefaultSelector() as selector:
                for stream in (process.stdout, process.stderr):
                    os.set_blocking(stream.fileno(), False)
                    selector.register(stream, installer.selectors.EVENT_READ)
                end = time.monotonic() + 10
                while selector.get_map():
                    remaining = end - time.monotonic()
                    if remaining <= 0:
                        self.fail("synthetic child did not close both owned pipes")
                    for key, _mask in selector.select(min(remaining, 0.05)):
                        self.assertEqual(os.read(key.fd, 1), b"")
                        selector.unregister(key.fileobj)
            self.assertIsNone(process.poll())
            return process

        try:
            with tempfile.TemporaryDirectory() as temporary:
                with patch.object(installer.subprocess, "Popen", ready_process):
                    with self.assertRaises(subprocess.TimeoutExpired) as caught:
                        installer.child_run(
                            [
                                sys.executable,
                                "-I",
                                "-S",
                                "-c",
                                "import os,time; os.close(1); os.close(2); time.sleep(10)",
                            ],
                            cwd=Path(temporary),
                            env={"PATH": "/usr/bin:/bin"},
                            timeout=0.08,
                        )
            diagnostic = caught.exception._dsh_child_diagnostic
            self.assertEqual(diagnostic["stage"], "wait")
            self.assertTrue(diagnostic["reaped"])
        finally:
            for process in processes:
                if process.poll() is None:
                    os.killpg(process.pid, installer.signal.SIGKILL)
                process.wait(timeout=2)

    @unittest.skipUnless(os.name == "posix", "resource and pipe proof is POSIX-only")
    def test_real_timeout_records_drain_origin_and_reaps_only_owned_child(self):
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaises(subprocess.TimeoutExpired) as caught:
                installer.child_run(
                    [sys.executable, "-I", "-S", "-c", "import time; time.sleep(10)"],
                    cwd=Path(temporary),
                    env={"PATH": "/usr/bin:/bin"},
                    timeout=0.08,
                )
        diagnostic = caught.exception._dsh_child_diagnostic
        self.assertEqual(diagnostic["stage"], "drain")
        self.assertEqual(diagnostic["timeout_seconds"], 0.08)
        self.assertTrue(diagnostic["reaped"])
        self.assertEqual(diagnostic["primary_error"], "TimeoutExpired")
        self.assertIsNone(diagnostic["cleanup_error"])
        self.assertLessEqual(diagnostic["stdout_bytes"], 16385)
        self.assertLessEqual(diagnostic["stderr_bytes"], 16385)

    @unittest.skipUnless(os.name == "posix", "actual owned process cleanup proof is POSIX-only")
    def test_cleanup_timeout_is_distinct_and_preserves_primary_failure_class(self):
        with tempfile.TemporaryDirectory() as temporary:
            process = subprocess.Popen(
                [sys.executable, "-I", "-S", "-c", "import time; time.sleep(10)"],
                cwd=temporary,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                start_new_session=True,
            )
            original_wait = process.wait
            calls = []

            def cleanup_failure(timeout=None):
                calls.append(timeout)
                raise subprocess.TimeoutExpired("synthetic owned cleanup", timeout)

            try:
                with (
                    patch.object(installer.subprocess, "Popen", return_value=process),
                    patch.object(process, "wait", side_effect=cleanup_failure),
                ):
                    with self.assertRaises(subprocess.TimeoutExpired) as caught:
                        installer.child_run(
                            ["same-owned-process"], cwd=Path(temporary), env={}, timeout=0.05
                        )
                diagnostic = caught.exception._dsh_child_diagnostic
                self.assertEqual(diagnostic["stage"], "cleanup")
                self.assertEqual(diagnostic["primary_error"], "TimeoutExpired")
                self.assertEqual(diagnostic["cleanup_error"], "TimeoutExpired")
                self.assertEqual(calls, [2])
            finally:
                original_wait(timeout=2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
