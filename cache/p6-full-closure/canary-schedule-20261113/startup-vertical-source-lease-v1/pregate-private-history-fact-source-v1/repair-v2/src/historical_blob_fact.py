"""One externally attested historical digest; never a protected-byte reader.

The published assertion is trusted as DATA under the explicit Root/P5 contract.
It does not prove the historical capture code or upgrade that run's qualification.
"""
import hashlib
import json
from pathlib import Path
import stat

OID = "007735c8c2f6a76bc7e5788597dbf8b32228b47f"
RAW_SHA256 = "eea4bf545dc8d9ef757c031d79cd400b40441e2b9b0eb9fd401bef283094a625"
SIZE = 475
HEAD = "65cf846ff8d953ec838b6e84f4109b7cd9662c36"
TREE = "b136079fa25681829bd06ef574df0068420238d8"
RESULT_SHA = "b612baf432036f126df141494c375b3755bcc22425b355ccaca8847eacd80f83"
BEFORE_SHA = "a43c50ce0d04586f4604efb35e3788a78d99e3f2dbd63830917020f08fdb7c07"
PINS = {
    "native155-before.json": (BEFORE_SHA, 772495),
    "native155-after.json": (BEFORE_SHA, 772495),
    "native155-root-result.json": (RESULT_SHA, 1960),
    "published-handoff.md": ("6dc714d0ef4a60de31e42de2f4a43812d8890bd9be45277de37225fb044b9def", 1442279),
    "publication-proof.json": ("2430f56cd28795243ad2b681f7d85018ae26bb3d861eabc5674ea62233efb6fd", 995),
}


def validate():
    """Validate only five fixed public metadata files; no caller mapping/root."""
    directory = Path(__file__).parent.parent / "data"
    if directory.is_symlink() or not directory.is_dir():
        raise RuntimeError("HOLD historical metadata directory")
    data = {}
    for name, (expected, size) in PINS.items():
        path = directory / name
        mode = path.lstat().st_mode
        if not stat.S_ISREG(mode) or path.is_symlink():
            raise RuntimeError("HOLD historical metadata type")
        raw = path.read_bytes()
        if len(raw) != size or hashlib.sha256(raw).hexdigest() != expected:
            raise RuntimeError("HOLD historical metadata identity")
        data[name] = raw
    if data["native155-before.json"] != data["native155-after.json"]:
        raise RuntimeError("HOLD historical before/after mismatch")
    before = json.loads(data["native155-before.json"])
    result = json.loads(data["native155-root-result.json"])
    publication = json.loads(data["publication-proof.json"])
    row = before["files"]["deploy/router/bootstrap.example.toml"]
    expected_row = {"mode": "100644", "git_blob": OID, "bytes": SIZE,
                    "sha256": RAW_SHA256, "physical_status": "RAW_MATCHES_GIT_BLOB"}
    if row != expected_row or before["head"] != HEAD or before["tree"] != TREE:
        raise RuntimeError("HOLD historical row/source")
    if before["git_metadata_count"] != 2546 or before["physical_included_count"] != 2546:
        raise RuntimeError("HOLD historical source census")
    if result["head"] != HEAD or result["tree"] != TREE or result["scope"] != "DIAGNOSTIC_NOT_QUALIFYING":
        raise RuntimeError("HOLD historical result scope")
    if result["identity"] != "PROVEN_CLEAN_AND_UNCHANGED" or not result["included_RAW_and_all_metadata_before_after_exact"]:
        raise RuntimeError("HOLD historical source identity")
    for name in ("ROOT_BEFORE.json", "ROOT_AFTER.json"):
        if result["actual_artifacts"][name] != {"bytes": 772495, "sha256": BEFORE_SHA}:
            raise RuntimeError("HOLD historical result binding")
    if publication["commit"] != "5a5635dd3396b5421cea71df9a5f31d20e2b5176" or publication["commit_time"] != "2026-11-14T14:00:09Z":
        raise RuntimeError("HOLD historical publication identity")
    handoff = data["published-handoff.md"]
    blob_oid = hashlib.sha1(b"blob " + str(len(handoff)).encode("ascii") + b"\0" + handoff).hexdigest()
    if blob_oid != "56ed31ecc21bffb67781b0f651b04b6763cecb78" or publication["git_blob"] != blob_oid:
        raise RuntimeError("HOLD public handoff Git binding")
    if RESULT_SHA not in handoff.decode("utf-8").splitlines()[154]:
        raise RuntimeError("HOLD public handoff receipt binding")
    return tuple((name, hashlib.sha256(raw).hexdigest()) for name, raw in sorted(data.items()))


def fact(oid):
    validate()
    if oid != OID:
        raise RuntimeError("HOLD uncovered historical fact")
    return RAW_SHA256, SIZE


LIMITATIONS = (
    "EXTERNALLY_ATTESTED_METADATA_NOT_RECONSTRUCTED_BYTES",
    "HISTORICAL_CAPTURE_CODE_PIN_NOT_ESTABLISHED",
    "OLD_ALIAS_PRIVACY_SCOPE_UNQUALIFIED",
    "OLD155_DIAGNOSTIC_NOT_NATIVE_OR_PHASE_ACCEPTANCE",
    "COMMIT_METADATA_NOT_SERVER_RECEIVE_TIME_OR_SIGNATURE",
)
