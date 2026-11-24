"""Prepare the second separately authorized original DIAG; preserve completed loopback driver."""

from pathlib import Path

OUT = Path(__file__).parent
text = (OUT / "run_loopback_diag.py").read_text(encoding="utf-8")
text = text.replace('LABEL = "DIAG-P7-CORE-RUNNER-4C23-20261124"', 'LABEL = "DIAG-P7-CLAUDE-CONFORMANCE-4C23-20261124"')
text = text.replace('OLD = "98632d9da499b2ce39e69dac3a424396fcd31a38"', 'OLD = "e45dc55ee42bbe0cc7f895c64247dcbb7f705ce3"')
old_node = 'NODE = "tests/integration/brain/test_core_runner_loopback.py::test_kernel_runner_result_is_consumed_once_and_an_unsolicited_one_is_dropped"'
assert text.count(old_node) == 1
text = text.replace(old_node, 'SELECTORS = ("tests/unit/brain/test_fixture_conformance.py", "tests/unit/brain/test_prep_claude.py")')
old_overlap = '''file = NODE.split("::", 1)[0]
require(not any(file == path or file.startswith(path + "/") for path in root_scope), "overlaps actual running Root B17 scope")'''
new_overlap = '''require(not any(file == path or file.startswith(path + "/") for file in SELECTORS for path in root_scope), "overlaps actual running Root B17 scope")
previous_path = AREA / "DIAG-P7-CORE-RUNNER-4C23-20261124/result.json"
previous = json.loads(previous_path.read_bytes())
require(previous["exit"] == 0 and previous["worktree_removed"] is True and not r.present(Path(previous["frozen"])), "first owned diagnostic is not terminal/cleaned")'''
assert text.count(old_overlap) == 1
text = text.replace(old_overlap, new_overlap)
old_paths = '("src/trader_domain/brain_records.py", "src/trader_domain/brain_adminwire.py", "src/trader/agent/brain/runtime.py", "src/trader/agent/brain/accounts.py", "tests/unit/brain/test_admin.py", "tests/unit/service/test_app.py", "pyproject.toml")'
assert text.count(old_paths) == 1
text = text.replace(old_paths, '("src/trader_domain/market_models.py", "src/trader_domain/venues.py", "src/trader_safebox/gate/peers.py")')
text = text.replace("no changed/uncertain loopback closure input justifies a rerun", "no changed/uncertain corpus/prep closure input justifies a rerun")
text = text.replace('"node": NODE', '"selectors": list(SELECTORS)')
text = text.replace('"node_overlap": False', '"selected_file_overlap": False')
text = text.replace('"Old GREEN included this original test, but actual imported Core/model/admin/service closure changed; no current applicable loopback GREEN has been supplied. Test-file comment-only change is not the justification."', '"Actual later E45 GREEN covered these unchanged original files, but reachable market_models/venues/peers inputs changed. No current exact-source eligible GREEN covers these selected files. Required corpus provenance and fabricated prep metadata only; no vendor/account/credential/raw capture access."')
text = text.replace('["pytest", "--leg", "B", "--label", LABEL, "--", NODE]', '["pytest", "--leg", "B", "--label", LABEL, "--", *SELECTORS]')
assert "NODE" not in text
(OUT / "run_corpus_prep_diag.py").write_text(text, encoding="utf-8")
