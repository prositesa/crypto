def _root_role_inner_retire(
    fence: _RootRoleFence | None,
    lock: RouterLock | None,
    scope: _RootRoleScope,
    run: str,
) -> None:
    failure: OSError | InfraError | None = None
    if fence is not None:
        try:
            fence.close()
        except OSError as error:
            failure = error
    if lock is not None:
        try:
            _root_role_release(lock, run)
        except (OSError, InfraError) as error:
            failure = failure or error
    try:
        scope.close()
    except (OSError, InfraError) as error:
        failure = failure or error
    try:
        os.close(3)
    except OSError as error:
        failure = failure or error
    if failure is not None:
        raise InfraError("installed-role final retirement is unconfirmed") from failure
