from pathlib import Path
import subprocess
repo=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-closure-01a20b61')
p=repo/'tests/unit/brain/test_admin.py'
s=p.read_text(encoding='utf-8')
start=s.index('@pytest.mark.parametrize("frontier", ["settings", "accounts"])\ndef test_actual_human_lookup_replay_aborts_at_first_decode_before_any_success_or_queued_read(')
end=s.index('\n\n@pytest.mark.parametrize("ending",',start)
old=s[start:end]
new=old.replace('at_first_decode_before_any_success_or_queued_read','at_first_native_row_before_any_success_or_queued_read',1)
new=new.replace('from trader_domain.brain_records import read_entry as native_read  # noqa: PLC0415 -- Delegates unchanged native decoder.','from trader_domain.brain_records import read_entry as native_read  # noqa: PLC0415 -- Settings keeps its actual durable decoder.',1)
new=new.replace('        decoded: list[int] = []','        observed: list[object] = []',1)
new=new.replace('            decoded.append(position)','            observed.append(entry)',1)
old_patch='''        monkeypatch.setattr(
            admin if frontier == "settings" else accounts, "read_entry", expires_after_actual_decode
        )'''
new_patch='''        if frontier == "settings":
            monkeypatch.setattr(admin, "read_entry", expires_after_actual_decode)
        else:
            actual_rows = accounts._aborting_rows

            def expires_after_actual_row[T](
                entries: Iterable[T], abort: Callable[[], None]
            ) -> Iterator[T]:
                for entry in actual_rows(entries, abort):
                    observed.append(entry)
                    clock.advance_ns(runtime.settings.frame_timeout_ms * 1000000)
                    yield entry

            monkeypatch.setattr(accounts, "_aborting_rows", expires_after_actual_row)'''
if new.count(old_patch)!=1: raise RuntimeError('Measured observer hunk changed')
new=new.replace(old_patch,new_patch,1).replace('        assert decoded == [0]\n        assert len(before) > len(decoded)','        assert observed == [journal.replay()[0]]\n        assert len(before) > len(observed)',1)
if new==old or 'decoded' in new: raise RuntimeError('Observer repair not complete')
s=s[:start]+new+s[end:]
s=s.replace('from collections.abc import Iterator','from collections.abc import Callable, Iterable, Iterator',1)
p.write_text(s,encoding='utf-8')
p=repo/'docs/HANDOFF.md';s=p.read_text(encoding='utf-8')
line='- **P6-JOURNAL-ADMIN-OBSERVER-REPAIR-20261124:** measured accounts frontier now expires after the first actual _aborting_rows yield while preserving its original before/after callbacks; settings still observes actual read_entry. Both cases require exactly the first native journal row, refusal, no queued/outbox/pending lookup, no completion and unchanged journal. Test name now says first_native_row; no case retired. Product7 bytes unchanged; first full RED3355/1 and original raw archives remain. Claim b9a6913b plus normal sync result recorded separately; static/focused/full changed-input qualification pending.\n\n'
p.write_text(s.replace('# HANDOFF: current work\n\n','# HANDOFF: current work\n\n'+line,1),encoding='utf-8')
python='C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe'
subprocess.run([python,'-m','ruff','check','--no-cache','tests/unit/brain/test_admin.py'],cwd=repo,check=True,encoding='utf-8')
subprocess.run([python,'-m','ruff','format','--check','--no-cache','tests/unit/brain/test_admin.py'],cwd=repo,check=True,encoding='utf-8')
subprocess.run([python,'-m','mypy','--strict','--cache-dir','C:/Users/NSDAA/CRYPTO/.cache/integration/p6-journal-read-01a20b61/mypy-admin-observer','tests/unit/brain/test_admin.py'],cwd=repo,check=True,encoding='utf-8')
subprocess.run(['C:/Python314/python.exe','-I','C:/Users/NSDAA/CRYPTO/_wf/codex-01a20b61/checked_commit.py','--repo',str(repo),'--message','test(p6): observe actual bounded account lookup row frontier','--push','HEAD:claude/p6-canary','docs/HANDOFF.md','tests/unit/brain/test_admin.py'],check=True,encoding='utf-8')
