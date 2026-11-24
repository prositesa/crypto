"""Extend only cache candidate with actual Outbox and native FD7 SSL loading."""
from __future__ import annotations

import subprocess
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
O = C / ".cache/integration/p6-default-portal-ca-01a20b61/candidate"
BASE = "3a1850653ae8427754d727727fb45229eefcfbbb"


def replace(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise RuntimeError(f"exact anchor refused: {old[:100]!r}")
    return text.replace(old, new, 1)


def original(path: str) -> str:
    return subprocess.run(["git", "show", f"{BASE}:{path}"], cwd=C, check=True, capture_output=True).stdout.decode()


def main() -> None:
    path = O / "src/trader_safebox/gate/portal.py"
    text = path.read_text()
    text = replace(text, "    from cryptography.hazmat.primitives.asymmetric import ec\n", "    from cryptography.hazmat.primitives.asymmetric import ec\n\n    from trader_safebox.mail.queue import Outbox\n")
    text = replace(text, "        issuer: Callable[[str, int], Leaf] | None = None,\n", "        issuer: Callable[[str, int], Leaf] | None = None,\n        outbox: 'Outbox | None' = None,\n")
    text = replace(text, "        self._ledger = ledger\n", "        self._ledger = ledger\n        self._outbox = outbox\n")
    start = text.index("        self._ledger.record(\n            LedgerKind.PORTAL_LEAF,")
    end = text.index('        return {"leaf_pem": leaf.pem, "sha256": leaf.sha256}', start)
    text = text[:start] + '''        with self._ledger.atomic() as tx:
            tx.record(
                LedgerKind.PORTAL_LEAF,
                {
                    "sha256": leaf.sha256, "not_after_ns": leaf.not_after_ns,
                    "csr_sha256": csr_sha256, "leaf_pem": leaf.pem,
                },
            )
            if self._outbox is not None:
                self._outbox.queue(tx, "RECEIPT_PORTAL_LEAF", {
                    "sha256": leaf.sha256, "not_after_ns": leaf.not_after_ns,
                })
''' + text[end:]
    text = replace(text, '''        last = self._last_issue()
''', '''        with self._issuance:
            return self._due()

    def _due(self) -> bool:
        last = self._last_issue()
''')
    text = replace(text, '''        self._ledger.record(LedgerKind.PORTAL_LEAF_DUE, {"not_after_ns": not_after})
''', '''        with self._ledger.atomic() as tx:
            tx.record(LedgerKind.PORTAL_LEAF_DUE, {"not_after_ns": not_after})
            if self._outbox is not None:
                self._outbox.queue(tx, "PORTAL_LEAF_DUE", {"not_after_ns": not_after})
''')
    path.write_text(text, newline="\n")
    path = O / "src/trader_safebox/sbx.py"
    path.write_text(replace(path.read_text(), "            seams.portal_ca, ledger, clock, issuer=seams.portal_issuer\n", "            seams.portal_ca, ledger, clock, issuer=seams.portal_issuer, outbox=consent.outbox\n"), newline="\n")
    name = "src/trader_safebox/mail/data/templates.toml"
    text = original(name) + '''

[template.RECEIPT_PORTAL_LEAF]
source = "SBOX"
urgent = false
subject = "[الصندوق الآمن] إيصال شهادة البوابة"
lines = ["أصدر الصندوق الآمن شهادة البوابة المرفقة بصمتها وموعد انتهائها."]
link = ""
condition = []
fields = { sha256 = "SHA256", not_after_ns = "UTC_NS" }

[template.PORTAL_LEAF_DUE]
source = "SBOX"
urgent = true
subject = "[الصندوق الآمن] عاجل: تجديد شهادة البوابة"
lines = ["لم تُجدّد شهادة البوابة وبقي على انتهائها ٢١ يوماً أو أقل."]
link = ""
condition = ["not_after_ns"]
fields = { not_after_ns = "UTC_NS" }
'''
    (O / name).parent.mkdir(parents=True, exist_ok=True)
    (O / name).write_text(text, encoding="utf-8", newline="\n")
    name = "src/trader_dash/server.py"
    text = replace(original(name), "import argparse\n", "import argparse\nimport fcntl\n")
    marker = "def build_server(settings: ServerSettings, application: ASGIApp) -> uvicorn.Server:\n"
    addition = '''_TLS_INPUT_FD: Final = 7
_TLS_SEALS: Final = fcntl.F_SEAL_SEAL | fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK
_TLS_CHUNK: Final = 8192


def _inherited_tls_context() -> ssl.SSLContext:
    """Consume Root's actual inherited leaf-only FD7 at native1002.

    Root's persistent0600 key and CA-private material are never opened here.
    Inherited read capability does not imply permission to reopen its Root inode
    through /proc. Only an anonymous private1002 staging FD bridges stdlibSSL's
    pathname ABI; it and7 retire before the server can listen.
    """
    owned: list[int] = [_TLS_INPUT_FD]
    material = bytearray()
    primary: BaseException | None = None
    try:
        _require(condition=os.getresuid() == (_PORTAL_UID,) * 3 and os.getresgid() == (_PORTAL_UID,) * 3)
        info = os.fstat(_TLS_INPUT_FD)
        flags = fcntl.fcntl(_TLS_INPUT_FD, fcntl.F_GETFL)
        _require(condition=(
            stat.S_ISREG(info.st_mode) and info.st_uid == 0 and info.st_gid == 0
            and stat.S_IMODE(info.st_mode) == 0o400 and info.st_nlink == 0
            and 0 < info.st_size <= _MAX_FILE_BYTES
            and flags & os.O_ACCMODE == os.O_RDONLY and not flags & os.O_PATH
            and fcntl.fcntl(_TLS_INPUT_FD, fcntl.F_GET_SEALS) == _TLS_SEALS
        ))
        identity = _identity(info)
        while len(material) < info.st_size:
            part = os.pread(_TLS_INPUT_FD, min(_TLS_CHUNK, info.st_size - len(material)), len(material))
            _require(condition=bool(part))
            material.extend(part)
            part = b""
        _require(condition=_identity(os.fstat(_TLS_INPUT_FD)) == identity)
        staging = os.memfd_create("portal-leaf-tls", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
        owned.append(staging)
        while offset := os.lseek(staging, 0, os.SEEK_CUR):
            # A freshly made memfd starts at zero; never accept a pre-filled FD.
            _require(condition=offset == 0)
        view = memoryview(material)
        try:
            while view:
                written = os.write(staging, view)
                _require(condition=written > 0)
                view = view[written:]
        finally:
            view.release()
        os.fchmod(staging, 0o400)
        fcntl.fcntl(staging, fcntl.F_ADD_SEALS, _TLS_SEALS)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.options |= ssl.OP_NO_COMPRESSION
        context.load_cert_chain(f"/proc/self/fd/{staging}")
    except BaseException as error:
        primary = error
        raise
    else:
        return context
    finally:
        material[:] = bytes(len(material))
        cleanup: BaseException | None = None
        for descriptor in reversed(owned):
            try:
                os.close(descriptor)
            except BaseException as error:  # noqa: BLE001 -- Attempt every actual owned FD, retaining primary.
                if cleanup is None:
                    cleanup = error
        if cleanup is not None:
            if primary is not None:
                raise primary from cleanup
            raise cleanup


'''
    text = replace(text, marker, addition + '''def build_server(
    settings: ServerSettings, application: ASGIApp, *, tls_context: ssl.SSLContext | None = None
) -> uvicorn.Server:
''')
    text = replace(text, "    context = _tls_context(settings.tls_directory)\n", "    context = _tls_context(settings.tls_directory) if tls_context is None else tls_context\n")
    text = replace(text, '''        application = create_app(settings.core_path, settings.request_policy())
        build_server(settings, application).run()
''', '''        context = _inherited_tls_context()
        application = create_app(settings.core_path, settings.request_policy())
        build_server(settings, application, tls_context=context).run()
''')
    (O / name).parent.mkdir(parents=True, exist_ok=True)
    (O / name).write_text(text, newline="\n")
    print("CACHE Outbox and default inherited TLS candidate written; tracked writes0/runtime0")


if __name__ == "__main__":
    main()
