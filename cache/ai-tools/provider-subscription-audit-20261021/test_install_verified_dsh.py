"""Stdlib-only installer tests: synthetic wheel and explicit temporary home; no vendor runs."""

from __future__ import annotations

import hashlib
import importlib.util
import io
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
