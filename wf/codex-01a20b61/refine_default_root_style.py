"""Development-only narrowing of the new Root helper; no product imports."""
from pathlib import Path

P = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-default-portal-ca-01a20b61/deploy/router/portal_tls.py")
text = P.read_text()
text = text.replace("PortalTlsHeld", "PortalTlsError")
text = text.replace('META_LIMIT: Final = 1024\n', 'META_LIMIT: Final = 1024\n_DIRECTORY_MODE: Final = 0o700\n_PRIVATE_MODE: Final = 0o600\n_WORKER_ARGUMENTS: Final = 2\n_DEADLINE_DIGITS: Final = 20\n')
text = text.replace("stat.S_IMODE(info.st_mode) != 0o700", "stat.S_IMODE(info.st_mode) != _DIRECTORY_MODE")
text = text.replace("stat.S_IMODE(lock_info.st_mode) != 0o600", "stat.S_IMODE(lock_info.st_mode) != _PRIVATE_MODE")
text = text.replace("len(arguments) != 2", "len(arguments) != _WORKER_ARGUMENTS")
text = text.replace("len(arguments[1]) > 20", "len(arguments[1]) > _DEADLINE_DIGITS")
text = text.replace("    key = None\n    raw = directory.read", "    key: object = None\n    raw = directory.read")
text = text.replace("        assert self.operation_ns is not None\n", "        if self.operation_ns is None:\n            raise PortalTlsError(\"PORTAL_TLS_POLICY\")\n")
text = text.replace("x509.KeyUsage(True, False, False, False, False, False, False, False, False)", '''x509.KeyUsage(
                digital_signature=True, content_commitment=False, key_encipherment=False,
                data_encipherment=False, key_agreement=False, key_cert_sign=False,
                crl_sign=False, encipher_only=False, decipher_only=False,
            )''')
text = text.replace('self.supervisor._terminate(runtime, self.clock.mono_ns())', 'self.supervisor._terminate(runtime, self.clock.mono_ns())  # noqa: SLF001 -- Same original Runtime owner; no new process controller.')
text = text.replace('group = self.kernel._HelperGroup()', 'group = self.kernel._HelperGroup()  # noqa: SLF001 -- Original native birth/group owner retained before fork.')
text = text.replace('child = self.kernel._fork_exec(', 'child = self.kernel._fork_exec(  # noqa: SLF001 -- Original single native fork primitive.')
P.write_text(text, newline="\n")
