"""One source-owned typed refusal classifier; no exception-message inference."""
from pathlib import Path

E=Path(__file__).parent
p=E/'query_source_methods.py.txt'
t=p.read_text(encoding='utf-8')
start=t.index('        except NativePaperPrimaryReadDeadlineError as failure:\n')
end=t.index('        except BaseException as failure:',start)
t=t[:start]+'''        except (NativePaperPrimaryReadDeadlineError, NativePaperPrimaryHorizonNotSentError, NativePaperPrimaryQueryPreQueueDeadlineError) as failure:
            self._primary_read_refusal(key, outcome, failure)
'''+t[end:]
at=t.index('    def _fault_primary_key(')
t=t[:at]+'''    def _primary_read_refusal(self, key: _PrimaryKey, outcome: _EconomicOutcome, failure: BaseException) -> None:
        if type(failure) is NativePaperPrimaryQueryPreQueueDeadlineError and self._primary_original_prequeue(failure):
            key.state, key.reason = "HELD", "HORIZON_NOT_SENT"
        elif key.state == "WRITING":
            self._fault_primary_key(key, outcome, failure)
        elif type(failure) is NativePaperPrimaryReadDeadlineError:
            self._stop_primary_reads(key.lifecycle, "READ_UNAVAILABLE")
            key.state, key.reason = "HELD", "READ_UNAVAILABLE"
        elif type(failure) is NativePaperPrimaryHorizonNotSentError:
            key.state, key.reason = "HELD", "HORIZON_NOT_SENT"
        else:
            self._fault_primary_key(key, outcome, failure)

'''+t[at:]
p.write_text(t,encoding='utf-8')
p=E/'query_store_methods.py.txt'
t=p.read_text(encoding='utf-8')
t=t.replace('# noqa: C901, PLR0912, PLR0915 --', '# noqa: C901, PLR0912, PLR0915, TRY301 --')
t=t.replace('# noqa: TRY301 --', '#')
p.write_text(t,encoding='utf-8')
print('cache Source typed-refusal helper and single original FULL marker boundary')
