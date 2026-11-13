from pathlib import Path
E=Path(__file__).parent
old=E.parents[1]/'source-remedy-clock-r12-v1'/'RUN_MYPY1.py'
# Reuse the original checked shadow/source-context mechanism; use only this exact source2 diagnostic.
old=E.parents[1]/'source-remedy-clock-r12-v1'/'RUN_MYPY1.py'
t=old.read_text(encoding='utf-8')
a=t.index('EXPECTED=');b=t.index('def sha',a)
t=t[:a]+'EXPECTED={"src/trader/risk/native_paper.py":"e1d4b83880246cdc164a7367dcf23a3260edca0ea5ef32ea50969dcfd2aaa8a4","src/trader/store/repos/paper.py":"f054275fe6af34852ca4567e5ca053bb5ce58dddefe475a9306de0117f577c9c"}'+'\n\n'+t[b:]
t=t.replace('"d146"','"Root R13 8e043873b2 / product395082f6"').replace('"3d19"','"product4234d7"').replace('Root and maintenance released after E2 Mypy3 terminal; no overlap','maintenance and recovery_source independently confirmed slot free for R13; no overlap; Ruff RED1 remains unqualified and preserved')
(E/'RUN_MYPY1.py').write_text(t,encoding='utf-8')
