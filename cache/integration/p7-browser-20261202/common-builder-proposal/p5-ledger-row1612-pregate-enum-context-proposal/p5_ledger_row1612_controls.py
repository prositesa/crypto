from __future__ import annotations

import argparse
import importlib.util
import json
import subprocess
import sys
import tempfile
from hashlib import sha256
from pathlib import Path

LEDGER = "docs/evidence/phase-5/exit-evidence.json"
PHASE = "docs/evidence/phase-5/phase-exit.json"
TARGET = "tests/unit/service/test_paper_runtime.py"
ENUM_CONTEXT_PATHS = (
    "src/trader_domain/risk_state.py",
    "src/trader_domain/risk_codes.py",
    "src/trader_domain/market_quality.py",
)
LINE = 1612
PRIOR_PACKET_SHA = "4b3b8c8d7f86bb1e9254f0c743c81c2356143a55f600e7c38420f49708c0bc25"


def digest(data):
    return sha256(data).hexdigest()


def load_prior_helpers(path):
    spec = importlib.util.spec_from_file_location("verified_prior_p5_controller", path)
    assert spec and spec.loader
    helpers = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helpers)
    return helpers


def main():
    if sys.platform != "linux":
        raise SystemExit("Controller requires its owned Linux temporary Git repository.")
    sys.dont_write_bytecode = True
    parser = argparse.ArgumentParser()
    parser.add_argument("--packet", type=Path, required=True)
    parser.add_argument("--prior-packet", type=Path, required=True)
    options = parser.parse_args()
    packet = options.packet.resolve(strict=True)
    prior_packet = options.prior_packet.resolve(strict=True)
    manifest = json.loads((packet / "manifest.json").read_bytes())
    prior_raw = (prior_packet / "manifest.json").read_bytes()
    assert digest(prior_raw) == PRIOR_PACKET_SHA
    prior = json.loads(prior_raw)

    def payload(folder, files, name):
        data = (folder / name).read_bytes()
        assert (len(data), digest(data)) == (files[name]["bytes"], files[name]["sha256"]), name
        return data

    def old_payload(name):
        return payload(prior_packet, prior["files"], name)

    def new_payload(name):
        return payload(packet, manifest["files"], name)

    helper_path = prior_packet / "p5_venue_controls.py"
    old_payload("p5_venue_controls.py")
    helpers = load_prior_helpers(helper_path)
    with tempfile.TemporaryDirectory(prefix="p5-ledger-row1612-controls-") as temp:
        root = Path(temp)
        repo = root / "repo"
        repo.mkdir()
        helpers.git(repo, "init", "-q", "-b", "base", "--template=")
        helpers.git(repo, "unpack-objects", "-q", data=old_payload("public-git-objects.pack"))
        helpers.git(repo, "unpack-objects", "-q", data=new_payload("public-git-row1612-objects.pack"))
        helpers.git(repo, "unpack-objects", "-q", data=new_payload("public-git-row1612-enum-context.pack"))
        objects = helpers.git(
            repo, "cat-file", "--batch-all-objects", "--batch-check=%(objectname) %(objecttype)",
        ).decode().splitlines()
        advertised = (
            prior["public_git_objects"]
            + manifest["public_git_extension_objects"]
            + manifest["public_git_enum_context_objects"]
        )
        assert len(advertised) == len({row["oid"] for row in advertised}) == 79
        assert sorted(objects) == sorted(f"{row['oid']} {row['type']}" for row in advertised)

        def read_object(head, path):
            return helpers.git(repo, "show", f"{head}:{path}")

        pins = manifest["source_pairs"]
        publication = pins["published_ledger"]["head"]
        product = pins["accepted_paper_source"]["head"]
        current_head = pins["current_browser_paper_source"]["head"]
        ledger = read_object(publication, LEDGER)
        phase = read_object(publication, PHASE)
        historical = read_object(product, TARGET)
        current = read_object(current_head, TARGET)
        for data, key in (
            (ledger, "published_ledger"), (historical, "accepted_paper_source"),
            (current, "current_browser_paper_source"),
        ):
            assert digest(data) == pins[key]["sha256"] and len(data) == pins[key]["bytes"], key
        assert historical == read_object(publication, TARGET) and historical != current
        assert json.loads(ledger)["product_head"] == product

        for location, script in (("original", old_payload("pregate.py")), ("candidate", new_payload("pregate.py"))):
            helpers.write(root, f"{location}/pregate.py", script)
            for guard in helpers.GUARDS:
                helpers.write(root, f"{location}/{guard}", old_payload(f"guards/{guard}"))
        original_cli = root / "original/pregate.py"
        candidate_cli = root / "candidate/pregate.py"
        original = helpers.load_tool(original_cli, "p5_row1612_original")
        candidate = helpers.load_tool(candidate_cli, "p5_row1612_candidate")
        row = (LINE, TARGET)
        old = original.verified_p5_ledger_pins(LEDGER, ledger, read_object)
        assert old and row not in old
        assert candidate.verified_p5_ledger_pins(LEDGER, ledger, read_object) == old | {row: digest(historical)}
        phase_pins = original.verified_p5_ledger_pins(PHASE, phase, read_object)
        assert phase_pins and candidate.verified_p5_ledger_pins(PHASE, phase, read_object) == phase_pins
        print("PASS new exact leaf and all existing ledger/phase leaves")

        def wrong_accepted_read(head, path):
            return read_object(current_head if (head, path) == (product, TARGET) else head, path)

        assert candidate.verified_p5_ledger_pins(LEDGER, ledger, wrong_accepted_read) == {}
        assert original.verified_p5_ledger_pins(LEDGER, ledger, wrong_accepted_read) == old
        accepted_oid = pins["accepted_paper_source"]["blob"]
        loose = repo / ".git" / "objects" / accepted_oid[:2] / accepted_oid[2:]
        assert loose.is_file() and not loose.is_symlink()
        withheld = root / "owned-withheld-row1612-blob"
        loose.rename(withheld)
        try:
            try:
                read_object(product, TARGET)
            except subprocess.CalledProcessError:
                pass
            else:
                raise AssertionError("missing accepted historical blob still resolved")
            assert candidate.verified_p5_ledger_pins(LEDGER, ledger, read_object) == {}
            assert original.verified_p5_ledger_pins(LEDGER, ledger, read_object) == old
            assert candidate.verified_p5_ledger_pins(PHASE, phase, read_object) == phase_pins
        finally:
            withheld.rename(loose)
        assert read_object(product, TARGET) == historical
        print("PASS wrong or unavailable accepted Git blob fails closed")

        for path in ENUM_CONTEXT_PATHS:
            source = read_object(current_head, path)
            expected = manifest["enum_context_sources"][path]
            assert expected["head"] == current_head
            assert helpers.git(repo, "rev-parse", f"{current_head}:{path}").decode().strip() == expected["git_blob"]
            assert (len(source), digest(source)) == (expected["bytes"], expected["sha256"])
            helpers.write(repo, path, source)
        helpers.write(repo, LEDGER, ledger)
        helpers.write(repo, PHASE, phase)
        helpers.write(repo, TARGET, historical)
        helpers.write(repo, "docs/spec/readme-answers.md", b"# Controller fixture\n")
        base = helpers.commit(repo, "Published historical input for the pin controller")
        helpers.git(repo, "update-ref", "refs/remotes/origin/main", base)
        helpers.write(repo, TARGET, current)
        helpers.commit(repo, "Exact measured current browser file")
        assert helpers.git(repo, "diff", "--name-only", base, "HEAD").decode().splitlines() == [TARGET]
        stale = (
            f"- stale pin {LEDGER}:{LINE}: holds an earlier sha256 of {TARGET} "
            f"({digest(historical)[:12]}...), committed is {digest(current)[:12]}..."
        )
        note = (
            f"note: CLOSED_P5_EVIDENCE {LEDGER}:{LINE}: {TARGET} sha256={digest(historical)} "
            "verified against the published P5 product"
        )
        assert helpers.inspect_gate(original_cli, repo, base) == (1, [], [stale])
        assert helpers.inspect_gate(candidate_cli, repo, base) == (0, [note], [])
        assert read_object("HEAD", TARGET) == current and read_object("HEAD", LEDGER) == ledger
        print("PASS actual pre-gate distinguishes historical row from current source")

        helpers.git(repo, "switch", "-q", "-c", "live-base", base)
        live = "tests/unit/service/test_current_paper_runtime_pin.py"
        helpers.write(repo, live, (
            "from hashlib import sha256\n"
            "from pathlib import Path\n\n"
            f'PAPER_SOURCE = ("{TARGET}", "{digest(historical)}")\n\n'
            "def test_live_paper_file_identity() -> None:\n"
            "    path, required = PAPER_SOURCE\n"
            "    assert sha256(Path(path).read_bytes()).hexdigest() == required\n"
        ).encode())
        live_base = helpers.commit(repo, "Live file identity uses the old bytes while current")
        helpers.write(repo, TARGET, current)
        helpers.commit(repo, "Change live source without changing live consumer pin")
        code, notes, errors = helpers.inspect_gate(candidate_cli, repo, live_base)
        assert code == 1 and notes == [note]
        assert len(errors) == 2, errors
        assert any(f"stale pin in {live}:" in row for row in errors), errors
        assert any(f"stale pin {live}:4:" in row for row in errors), errors
        assert helpers.git(repo, "status", "--porcelain=v1") == b""
        print("PASS live current-file pin remains enforced")

    print("P5 HISTORICAL ROW 1612 CONTROLLER GREEN")


if __name__ == "__main__":
    main()
