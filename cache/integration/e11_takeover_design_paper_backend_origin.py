import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-paper-issuer'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/backend-origin-remedy-v1'
SOURCE = '59171373732830135a189a212053c5ef5476804a'

def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

def source(path: str) -> bytes:
    return subprocess.check_output(['git', 'show', SOURCE + ':' + path], cwd=W)

out = Q / 'CONCRETE_ISSUER_DESIGN_E11.json'
assert not out.exists()
cause = Q / 'CAUSAL_HOST_METADATA_RECEIPT.json'
receipt = json.loads(cause.read_text(encoding='utf-8'))
assert receipt['source_head'] == SOURCE
assert 'COUNTERFEIT_METADATA_ACCEPTED' in receipt['stdout']
assert receipt['native_acceptance'] is False
np = 'src/trader/risk/native_paper.py'
assert sha(source(np)) == receipt['native_paper_sha256']
paths = (np, 'src/trader/store/repos/paper.py', 'src/trader/sys/service/paper_runtime.py', 'src/trader/risk/paper_config.py', 'src/trader/risk/paper_guard.py', 'src/trader/admin/ctl/virtual_account.py')
pins = {path: sha(source(path)) for path in paths}
record = {
    'state': 'ROOT_APPROVED_BOUNDED_TECHNICAL_DESIGN_NOT_IMPLEMENTATION_OR_ACCEPTANCE',
    'author': 'e11_takeover nonauthor integrated reviewer; jointly delivered to Root/UID',
    'utc': datetime.now(timezone.utc).isoformat(),
    'source_basis': SOURCE,
    'source_sha256': pins,
    'finding': 'NP-BACKEND-ORIGIN-03',
    'reused_measured_cause': {'path': str(cause), 'sha256': sha(cause.read_bytes()), 'scope': 'Actual counterfeit metadata accepted by exact original code with no callback/Store/SQL/network/native effect. Do not replay; this establishes only the metadata-origin defect, not native acceptance.'},
    'root_disposition': 'Root accepted intended existing trusted loaded-module/concrete canonical constant boundary and authorized UID continuation contingent on same source integrity. No generic latch/register; original post-COMMIT accounting and receipt origin stay independent of observer lifetime.',
    'approved_exact_api': 'Risk zero-argument _make_native_paper_issuer() resolves actual loaded canonical Store module as lookup ADDRESS and captures the real concrete class/constructor/native_binding/nine function objects plus globals. No caller type/callback parameters or installer latch. Store declares ONE _NATIVE_PAPER_ISSUER and closed original constructor/binding wrappers. _issue_native_paper_backend(source) accepts the original source only and uses the fixed definition table.',
    'existing_architecture_precedent': {
        'risk.paper_config': '_native_composition_descriptor and _checked_composition authenticate actual loaded ModuleType namespace, concrete producer class/function identity, function.__globals__, builtin instance dictionary descriptor and the actual canonical module-owned immutable _NATIVE_COMPOSITION object.',
        'risk.paper_guard': 'Equivalent concrete native guard composition authentication.',
        'admin.ctl.virtual_account': 'Canonical original composition constants declared only after their real classes are defined (original lines2479/2484).',
        'scope': 'Reuse this concrete mechanism for one PAPER issuer. No Risk->Store import, importlib trick, stack/frame scan or broad new plugin/registration framework.',
    },
    'trusted_boundary': [
        'Actual Store.paper module declares ONE immutable canonical _NATIVE_PAPER_ISSUER after the real PaperRepository definition. A risk-side capsule factory has NO global first-call type registry, installer latch or mutable selected issuer.',
        'Every consumer authenticates the actual already-loaded canonical ModuleType namespace, exact namespace PaperRepository object, exact canonical issuer constant identity, original constructor/native_binding functions and all nine fixed function objects in that original class namespace. Each original Store function.__globals__ is the actual same module namespace. The known module key is a lookup address; acceptance comes from these retained concrete object/namespace/canonical-constant identities, not a module/type name string or method shape.',
        'An arbitrary factory call before Store.paper is fully declared mutates no authority and cannot pass the missing canonical-constant check. After declaration a foreign type/callback set or a freshly manufactured capsule, even naming the real class, is not the actual module-owned capsule. Refuse it without poisoning the later genuine Store import.',
        'This uses the project existing trusted loaded-module/source integrity boundary. It does not claim protection against arbitrary in-process replacement of sys.modules/canonical module globals/closures or execution of unreviewed Python. Do not invent such a threat-model expansion to block a practical fix.',
    ],
    'completed_instance_and_backend_issuance': [
        'The same canonical capsule closes over the original constructor and native_binding plus private identity registries. Wrap the actual constructor without moving its algorithm: after the original constructor returns normally, record only that exact concrete source instance and a frozen original Writer/Clock/financial/settings/schema capture. A constructor exception records nothing; copied fields or object.__new__(PaperRepository) never create the private registration.',
        'Wrap actual native_binding with a private, bounded per-invocation one-use issuance token, then call the held original native_binding. Backend issuance consumes that token for the SAME registered source and fixes callbacks from the trusted definition table, not caller-donated __func__ values. No public register_instance/install_backend operation is exposed. Preserve single backend per actual source and reject a direct private constructor/helper call or a concurrent foreign issue. Only short registry synchronization; no global lock spans Writer I/O.',
        'Before returning the original binding result, the private registry contains the exact source/backend/original-constructor capture. Verify original native_binding returns precisely that backend, source._native_backend is that exact backend, and current class/instance operations still match the trusted definition. Successful genuine binding may be reused; it cannot mint a second independent owner. A pending issuance ticket is never permission to restore or invoke an effect before binding is completed.',
        'NativePaperBackend construction/check_metadata/restore/publication and returned/physical verifier entrypoints check canonical definition plus actual backend registration BEFORE invoking any donated callback or trusting its fields. Resolve fixed original functions from the trusted definition; caller-provided callbacks/seals, exact class shape and instance result pointers cannot establish issuance.',
    ],
    'fixed_original_nine_functions': [
        'PaperRepository.restore_native_risk',
        'PaperRepository._publish_native_decision',
        'PaperRepository._bind_native_owner',
        'PaperRepository._verify_native_owner',
        'PaperRepository._current_native_work',
        'PaperRepository._capture_native_work',
        'PaperRepository._verify_native_commit',
        'PaperRepository._retire_native_commit',
        'PaperRepository._verify_native_return',
    ],
    'lifetime_split_must_survive': [
        'New work/current metadata uses original live Writer/Clock/config/root/deadline checks in addition to issuance.',
        'Actual physical receipt validation authenticates canonical definition/backend and original Store post-FULL registry WITHOUT requiring successful observer, unexpired horizon or an open caller repository. Keep immediate original post-COMMIT _account_physical before fallible replay, with latest restrictive clock/market siblings. A canceled/expired observer cannot leave actual committed finance unaccounted.',
        'Actual Writer-return registry and immutable per-work capture remain required; origin repair does not replace them. Physically failed unknown work remains held; actual worker reaping still precedes accounted retirement. No borrowed Writer disposal or readiness grant.',
    ],
    'identity_registry_cautions': [
        'Current NativePaperBackend is frozen slots without weakref support and generated equality/hash traverses fields. An identity WeakKey backend registry needs explicit identity semantics (eq=False and weakref_slot=True) or equivalent bounded identity witness; do not assume the current dataclass is weak-key usable.',
        'Weak-key values must not strongly retain their source/backend key through a capture graph. Use a private weak identity registration with the exact source/backend retaining its immutable witness; copied witness fields alone cannot add the missing identity key. Keep state scoped to this one issuer and actual lifetimes.',
        'Any issuance lock protects short registry state only. Original constructor/native_binding Store work runs outside a global registry lock; no new Core hot-path Writer wait is introduced.',
    ],
    'meaningful_validation_after_authoring': [
        'Reuse measured original counterfeit metadata acceptance. The same host-only probe must refuse candidate source before any foreign callback; report only this scope.',
        'Constructor-bypassed exact-class shell with copied fields; foreign/duplicate/pre-load composition attempt and later genuine load; altered class constructor/native_binding or one of nine methods; direct forged backend/private issuer; replaced Writer/Clock/financial/config capture all refuse at the intended origin boundary.',
        'Real original PaperRepository successful constructor/native_binding/startup/source/read/decision/expiry remain genuine positive controls after F release. Existing actual FULL cancel/expire/invalidation accounting and hostile result/receipt/once-issued Work controls remain unchanged and must still pass on the actual current union.',
        'Qualify current input/architecture/H1-H5 source anchors, clean mandatory pregate and its printed all-owner affected leg with source receipts before any train acceptance; native x86/ARM/full gates, exact integrated review/verified merge and phase acceptance remain separate.',
    ],
    'limits': 'Design only. No product/test edits, imports, host probe replay or native test executed by reviewer. Original NP-PHYSICAL-01/NP-ISSUED-WORK-02 source disposition remains; NP-BACKEND-ORIGIN-03 stays OPEN until actual remedy and qualification. Actual clock/S9/config/fee/prepared/default/PAPER/full phases5/6 remain OPEN.',
}
out.write_text(json.dumps(record, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print('DESIGN', str(out))
print('SHA256', sha(out.read_bytes()))
