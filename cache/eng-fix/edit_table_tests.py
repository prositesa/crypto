from pathlib import Path

path = Path("tests/unit/boundary/test_scope_rule.py")
text = path.read_text(encoding="utf-8")

old_import = "    RESTRICTED_GRANT_RULES,\n    Grant,\n"
new_import = (
    "    BULK_VERBS,\n"
    "    BULK_WORDS,\n"
    "    NOUN_FIRST_VERBS,\n"
    "    NOUN_FIRST_WINDOW,\n"
    "    RESTRICTED_GRANT_RULES,\n"
    "    SETTING_PHRASES,\n"
    "    SETTING_VERBS,\n"
    "    TRADE_NOUN_WINDOW,\n"
    "    TRADE_NOUNS,\n"
    "    TRADE_VERBS,\n"
    "    Grant,\n"
)
assert old_import in text
text = text.replace(old_import, new_import, 1)

anchor = "# --- SCOPE-STREAM (Phase 3): the private side of the exchange cannot even be named -----------"
assert anchor in text

section = r'''# --- SCOPE-TRADE (review of 2026-10-10): the tables, member by member ---------------------------
# Every verb, noun and phrase of the tables must be able to fail on its own: a member that is
# dropped from a table (or a rule that stops reading one) turns one of these cases red.


def _flagged_as_trade(source: str) -> bool:
    return "SCOPE-TRADE" in rules_of(scan_text(scan_scope_law, source))


def test_the_trade_tables_are_the_pinned_ones() -> None:
    assert sorted(TRADE_VERBS) == sorted(
        [
            "place", "submit", "send", "create", "new", "cancel", "replace", "amend", "modify",
            "close", "open", "flatten", "liquidate", "enter", "exit", "post", "put", "execute",
        ]
    )  # fmt: skip
    assert sorted(TRADE_NOUNS) == sorted(
        ["order", "orders", "position", "positions", "trade", "trades", "intent"]
    )
    assert sorted(NOUN_FIRST_VERBS) == sorted(
        [
            "place", "submit", "send", "create", "new", "cancel", "replace", "amend", "modify",
            "flatten", "liquidate",
        ]
    )  # fmt: skip
    assert sorted(BULK_VERBS) == ["amend", "cancel", "close", "flatten", "liquidate"]
    assert sorted(BULK_WORDS) == ["all", "everything"]
    assert sorted(SETTING_VERBS) == sorted(
        ["set", "change", "adjust", "modify", "update", "switch", "toggle", "enable", "disable"]
    )
    assert sorted(SETTING_PHRASES) == sorted(
        [
            ("leverage",), ("margin", "type"), ("margin", "mode"), ("position", "mode"),
            ("position", "side"), ("multi", "assets"),
        ]
    )  # fmt: skip
    assert (TRADE_NOUN_WINDOW, NOUN_FIRST_WINDOW) == (4, 2)


@pytest.mark.parametrize("noun", sorted(TRADE_NOUNS))
@pytest.mark.parametrize("verb", sorted(TRADE_VERBS))
def test_every_trade_verb_with_every_trade_noun_is_a_trade_name(verb: str, noun: str) -> None:
    assert _flagged_as_trade(f"def {verb}_{noun}(): ...\n")
    assert _flagged_as_trade(f"def {verb}_the_big_{noun}(): ...\n")


@pytest.mark.parametrize("noun", sorted(TRADE_NOUNS))
@pytest.mark.parametrize("verb", sorted(NOUN_FIRST_VERBS))
def test_every_trade_noun_followed_by_a_write_verb_is_a_trade_name(verb: str, noun: str) -> None:
    assert _flagged_as_trade(f"def {noun}_{verb}(): ...\n")
    assert _flagged_as_trade(f"def {noun}_limit_{verb}(): ...\n")


@pytest.mark.parametrize("word", sorted(BULK_WORDS))
@pytest.mark.parametrize("verb", sorted(BULK_VERBS))
def test_every_bulk_verb_with_every_bulk_word_is_a_trade_name(verb: str, word: str) -> None:
    assert _flagged_as_trade(f"def {verb}_{word}(): ...\n")
    assert _flagged_as_trade(f"client.{verb}_{word}()\n")


@pytest.mark.parametrize("phrase", SETTING_PHRASES, ids="_".join)
@pytest.mark.parametrize("verb", sorted(SETTING_VERBS))
def test_every_setting_verb_with_every_setting_phrase_is_a_trade_name(
    verb: str, phrase: tuple[str, ...]
) -> None:
    name = "_".join(phrase)
    assert _flagged_as_trade(f"def {verb}_{name}(): ...\n")
    assert _flagged_as_trade(f"def {verb}_the_{name}(): ...\n")  # one filler word is allowed


def test_the_windows_end_where_they_are_documented_to_end() -> None:
    """Four words after the verb still count; five do not (a verb is no verb far from its noun)."""
    near = "_".join(["send", *["x"] * (TRADE_NOUN_WINDOW - 1), "order"])
    far = "_".join(["send", *["x"] * TRADE_NOUN_WINDOW, "order"])
    assert _flagged_as_trade(f"def {near}(): ...\n")
    assert not _flagged_as_trade(f"def {far}(): ...\n")
    near_first = "_".join(["order", *["x"] * (NOUN_FIRST_WINDOW - 1), "place"])
    far_first = "_".join(["order", *["x"] * NOUN_FIRST_WINDOW, "place"])
    assert _flagged_as_trade(f"def {near_first}(): ...\n")
    assert not _flagged_as_trade(f"def {far_first}(): ...\n")


@pytest.mark.parametrize("verb", ["open", "close", "enter", "exit"])
def test_open_close_enter_and_exit_after_a_noun_describe_state_and_stay_clean(verb: str) -> None:
    """``position_open``, ``trade_closed_at``: a READ of state; ``close_position`` is still found."""
    assert not _flagged_as_trade(f"def position_{verb}(): ...\ndef order_{verb}_time(): ...\n")
    assert _flagged_as_trade(f"def {verb}_position(): ...\n")


@pytest.mark.parametrize("verb", ["cancel", "close"])
def test_a_plain_cancel_or_close_is_not_a_bulk_write_until_it_names_everything(verb: str) -> None:
    assert not _flagged_as_trade(f"def {verb}_tasks(): ...\ndef {verb}_watchdog(): ...\n")
    assert not _flagged_as_trade(f"def {verb}(): ...\ndef {verb}_one(): ...\n")
    assert _flagged_as_trade(f"def {verb}_all_tasks(): ...\n") is (verb in BULK_VERBS)


'''
text = text.replace(anchor, section + anchor)
path.write_text(text, encoding="utf-8")
print("ok")
