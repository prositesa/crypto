from pathlib import Path
import ast, hashlib, json, subprocess
root=Path('C:/Users/NSDAA/CRYPTO'); repo=root/'.claude/worktrees/wf_9d669769-6a3-9'; e=root/'.cache/p6-full-closure/parallel-closure-20261030/review-repair-claims'
scope=repo/'tests/architecture/rules/scope_sb.py'; before=scope.read_text(encoding='utf-8'); assert 'PINNED_SB_CONSENT_STREAM' not in before
addition='''

PINNED_SB_CONSENT_STREAM: tuple[tuple[str, str, str], ...] = (
    ("src/trader_safebox/ledger.py", "SCOPE-STREAM", "literal 'DELETE'"),
)
"""SI7 local SQLite mutation vocabulary; no exchange operation."""


def pinned_safe_box_consent_stream_grants(
    table: tuple[Grant, ...] | None = None,
) -> tuple[Grant, ...]:
    """Only the identity-owned SI7 local SQL row may exempt its exact finding."""
    rows = SB_GRANTS if table is None else table
    return tuple(
        grant
        for grant in rows
        if any(grant is owned for owned in SB_GRANTS)
        and (grant.path, grant.rule, grant.detail) in PINNED_SB_CONSENT_STREAM
    )
'''
scope.write_text(before+addition,encoding='utf-8',newline='\n')
test=repo/'tests/architecture/test_tripwires.py'; old=test.read_text(encoding='utf-8'); text=old
text=text.replace('    PINNED_SB_GATE_STREAM,\n','    PINNED_SB_CONSENT_STREAM,\n    PINNED_SB_GATE_STREAM,\n',1)
text=text.replace('    pinned_safe_box_gate_stream_grants,\n','    pinned_safe_box_consent_stream_grants,\n    pinned_safe_box_gate_stream_grants,\n',1)
text=text.replace('    _assert_si5_gate_stream_occurrences(stream)\n','    _assert_si5_gate_stream_occurrences(stream)\n    _assert_si7_local_sql_context((SRC_ROOT / "trader_safebox/ledger.py").read_text(encoding="utf-8"))\n',1)
text=text.replace('        + pinned_safe_box_gate_stream_grants()\n','        + pinned_safe_box_gate_stream_grants()\n        + pinned_safe_box_consent_stream_grants()\n',1)
needle='    safe_box = pinned_safe_box_signing_stream_grants() + pinned_safe_box_gate_stream_grants()\n'; assert text.count(needle)==1
text=text.replace(needle,'    safe_box = (\n        pinned_safe_box_signing_stream_grants()\n        + pinned_safe_box_gate_stream_grants()\n        + pinned_safe_box_consent_stream_grants()\n    )\n',1)
text+='''


def _assert_si7_local_sql_context(source: str) -> None:
    tree = ast.parse(source)
    literals = [n for n in ast.walk(tree) if isinstance(n, ast.Constant) and n.value == "DELETE"]
    assert len(literals) == 1
    owner = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "LedgerTransaction")
    method = next(n for n in owner.body if isinstance(n, ast.FunctionDef) and n.name == "change")
    expected = ast.dump(
        ast.parse('words[0].upper() not in {"CREATE", "INSERT", "UPDATE", "DELETE"}', mode="eval").body
    )
    comparisons = [
        n for n in ast.walk(method) if isinstance(n, ast.Compare) and ast.dump(n) == expected
    ]
    assert len(comparisons) == 1
    assert any(n is literals[0] for n in ast.walk(comparisons[0]))


def test_si7_local_sql_row_is_identity_owned_and_confined_to_its_validator() -> None:
    owned = pinned_safe_box_consent_stream_grants()
    assert len(owned) == 1
    row = owned[0]
    assert (row.path, row.rule, row.detail) == PINNED_SB_CONSENT_STREAM[0]
    copied = Grant(row.path, row.rule, row.detail, row.document, row.reason)
    assert copied == row
    assert copied is not row
    assert pinned_safe_box_consent_stream_grants((copied,)) == ()
    assert pinned_safe_box_consent_stream_grants((row,)) == (row,)
    _assert_si7_local_sql_context((SRC_ROOT / row.path.removeprefix("src/")).read_text(encoding="utf-8"))


@pytest.mark.parametrize("fault", ["extra", "other_context", "reversed_guard", "moved_method"])
def test_si7_local_sql_row_cannot_hide_another_delete_context(fault: str) -> None:
    source = (SRC_ROOT / "trader_safebox/ledger.py").read_text(encoding="utf-8")
    expression = 'words[0].upper() not in {"CREATE", "INSERT", "UPDATE", "DELETE"}'
    assert expression in source
    if fault == "extra":
        changed = source + '\\n_extra = "DELETE"\\n'
    elif fault == "other_context":
        changed = source.replace('"UPDATE", "DELETE"', '"UPDATE", "SELECT"') + '\\n_extra = "DELETE"\\n'
    elif fault == "reversed_guard":
        changed = source.replace(expression, expression.replace("not in", "in"))
    else:
        changed = source.replace("def change(", "def other(")
    assert changed != source
    with pytest.raises((AssertionError, StopIteration)):
        _assert_si7_local_sql_context(changed)
'''
oldnodes={n.name:ast.dump(n) for n in ast.parse(old).body if isinstance(n,ast.FunctionDef)}
newnodes={n.name:ast.dump(n) for n in ast.parse(text).body if isinstance(n,ast.FunctionDef)}
assert {k for k in oldnodes if oldnodes[k]!=newnodes[k]}=={'test_src_never_names_the_private_side_of_the_exchange_and_no_grant_could_hide_it','test_no_table_but_the_pinned_kraken_rows_holds_a_stream_grant'}
test.write_text(text,encoding='utf-8',newline='\n')
checks=[]
for args in (('check','--no-cache'),('format','--check')):
 d=subprocess.run([str(root/'.venv/Scripts/python.exe'),'-m','ruff',*args,str(scope),str(test)],cwd=repo,capture_output=True,text=True,encoding='utf-8'); checks.append({'args':args,'exit':d.returncode,'stdout':d.stdout,'stderr':d.stderr}); (e/'sql-companion-static.json').write_text(json.dumps(checks,indent=2)+'\n',encoding='utf-8',newline='\n')
 if d.returncode:
  print(d.stdout,d.stderr); raise SystemExit(d.returncode)
h=repo/'docs/HANDOFF.md'; lines=h.read_text(encoding='utf-8').splitlines(); note=' Actual37c architecture7PASS1FAIL/raw7103cccf: failed global raw-stream guard omitted new SI7 identity-owned SQL row; priorfailedscope and MF/encoding/PIN checks nowPASS, no functional cohorts launched. Added dedicated one-row identity selector and exact local SQL AST/occurrence guard, plus clone refusal and4 adversarial context mutations; existing gate/signing grants unchanged. All other old test functions exact excepttwo corresponding raw-stream guard call sites. No product source/permissions changed, no lexer evasion. NextONLYfailedglobalguard+affected raw-stream/identity5 controls then first previously uncollected image/control/charter cohorts; preserve all actualRED.'
for prefix in ('- **P6 integrated startup CURRENT CLAIM','| P6 parallel SI7 charter persistence and authenticated acts |'):
 i=next(i for i,l in enumerate(lines) if l.startswith(prefix)); lines[i]=lines[i].rstrip(' |')+' '+note+(' |' if prefix.startswith('|') else '')
i=next(i for i,l in enumerate(lines) if l.startswith('- 2026-10-30:')); lines[i]='- 2026-10-30: نجح تسجيل SQL والفحوص المحيطة به؛ بقي حارس المنع العام يحتاج معرفة صف SI7 المحدد. أضيف تحقق هوية وموضع للكلمة مع أربع محاولات تحوير تكشف التوسع. الفحوص التشغيلية الأولى لم تبدأ بعد، وإصلاحات المراجعة مستمرة.'
h.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
(e/'sql-companion-proof.json').write_text(json.dumps({'previous_actual_failure':'7103cccff8e86acc898a2b94109f9bb52a5c9bb488bbd8c5071ee0fa7721e894','only_two_old_test_functions_changed':True,'new_exact_identity_selector':True,'new_context_controls_AST_cases':5,'production_unchanged':True,'native_status':'UNRUN'},indent=2)+'\n',encoding='utf-8',newline='\n')
for a in (['git','add','tests/architecture/rules/scope_sb.py','tests/architecture/test_tripwires.py','docs/HANDOFF.md'],['git','commit','-m','fix(p6): confine the SQL vocabulary exception in raw stream guards'],['git','push','origin','claude/p6-attestd-runkinds']): subprocess.run(a,cwd=repo,check=True)
