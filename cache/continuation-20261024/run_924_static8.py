from pathlib import Path
import hashlib,json,subprocess,sys
root=Path(r"C:/Users/NSDAA/CRYPTO");base=root/".cache/continuation-20261024"
archive=base/"linux-archives/L6-924-FOLLOWUP-SOURCE"
selectors=[
"tests/architecture/test_import_contracts_sb.py::test_each_door_breaks_exactly_the_safe_box_contracts_that_close_it[the risk engine seals]",
"tests/architecture/test_tripwires.py::test_every_text_open_and_decode_names_utf8",
"tests/unit/config/test_documented_names.py::test_every_namespace_rule_of_the_registry_is_a_row_of_gl_2_14[intel.]",
"tests/unit/config/test_documented_names.py::test_every_namespace_rule_of_the_registry_is_a_row_of_gl_2_14[trigger.]",
"tests/unit/vault/test_commands.py::test_generate_says_how_to_copy_the_key_and_not_to_save_it_with_a_redirect",
"tests/unit/vault/test_commands.py::test_public_says_on_stderr_how_to_copy_the_key_and_not_to_save_it_with_a_redirect",
"tests/unit/vault/test_commands.py::test_the_note_is_not_part_of_what_a_pipe_or_a_redirect_receives",
"tests/unit/config/test_documented_names.py::test_every_row_of_gl_2_14_is_a_namespace_rule_of_the_registry"]
assert not (archive/"static-repair-selection.json").exists()
(archive/"static-repair-selection.json").write_text(json.dumps({"source":"59e0dfe0ae1bb0bc02d0f6a7feab10701839d8ef","failed":6,"directly_affected_original_controls":2,"selectors":selectors,"no_other_passed_cohort_replay":True},indent=2)+"\n",encoding="utf-8")
raise SystemExit(subprocess.run([sys.executable,"-I",str(base/"run_pinned_linux.py"),str(archive),"L6-924-STATIC8",*selectors],cwd=root).returncode)