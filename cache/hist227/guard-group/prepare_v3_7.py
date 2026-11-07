from pathlib import Path

base = Path(__file__).parent
s = (base / 'prepare_failed27_generated.py').read_text(encoding='utf-8')
s = s.replace("q = Path(__file__).parent / 'r27'", "q = Path(__file__).parent / 'r7'")
names = (
    'test_completed_occurrence_reaches_overlap_observer_when_later_handler_is_cancelled',
    'test_owner_change_during_handler_refuses_next_original_handler_and_retains_work',
    'test_overlapping_primitive_observer_preserves_duplicate_queue_occurrences',
    'test_new_occurrence_while_batch_runs_is_executed_once_without_replaying_old_ones',
    'test_cancelled_scheduler_waiter_does_not_cancel_or_retire_original_physical_work',
    'test_cancelled_physical_batch_retains_every_uncompleted_original_occurrence',
    'test_concurrent_group_and_primitive_never_pass_a_claimed_protect_with_lower_work',
)
selectors = tuple('tests/unit/execution/test_guard_group.py::' + name for name in names)
s = s.replace("selectors = ('tests/unit/execution/test_guard_group.py',)", 'selectors = ' + repr(selectors))
s = s.replace('P5-GUARD-GROUP-EB888-FAILED27-X86', 'P5-GUARD-GROUP-ECFC-REMEDY7-X86')
s = s.replace('REMEDY_SELECTORS,27', 'REMEDY_SELECTORS,7')
s = s.replace('assert selectors == REMEDY_SELECTORS and expected == 27', 'assert selectors == ' + repr(selectors) + ' and expected == 7')
s = s.replace('run_failed27_once.py', 'run_remedy7_once.py')
s = s.replace('Failed new27 fixture only; original affected9 not repeated. No native factory, ARM, full gate or phase acceptance.', 'R1/R2 new2 plus affected overlap/cancel5 only; no prior9/27 blanket replay, native factory, ARM, full gate or phase acceptance.')
compile(s, 'exact-remedy7-preparation', 'exec')
target = base / 'prepare_v3_7_generated.py'
target.write_text(s, encoding='utf-8')
exec(compile(s, str(target), 'exec'), {'__file__': str(target), '__name__': '__main__'})
