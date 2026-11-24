def _role_courier_inputs(
    staging: Path, pack: Path, job: RouterJob, sealed: _PublicSource, captured: Mapping[str, bytes]
) -> dict[str, Any]:
    """The closed case's courier binding: the public release courier or the installed role's."""
    if job.root_control in _PUBLIC_NATIVE_CASES:
        return _release_prepare_courier(staging, pack, sealed, captured, case=job.root_control)
    return (
        _role_prepare_courier(staging, pack, _root_role_cache(), trade_portal=True)
        if job.root_control == "core-trade-portal"
        else _role_prepare_courier(staging, pack, _root_role_cache(), core_trade=True)
        if job.root_control == "core-trade"
        else _role_prepare_courier(staging, pack, _root_role_cache(), cli=True)
        if job.root_control == "cli-installed"
        else _role_prepare_courier(staging, pack, _root_role_cache(), metadata=True)
        if job.root_control == "sbox-installed-metadata"
        else _role_prepare_courier(staging, pack, _root_role_cache())
    )
