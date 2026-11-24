def _root_role_case(
    module: _InstalledRoleControl, case: str, fence: _RootRoleFence, scope: _RootRoleScope
) -> dict[str, Any]:
    if case == "core-trade-portal":
        report = cast("dict[str, Any]", _trade_portal_control_module().run())
        fence.retire(scope, trade_portal=True)
        return report
    if case == "core-trade":
        report = cast("dict[str, Any]", _core_trade_control_module().run())
        fence.retire(scope, core_trade=True)
        return report
    if case == "cli-installed":
        report = module.run_cli_install()
        fence.retire(scope, cli=True)
        return report
    if case == BRAIN_COMPOSED_NATIVE_CASE:
        report = module.run_brain_composed_fixture()
        fence.retire(scope, brain_composed=True)
    elif case == BRAIN_CLI_APPROVED_NATIVE_CASE:
        report = module.run_brain_cli_approved_install()
        fence.retire(scope, brain_cli=True, brain_cli_approved=True)
    elif case == BRAIN_CLI_NATIVE_CASE:
        report = module.run_brain_cli_install()
        fence.retire(scope, brain_cli=True)
    elif case == RELEASE_NATIVE_CASE:
        report = module.run_native_release()
        fence.retire(scope, release=True)
    elif case == "sbox-installed-metadata":
        report = module.run_installed_role(metadata=True)
        fence.retire(scope, metadata=True)
    elif case == "sbox-installed-adv12":
        report = module.run_installed_role(adv12=True)
        fence.retire(scope)  # Original native ECHILD and fixed prefix absence.
    elif case == "sbox-installed-role":
        report = module.run_installed_role()
        fence.retire(scope)  # Original native ECHILD and fixed prefix absence.
    else:
        raise InfraError("native courier closed case refused")
    return report
