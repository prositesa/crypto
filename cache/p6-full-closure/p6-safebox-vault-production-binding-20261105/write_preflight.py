"""Source-only implementation preflight, no product code or credential access."""
import hashlib
import json
import subprocess
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
out = Path(__file__).parent
ref = '4c1386f1efd689b21a1f80d6f506fc2323129d60'
def git(*args):
    return subprocess.check_output(['git', *args], cwd=root)
def sha(data):
    return hashlib.sha256(data).hexdigest()
paths = ['src/trader_safebox/sbx.py', 'src/trader_safebox/gate/senders.py', 'src/trader_safebox/gate/venueio.py', 'src/trader_safebox/vault/keys.py', 'src/trader_safebox/vault/filevault.py', 'src/trader_safebox/vault/filekeys.py', 'src/trader_safebox/vault/vaultkey.py', 'src/trader_safebox/consent/live.py', 'tests/safebox/vault/test_shared_kat.py', 'tests/fixtures/vault/linux_vault_v1.json']
report = {
    'status': 'PRECISE_READ_ONLY_PREFLIGHT_COMPLETE; ACTUAL_PRODUCTION_BINDING_HELD_ON_NAMED_MISSING_PRODUCERS',
    'source_main': git('rev-parse', 'HEAD').decode().strip(),
    'published_PR48_ref': ref,
    'source_pins': {p: sha((root / p).read_bytes()) for p in paths},
    'published_image_pins': {p: sha(git('show', ref + ':' + p)) for p in ['deploy/router/supervisor.py', 'deploy/router/supervisor_image.py']},
    'shared_source_PR48_comparison': {p: (root / p).read_bytes() == git('show', ref + ':' + p) for p in ['src/trader_safebox/sbx.py', 'src/trader_safebox/gate/senders.py', 'src/trader_safebox/vault/keys.py', 'src/trader_safebox/vault/filevault.py']},
    'effective_scope_hashes': {p: sha((root / p).read_bytes()) for p in ['.cache/si-design/PLAN.md', '.cache/p5-design/PLAN.md', '.cache/brain-design/PLAN.md', '.cache/linux-design/PLAN.md', 'docs/spec/RULES-PRECEDENCE.md', 'docs/spec/readme-answers.md']},
    'owner': 'SI3 separateSafeBoxFileVault + SI4 KeyManager/intake + SI5 production venueIO; actual image/root FD3 launch custody owner PR48/L9 and SI process boundary. SI8 owns checked staged key activation; SI9 owns initialization/migration/binding. P5 AM5 keeps Core keyless after its transition; Q-SI3-1/A3 explicitly retains separate CoreLinuxvault until SI9, unchanged.',
    'actual_existing_entry': 'python -I -m trader_safebox.sbx serve -> sbx.main -> production_layout + SafeBox SystemClock -> serve(..., seams=production_seams()). production_seams only installs guard_config/image release hash; keys=None. _serve composes ONEVenueIo(keys=seams.keys,... SAMEclock/WeightBook/Relay/Ledger); None yields NoReader/no private sessions.',
    'genuine_existing_constructor_chain': [
        'SafeBox vault.vaultkey.read_key_intake(ownedInheritedFIFO): validates FIFO, reads documented current/next envelope, owns/closes fd; no env/credential-file read.',
        'SafeBox vault.filekeys.derive_intake(intake) returns FileKeys. Register/wipe original master holders in finally using existing owned secret primitives. No Core imports or library reimplementation.',
        'SafeBox FileVault.open(separateSafeBoxDirectory, file_keys, expected_uid=1010, namespace=SafeBox DEFAULT_NAMESPACE, clock=SAMEsbxClock): authenticate existing vault; NEVER create on startup/missing state. Exact directory must come from genuine initialized SafeBox state, not guessed /data/vault or invented new home.',
        'SafeBox KeyManager(actualFileVault,SAMEclock) -> VaultKeys(actualManager) -> Seams.keys. The same one KeySource is passed by existing VenueIo to GateDispatcher/SignedReader/private_streams. Origin/TLS/weight/relay/clock/RateBook/Stops/consent books and defaultLIVE_OFF/emptyauthorizedmetadata remain untouched.',
        'VaultKeys defaults BinanceEd25519/BybitRSA and OKX/KrakenHMAC; hmac_venues is explicit trusted binding, not caller preference or arbitrary fallback. Missing API id/failed native vault parse yields keyNone. Do not assume key presence means licence/live/permission approval.'
    ],
    'why_existing_parts_do_not_yet_make_actual_factory': [
        'sbx.main/production_seams have no FD3 intake/unlock owner; there is no SafeBox vault production module. Existing Core vault.production is intentionally separate and MUST NOT be imported/copied as a custody shortcut.',
        'PR48 supervisor_image.release_services returns SSH+Core ONLY. supervisor._UIDS has no sbox1010 service, and its launch code supplies keys.pipe(uid=CORE_UID) ONLY for name==core. Published brain role explicitly has no FD3. Thus real root-owned SafeBox role/UID1010 inherited FIFO producer is absent, not merely unwired constructor arguments. No class named ImageFD3 is found in actual SafeBox sources; Core FD3 route is not that producer.',
        'SI SF-0 startup requires separate /data/sb mount and authenticated initialized binding of vault + sbox.db genesis + pins + state_id. Existing root_handlers defaultempty and no concrete init/restore binding producer found on this path. sbx current serve can create Ledger state, which must not be reinterpreted as approved SafeBox initialization merely by passing keys.',
        'VaultKeys caches signers once until drop(). No production drop caller or concrete KeyActivation implementation exists: only consent.live.KeyActivation Protocol and Seams.key_activation=None. KeyManager has atomic generation/activate_next but that is consistency, NOT the IO activation safe point. Wiring cached keys without real stopped/drained sessions + same-account/key generation + permission/consent transaction would leave old credentials active or mislabel account continuity.',
        'No current authenticated ready/binding object ties a source to actual initialized SafeBox image role/account generation. A caller-created dataclass, arbitrary fd number, static account string or a favourable known-answer fixture must not become that authority.'
    ],
    'one_complete_actual_binding_goal': 'Actual IMAGE-owned SafeBox launch and bootstrap: verified initialized SafeBox state + inherited root-owned FD3 under uid1010 produces one owned vault/KeyManager/KeySource lifecycle, called by sbx.main and shared through existing production_seams/VenueIo; missing/invalid image/FD3/state stays keysNone/KEY_MISSING or UNRESTORED and signs zero bytes. Account/key activation must have a genuine safe-point or remain explicitly unimplemented/held, never silently cached across generation changes.',
    'proposed_exact_files_after_Root_owner_claim': {
        'actual_safeBox_consumer': ['src/trader_safebox/sbx.py (main/production_seams plus exact ownership/finally, not unused factory)', 'NEW src/trader_safebox/vault/production.py (separateSafeBox native intake/open/manager lifecycle; no Core crossimport)', 'NEW tests/safebox/vault/test_production_binding.py (fresh temp fixture only, complete actual-entry/locked/FD3/state/generation oracles)'],
        'genuine_image_missing_owner': ['PR48 deploy/router/supervisor_image.py (actual ROLE=sbox verified release/mount/UID1010 entry declaration)', 'PR48 deploy/router/supervisor.py (image-owned service UID declaration and FD3 delivery to SafeBox, never copyCore vault data)', 'NEW native image/SafeBox FIFO integration test under existing image owner'],
        'generation_initialization_missing_owner': ['SI4/SI8 actual KeyActivation checked/swap/unswap implementation with VaultKeys.drop+IO session safe point; exact path must be claimed from its owner', 'SI9 genuine initialized vault/DB/pins/state binding loader/root-init API; do not invent an init success record or auto-create state in bootstrap'],
        'existing_read_only_reuse': ['vaultkey.read_key_intake', 'filekeys.derive_intake', 'FileVault.open', 'KeyManager', 'VaultKeys', 'VenueIo', 'existing Guard/Consent/Stops/RateBook/WeightBook and sharedKAT fixture']
    },
    'minimum_genuine_next_implementation': 'Root should first assign the missing IMAGE sbox launch/custody producer as an actual image-role goal: trusted selected SafeBox release and required mount, nativeuid1010 setpriv/no-new-privileges, exactly one owned root-to-child FIFO fd3 with emptyenv, no Core secrets import or env fallback, parent/child cleanup/restart identity and held outcome when declaration absent. Existing KeyPayload.pipe can be reused INSIDE image owner after proper role declaration; ServiceSpec("sbox",...) is currently rejected, so a fixture-only declaration is not implementation. Its native test must execute actual child launch with publicKAT payload and assert UID/env/fd closure; no real RouterOS/deployment or credentials. Then assign actual SafeBox state-binding loader/activation owner before complete key-enabled factory acceptance.',
    'fresh_fixture_test_plan': [
        'Use existing public tests/fixtures/vault/linux_vault_v1.json known answers + fresh test-owned directory and original SafeBox clock; keep all existing KAT bytes/primitive tests. Build fresh FileVault with public fixture keys and synthetic generated keypair/APIid; no existing credential paths read, copied or imported.',
        'Exercise actual sbx.main composition through native test child/owned FIFO and selected initialized test image; observe real native FileVault/KeyManager/VaultKeys and same KeySource identity reaching existing VenueIo reader/dispatcher/stream constructors, without opening external sockets. No monkeypatch returning favourable signing/authority/data.',
        'Missing/no FIFO/non-FIFO/malformed/wrong key/namespace/uid/perms/file tamper/mount/state binding each failsclosed with no signer/network/thread leaks or state initialization. Absent genuineimageproducer remains held even when a caller supplies shape-correct declaration data.',
        'Known synthetic signature can be verified against its publickey offline (existing test_senders precedent); never real API/order/LIVE/paid calls. Key presence must not change LIVE_OFF, Stops, empty authorised instrument rows, venue licence or permission books.',
        'Rotate actual fresh vault generation/account fixture while old reads/session in flight: true activation/quiescence/drop/rebind must be observed, otherwise do not claim generation correctness. Reopen/close/failed intake must wipe ownedmaster buffers and retire cached signers after IO stop.',
        'Retain original sbx SI7 source-string test expecting seams=production_seams(): it needs explicit fixture/oracle disposition if actual production argument injection changes; do not silently delete assertions. Full primitive/isolation/native image/currentgates/review/verifiedmerge remain required.'
    ],
    'size_feasibility': 'HELD: exact complete goal cannot honestly be counted before ownership/source lease. SafeBox consumer3files alone could plausibly be source100-160+wholetests180-260+coord>280-420, but is NOT complete genuine IMAGE/state/generation binding. Missing realimage declaration/custody and native tests plus SI4/SI8/SI9 boundaries make whole actual production goal larger; no arbitrary <=400 partition or unusedfactory acceptance. Genuine independently usable image/state producer goals can land only with own complete contracts/tests/gates/review, then actual consumer remeasured.',
    'hard_constraints': ['Q-SI3-1/A3 Core Linux vault and KeyManager remain until SI9; no crossimport/copy/credential read, TMP-SB-L6 or LOCKED assertion change.', 'No new vault design, key format, deadline/default/risk/permission/approval/LIVE relaxation. Existing defaults failclosed.', 'Read-only preflight, no source proposal/production code/tests/imports/native/Docker/router/branches/HANDOFF/memory edits. No credentialfiles or realaccount calls.'],
    'next': 'Root chooses precise actual IMAGE custody/state-generation producer lease from these named missing APIs; do not call genericP0 status a solution or wire keysNone to an unproven foreign key source.'
}
(out / 'PREFLIGHT.json').write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print(json.dumps({'status': report['status'], 'sha256': sha((out / 'PREFLIGHT.json').read_bytes())}))
