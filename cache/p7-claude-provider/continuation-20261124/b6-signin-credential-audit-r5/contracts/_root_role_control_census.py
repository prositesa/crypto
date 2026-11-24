def _root_role_control_census(
    case: str,
    declared: Mapping[str, frozenset[str]],
    record: dict[str, Any],
    *,
    target: str = ROUTER_DEFAULT_TARGET,
) -> tuple[list[str], list[str]]:
    """S3 census-program words of THIS process: recorded only unless a reviewed triple is
    enforced; only an unproven descriptor retirement refuses (Root R1)."""
    census_function, expired, unretired = _precondition_census_program()
    recorded: list[str] = []
    words: dict[str, Any] | None = None
    try:
        census = census_function("control", target)
    except unretired as error:
        raise PreconditionRefusedError(("FD_RETIREMENT",), "control before the fence") from error
    except expired:
        recorded.append("TIMER")
    except (OSError, ValueError, LookupError, TypeError, AttributeError):
        recorded.append("REFUSED")
    else:
        raw = _role_canonical(census)
        try:
            census = precondition_census_problems("control", raw)
        except PreconditionRefusedError as refused:
            recorded += list(refused.words)  # OUTPUT (SIZE included): recorded, never judged
        else:
            record.update(census_sha256=hashlib.sha256(raw).hexdigest(), census=census)
            words = census["words"]
    rest = {
        name: value for name, value in declared.items() if name not in _PRECONDITION_NATIVE_FIELDS
    }
    enforced, field_refusals = _precondition_judge("control", case, rest, words)
    return enforced, recorded + field_refusals
