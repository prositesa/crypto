import pathlib

t = pathlib.Path("tests/unit/store/test_store_properties.py")
u = t.read_text(encoding="utf-8")
u = u.replace("from hypothesis import given\n", "from hypothesis import given, settings\n")
u = u.replace('''@given(transactions, st.sampled_from(list(SynchronousMode)))
def test_property_reader''', '''# Each example opens a Store with fsync (synchronous=FULL on core.db): capped at 40 examples so the
# unit suite stays quick; the cap is explicit and overrides the Hypothesis profile.
FILESYSTEM_EXAMPLES = 40


@settings(max_examples=FILESYSTEM_EXAMPLES)
@given(transactions, st.sampled_from(list(SynchronousMode)))
def test_property_reader''')
u = u.replace('''@given(st.lists(st.text(max_size=12), max_size=10))
def test_property_values''', '''@settings(max_examples=FILESYSTEM_EXAMPLES)
@given(st.lists(st.text(max_size=12), max_size=10))
def test_property_values''')
t.write_text(u, encoding="utf-8", newline="\n")
