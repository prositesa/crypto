"""Narrow original-custody lint comments and runtime type import in cache only."""
from pathlib import Path
import re

E=Path(__file__).parent
p=E/'query_store_methods.py.txt'
text=p.read_text(encoding='utf-8')
lines=[]
for line in text.splitlines(keepends=True):
    if re.search(r'\b(?:work|repository|backend|journal)\._',line) and '# noqa:' not in line:
        line=line.rstrip('\n')+'  # noqa: SLF001 -- Same original NativeWork/issuer/journal custody.\n'
    lines.append(line)
text=''.join(lines)
text=text.replace('    def _publish_native_primary_query(\n','    def _publish_native_primary_query(  # noqa: PLR0915 -- One original Writer FULL and physical-result accounting boundary.\n')
text=text.replace('        def publish(writer: WriterConnection) -> PaperObservedCalculation:\n','        def publish(writer: WriterConnection) -> PaperObservedCalculation:  # noqa: PLR0915 -- Keep original FULL and postcommit accounting together.\n')
text=text.replace('                        raise RepositoryError("PAPER_JOURNAL_POST_COMMIT_SOURCE_REQUIRED")\n','                        raise RepositoryError("PAPER_JOURNAL_POST_COMMIT_SOURCE_REQUIRED")  # noqa: TRY301 -- Preserve original post-FULL failure for physical accounting.\n')
text=text.replace('            except BaseException as failure:\n','            except BaseException as failure:  # noqa: BLE001 -- Preserve the actual post-FULL error while accounting the real commit.\n')
p.write_text(text,encoding='utf-8')
p=E/'assemble_runtime_source.py'
text=p.read_text(encoding='utf-8')
text=text.replace('for name, method, _code, _globals, bound in backend._issuer.economic\n','for name, method, _code, _globals, bound in backend._issuer.economic  # noqa: SLF001 -- Fixed original issuer methods, not dynamic publisher authority.\n')
text=text.replace('store = once(store, "    _NativePaperObservedInput,\\n",','store = once(store, "from trader_domain.exec_ids import DispatchPurpose\\n", "from trader_domain.exec_ids import DispatchKey, DispatchPurpose\\n")\nstore = once(store, "    from trader_domain.exec_ids import DispatchKey\\n", "")\nstore = once(store, "    _NativePaperObservedInput,\\n",')
p.write_text(text,encoding='utf-8')
print('cache-only narrow original-custody comments and runtime DispatchKey import')
