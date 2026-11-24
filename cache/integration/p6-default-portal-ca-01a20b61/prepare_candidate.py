"""CACHE-only, exact Source3a proposal. Never modifies a tracked worktree."""
from __future__ import annotations

import ast
import difflib
import hashlib
import json
import subprocess
from pathlib import Path

BASE = "3a1850653ae8427754d727727fb45229eefcfbbb"
REPO = Path("C:/Users/NSDAA/CRYPTO")
OUT = REPO / ".cache/integration/p6-default-portal-ca-01a20b61"
PATHS = (
    "src/trader_safebox/gate/portal.py",
    "src/trader_safebox/vault/tls_ca.py",
    "src/trader_safebox/sbx.py",
)


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def original(path: str) -> bytes:
    return subprocess.run(
        ["git", "show", f"{BASE}:{path}"], cwd=REPO,
        check=True, capture_output=True,
    ).stdout


def replace(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise RuntimeError(f"exact anchor refused: {old[:100]!r}")
    return text.replace(old, new, 1)


def portal(text: str) -> str:
    text = replace(text, "import secrets\n", "import secrets\nimport threading\n")
    text = replace(text, "from collections.abc import Mapping", "from collections.abc import Callable, Mapping")
    text = replace(text, "@dataclass(frozen=True, slots=True)\nclass PortalCa:", '''class PortalCaUnavailableError(PortalLeafError):
    """The existing in-vault CA cannot issue; never initialize or repair it here."""


@dataclass(frozen=True, slots=True)
class PortalCa:''')
    text = replace(text, '''    def __init__(self, ca: PortalCa, ledger: Ledger, clock: Clock) -> None:
        self._ca = ca
        self._ledger = ledger
        self._clock = clock
''', '''    def __init__(
        self,
        ca: PortalCa | None,
        ledger: Ledger,
        clock: Clock,
        *,
        issuer: Callable[[str, int], Leaf] | None = None,
    ) -> None:
        if (ca is None) == (issuer is None):
            raise ValueError("exactly one portal issuer is required")
        if ca is not None:
            self._issue: Callable[[str, int], Leaf] = lambda csr, now: build_leaf(csr, ca, now)
        elif issuer is not None:
            self._issue = issuer
        self._ledger = ledger
        self._clock = clock
        self._issuance = threading.Lock()
''')
    text = replace(text, '''        del lease
        csr = payload.get("csr_pem")
''', '''        del lease
        with self._issuance:
            return self._issue_once(payload)

    def _issue_once(self, payload: Mapping[str, object]) -> Mapping[str, object] | None:
        csr = payload.get("csr_pem")
''')
    text = replace(text, '''        now = self._clock.now_utc_ns()
        last = self._last_issue()
        if last is not None and now - last[0] < ISSUE_EVERY_NS:
            return {"refused": "RATE"}
''', '''        if not csr.isascii() or not 0 < len(csr) <= CSR_MAX_BYTES:
            return {"refused": "CSR"}
        csr_sha256 = hashlib.sha256(csr.encode("ascii")).hexdigest()
        now = self._clock.now_utc_ns()
        rows = self._ledger.rows(LedgerKind.PORTAL_LEAF)
        if rows and now - rows[-1][0] < ISSUE_EVERY_NS:
            previous = rows[-1][1]
            if (
                previous.get("csr_sha256") == csr_sha256
                and type(previous.get("leaf_pem")) is str
                and type(previous.get("sha256")) is str
            ):
                return {"leaf_pem": previous["leaf_pem"], "sha256": previous["sha256"]}
            return {"refused": "RATE"}
''')
    text = replace(text, '''        if set(payload) != {"csr_pem"} or type(csr) is not str:
            return None
        if not csr.isascii() or not 0 < len(csr) <= CSR_MAX_BYTES:
            return {"refused": "CSR"}
''', '''        if (
            set(payload) != {"csr_pem"}
            or type(csr) is not str
            or not csr.isascii()
            or not 0 < len(csr) <= CSR_MAX_BYTES
        ):
            return None
''')
    text = replace(text, '''            leaf = build_leaf(csr, self._ca, now)
        except PortalLeafError:
''', '''            leaf = self._issue(csr, now)
        except PortalCaUnavailableError:
            return {"refused": "CA"}
        except PortalLeafError:
''')
    text = replace(text, '''            LedgerKind.PORTAL_LEAF, {"sha256": leaf.sha256, "not_after_ns": leaf.not_after_ns}
''', '''            LedgerKind.PORTAL_LEAF,
            {
                "sha256": leaf.sha256, "not_after_ns": leaf.not_after_ns,
                "csr_sha256": csr_sha256, "leaf_pem": leaf.pem,
            },
''')
    return text


def ca(text: str) -> str:
    text = replace(text, "    from trader_safebox.vault.clock import Clock\n", "    from trader_safebox.gate.portal import Leaf\n    from trader_safebox.vault.clock import Clock\n")
    start = text.index("def _record(raw: bytes,")
    end = text.index("\n\ndef _pem(", start)
    text = text[:start] + '''@dataclass(frozen=True, slots=True)
class _PublicRecord:
    state_id: str
    intent_sha256: str
    csr_sha256: str
    created_utc_ns: int
    leaf_pem: str


def _public_record(raw: bytes) -> _PublicRecord:
    try:
        value: object = json.loads(
            raw.decode("ascii"), object_pairs_hook=_pairs,
            parse_float=_not_number, parse_constant=_not_number,
        )
        if (
            not isinstance(value, dict)
            or set(value) != _RECORD_FIELDS
            or value["format"] != _RECORD_FORMAT
            or type(value["state_id"]) is not str
            or _STATE_ID.fullmatch(value["state_id"]) is None
            or value["state_id"] == "0" * 32
            or type(value["intent_sha256"]) is not str
            or _SHA256.fullmatch(value["intent_sha256"]) is None
            or type(value["csr_sha256"]) is not str
            or _SHA256.fullmatch(value["csr_sha256"]) is None
            or type(value["created_utc_ns"]) is not int
            or not 0 <= value["created_utc_ns"] <= _MAX_UTC_NS
            or type(value["leaf_pem"]) is not str
            or not value["leaf_pem"].isascii()
            or not 0 < len(value["leaf_pem"]) <= CERTIFICATE_MAX_BYTES
            or _canonical(cast("dict[str, str | int]", value)) != raw
        ):
            raise TlsCaError(_REFUSED)  # noqa: TRY301 -- Closed authenticated DATA schema.
    except Exception:  # noqa: BLE001 -- Never expose stored DATA or backend text.
        raise TlsCaError(_REFUSED) from None
    return _PublicRecord(
        value["state_id"], value["intent_sha256"], value["csr_sha256"],
        value["created_utc_ns"], value["leaf_pem"],
    )


def _record(raw: bytes, request: TlsInitRequest, csr_sha256: str) -> tuple[int, str]:
    value = _public_record(raw)
    if (
        value.state_id != request.state_id
        or value.intent_sha256 != request.intent_sha256
        or value.csr_sha256 != csr_sha256
    ):
        raise TlsCaError(_REFUSED)
    return value.created_utc_ns, value.leaf_pem
''' + text[end:]
    point = "    def initialize(self, request: TlsInitRequest) -> TlsCertificates:\n"
    addition = '''    def issue_portal_leaf(self, csr_pem: str, now_ns: int) -> Leaf:
        """Use the already initialized CA inside its vault owner; return only a leaf.

        The native bound bootstrap composes this method into the original root-only
        PortalLeaf handler. No initializer, CA export, private holder, publication,
        approval, state write or clock/deadline authority is introduced here.
        """
        from cryptography.hazmat.primitives.asymmetric import ec  # noqa: PLC0415 -- Explicit operation only.
        from cryptography.hazmat.primitives.serialization import load_der_private_key  # noqa: PLC0415 -- Explicit operation only.

        from trader_safebox.gate.portal import (  # noqa: PLC0415 -- Preserve the original CSR/profile builder.
            PortalCa,
            PortalCaUnavailableError,
            _csr_key,
            build_leaf,
        )

        # Reject a foreign public CSR before opening any private material.
        _csr_key(csr_pem)
        key = None
        signer = None
        try:
            if type(now_ns) is not int or not 0 <= now_ns <= _MAX_UTC_NS:
                raise TlsCaError(_REFUSED)  # noqa: TRY301 -- Original handler supplies its captured clock DATA.
            now = datetime.datetime.fromtimestamp(now_ns // _NS_PER_S, tz=datetime.UTC)
            generation = self._vault.generation()
            binding = read_binding(self._vault)
            if binding is None or not all(self._vault.exists(name) for name in ENTRIES):
                raise TlsCaError(_REFUSED)  # noqa: TRY301 -- Never create missing CA material at ordinary start.
            with self._vault.fetch(PUBLIC_RECORD_ENTRY) as held_record:
                if not 0 < held_record.byte_length <= RECORD_MAX_BYTES:
                    raise TlsCaError(_REFUSED)  # noqa: TRY301 -- Keep the Secret context through refusal.
                with held_record.view() as value:
                    record = _public_record(bytes(value))
            if record.state_id != binding.state_id:
                raise TlsCaError(_REFUSED)  # noqa: TRY301 -- Reuse only this authenticated bound state.
            with self._vault.fetch(CA_CERTIFICATE_ENTRY) as certificate:
                ca = _parse_certificate(_pem(certificate, CERTIFICATE_MAX_BYTES))
            old_leaf = _parse_certificate(record.leaf_pem)
            old_public = old_leaf.public_key()
            if not isinstance(old_public, ec.EllipticCurvePublicKey):
                raise TlsCaError(_REFUSED)  # noqa: TRY301 -- The stored SI9 profile remains fixed.
            created = datetime.datetime.fromtimestamp(record.created_utc_ns // _NS_PER_S, tz=datetime.UTC)
            with self._vault.fetch(CA_PRIVATE_ENTRY) as private:
                # Check the original complete profile at its actual issuance time.
                # sbweb leaf expiry is not a new authority to recreate the CA.
                _verify(ca, old_leaf, private, old_public, record.created_utc_ns, created)
                if (
                    not ca.not_valid_before_utc <= now < ca.not_valid_after_utc
                    or now - BACKDATE + LEAF_VALIDITY > ca.not_valid_after_utc
                    or self._vault.generation() != generation
                ):
                    raise TlsCaError(_REFUSED)  # noqa: TRY301 -- Read one authenticated CA generation.
                with private.view() as value:
                    key = load_der_private_key(value, password=None)
                if not isinstance(key, ec.EllipticCurvePrivateKey):
                    raise TlsCaError(_REFUSED)  # noqa: TRY301 -- Never export a backend private holder.
                signer = PortalCa(key, ca)
                leaf = build_leaf(csr_pem, signer, now_ns)
                if self._vault.generation() != generation:
                    raise TlsCaError(_REFUSED)  # noqa: TRY301 -- Recheck after signing, before returning public output.
        except Exception:  # noqa: BLE001 -- No private/backend context crosses this operation.
            raise PortalCaUnavailableError("TLS_CA_UNAVAILABLE") from None
        else:
            return leaf
        finally:
            signer = None
            key = None

'''
    return replace(text, point, addition + point)


def sbx(text: str) -> str:
    text = replace(text, "from trader_safebox.gate.portal import PortalCa, PortalLeaf", "from trader_safebox.gate.portal import Leaf, PortalCa, PortalLeaf")
    text = replace(text, "from trader_safebox.vault.tls_owner import TlsInitOwner", "from trader_safebox.vault.tls_ca import TlsCa\nfrom trader_safebox.vault.tls_owner import TlsInitOwner")
    text = replace(text, "    portal_ca: PortalCa | None = None\n", "    portal_ca: PortalCa | None = None\n    portal_issuer: Callable[[str, int], Leaf] | None = None\n")
    text = replace(text, '''    if seams.portal_ca is not None:
        table["tls.portal_leaf"] = PortalLeaf(seams.portal_ca, ledger, clock)
''', '''    if seams.portal_ca is not None or seams.portal_issuer is not None:
        table["tls.portal_leaf"] = PortalLeaf(
            seams.portal_ca, ledger, clock, issuer=seams.portal_issuer
        )
''')
    text = replace(text, '''                    _write_status(layout, word(), clock)
                    _consent_tick(consent, shell, mailer)
''', '''                    _write_status(layout, word(), clock)
                    portal = verbs.get("tls.portal_leaf")
                    if isinstance(portal, PortalLeaf):
                        portal.due()
                    _consent_tick(consent, shell, mailer)
''')
    text = replace(text, '''        keys=VaultKeys(KeyManager(bound.vault, clock)),
        bound_state=bound,
''', '''        keys=VaultKeys(KeyManager(bound.vault, clock)),
        portal_issuer=TlsCa(bound.vault, clock).issue_portal_leaf,
        bound_state=bound,
''')
    return text


def main() -> None:
    records = []
    patch = []
    for path, transform in zip(PATHS, (portal, ca, sbx), strict=True):
        before = original(path)
        text = before.decode("utf-8")
        candidate = transform(text).encode("utf-8")
        ast.parse(candidate, filename=path)
        for prefix, value in (("before", before), ("candidate", candidate)):
            target = OUT / prefix / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(value)
        patch.extend(difflib.unified_diff(text.splitlines(keepends=True), candidate.decode().splitlines(keepends=True), fromfile=f"a/{path}", tofile=f"b/{path}"))
        records.append({"path": path, "before_sha256": sha(before), "candidate_sha256": sha(candidate)})
    image = original("deploy/router/supervisor_image.py")
    tree = ast.parse(image)
    ensure = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "ensure_tls")
    constants = [n.value for n in ast.walk(ensure) if isinstance(n, ast.Constant)]
    if not {"-x509", "3650", "portal"}.issubset(set(constants) | {"portal"}):
        raise RuntimeError("measured actual ensure_tls boundary changed")
    evidence = {
        "base": BASE, "status": "CACHE_PROPOSAL_ONLY_RUNTIME_UNRUN",
        "first_actual_missing_boundary": {
            "path": "deploy/router/supervisor_image.py", "sha256": sha(image),
            "line": ensure.lineno, "self_signed_days": "3650",
            "seams_original_portal_issuer_absent": b"portal_issuer" not in original(PATHS[2]),
            "bound_original_portal_ca_absent": b"portal_ca=" not in original(PATHS[2]),
        },
        "source": records, "tracked_writes": 0, "runtime_jobs": 0,
        "remaining": ["Root native CSR/public reply/pair publication/FD7 transport/renewal/reload", "same-head integrated review", "all manifest/build/image/helper consumers", "Linux causal before/after", "whole B/required A", "native1010/1002/default timing/trust/pairing", "phase acceptance/release/deploy"],
    }
    (OUT / "issuer-composition.patch").write_text("".join(patch), encoding="utf-8", newline="\n")
    (OUT / "issuer-proposal.json").write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"status": evidence["status"], "paths": len(records), "tracked_writes": 0}))


if __name__ == "__main__":
    main()
