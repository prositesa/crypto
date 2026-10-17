import pathlib


def edit(path: str, pairs: list[tuple[str, str]]) -> None:
    p = pathlib.Path(path)
    s = p.read_text(encoding="utf-8")
    for old, new in pairs:
        assert old in s, (path, old[:60])
        s = s.replace(old, new, 1)
    p.write_text(s, encoding="utf-8", newline="\n")


# --- test_properties.py: the Phase 2 keys need a typing decision ---------------------------------
edit(
    "tests/unit/config/test_properties.py",
    [
        (
            '''    "runtime.harness.wsl_memory_gib",
)
_STR_KEYS''',
            '''    "runtime.harness.wsl_memory_gib",
    "exec.recv_window_ms",  # BX-CFG-02, BX-TIME-01 (milliseconds)
    "time.offset_alarm_ms",  # BX-CFG-03 (milliseconds)
    "time.resync_interval_s",  # BX-CFG-03 (seconds)
)
_FLOAT_KEYS: Final = (  # ratios are floats, never money (GL 0.5); BX-CFG-14
    "rate.ip_weight_fraction",
    "rate.order_fraction",
)
_STR_KEYS''',
        ),
        (
            '''        **dict.fromkeys(_INT_KEYS, int),
        **dict.fromkeys(_STR_KEYS, str),''',
            '''        **dict.fromkeys(_INT_KEYS, int),
        **dict.fromkeys(_FLOAT_KEYS, float),
        **dict.fromkeys(_STR_KEYS, str),''',
        ),
    ],
)

# --- test_registry.py: the registry is STEP_1B_KEYS plus the later phases' keys ------------------
edit(
    "tests/unit/config/test_registry.py",
    [
        (
            "from trader.config.keys import STEP_1B_KEYS, default_registry",
            "from trader.config.keys import PHASE_2_KEYS, REGISTERED_KEYS, STEP_1B_KEYS, default_registry",
        ),
        (
            '''    names = [key.name for key in STEP_1B_KEYS]
    assert len(names) == len(set(names))
    assert len(registry.keys) == len(names)''',
            '''    names = [key.name for key in REGISTERED_KEYS]
    assert len(names) == len(set(names))
    assert len(registry.keys) == len(names)
    assert REGISTERED_KEYS == (*STEP_1B_KEYS, *PHASE_2_KEYS)''',
        ),
        (
            '''        "exec.recv_window_ms",  # a later phase owns it
''',
            '''        "exec.recv_window_millis",  # a typo of a real key
''',
        ),
    ],
)

# --- test_static_rules.py: the ratio keys ----------------------------------------------------------
edit(
    "tests/unit/config/test_static_rules.py",
    [
        (
            '''    floaty = [key.name for key in default_registry().keys if "float" in str(key.annotation).lower()]
    assert floaty == ["sec.gov.max_loosen_step_fraction"]  # "fractions are fractions" (GL 0.5)''',
            '''    floaty = [key.name for key in default_registry().keys if "float" in str(key.annotation).lower()]
    # GL 0.5: "ratios, probabilities and scores are floats"; every one of these is a fraction.
    assert floaty == [
        "sec.gov.max_loosen_step_fraction",
        "rate.ip_weight_fraction",  # BX-CFG-14, Phase 2
        "rate.order_fraction",  # BX-CFG-14, Phase 2
    ]
    assert all(name.endswith("_fraction") for name in floaty)''',
        ),
    ],
)

# --- test_export_and_scan.py: a float default is compared as a float ---------------------------
edit(
    "tests/unit/config/test_export_and_scan.py",
    [
        (
            '''        elif isinstance(actual, bool | int):
            assert value == actual, name
            assert type(value) is type(actual), name
        else:''',
            '''        elif isinstance(actual, bool | int | float):
            assert value == actual, name
            assert type(value) is type(actual), name
        else:''',
        ),
    ],
)

# --- test_defaults.py: typed-in defaults of the Phase 2 keys ---------------------------------------
edit(
    "tests/unit/config/test_defaults.py",
    [
        (
            '''@pytest.mark.parametrize("name", sorted(USER_DECISION_DEFAULTS))
def test_default_equals_the_user_decision(''',
            '''# The exchange read path (Phase 2): typed in from the documents, not read back from keys.py.
EXCHANGE_READ_DEFAULTS: Mapping[str, object] = {
    "exec.recv_window_ms": 5000,  # EXECUTION section 13, BX-CFG-02
    "rate.ip_weight_fraction": 0.5,  # EXECUTION section 13, BX-CFG-14
    "rate.order_fraction": 0.5,  # EXECUTION section 13, BX-CFG-14
    "time.offset_alarm_ms": 300,  # BX-CFG-03
    "time.resync_interval_s": 300,  # BX-CFG-03
}


@pytest.mark.parametrize("name", sorted(EXCHANGE_READ_DEFAULTS))
def test_exchange_read_defaults_equal_the_documents(settings: Settings, name: str) -> None:
    assert settings.values[name] == EXCHANGE_READ_DEFAULTS[name]
    assert type(settings.values[name]) is type(EXCHANGE_READ_DEFAULTS[name])
    assert settings.versions[name] == 0


@pytest.mark.parametrize("name", sorted(USER_DECISION_DEFAULTS))
def test_default_equals_the_user_decision(''',
        ),
        (
            '''    covered = set(USER_DECISION_DEFAULTS) | set(SECURITY_TABLE_DEFAULTS)
''',
            '''    covered = set(USER_DECISION_DEFAULTS) | set(SECURITY_TABLE_DEFAULTS)
    covered |= set(EXCHANGE_READ_DEFAULTS)
''',
        ),
    ],
)

# --- test_deferred_keys.py: GL 4.1, a key is registered or deferred, never both -----------------
edit(
    "tests/unit/config/test_deferred_keys.py",
    [
        (
            '''@pytest.mark.parametrize("row", DEFERRED_KEYS, ids=lambda row: row.name)
def test_every_row_sits_in_a_class_h_namespace_no_ai_can_reach(row: DeferredKey) -> None:''',
            '''def test_no_key_is_both_registered_and_deferred() -> None:
    """GL 4.1: one definition. The phase that registers a key removes its row in the same change
    (review finding F9: Phase 2 registered three keys and left no copy of their defaults here)."""
    registered = {key.name for key in default_registry().keys}
    both = sorted(row.name for row in DEFERRED_KEYS if row.name in registered)
    assert both == []


@pytest.mark.parametrize(
    "name",
    [
        "exec.recv_window_ms",
        "rate.ip_weight_fraction",
        "rate.order_fraction",
        "time.offset_alarm_ms",
        "time.resync_interval_s",
    ],
)
def test_the_phase_2_keys_are_registered_and_have_left_the_table(name: str) -> None:
    assert name in {key.name for key in default_registry().keys}
    assert name not in by_name()


@pytest.mark.parametrize("row", DEFERRED_KEYS, ids=lambda row: row.name)
def test_every_row_sits_in_a_class_h_namespace_no_ai_can_reach(row: DeferredKey) -> None:''',
        ),
    ],
)
