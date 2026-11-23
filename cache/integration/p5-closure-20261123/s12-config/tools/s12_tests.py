import ast
from pathlib import Path

root=Path(__file__).resolve().parents[1]
retired={
'tests/unit/ctl/test_paper_config_wiring.py':{
'test_class_primitive_substitution_after_preparation_is_rejected_before_call',
'test_class_field_descriptor_injection_after_preparation_is_rejected_without_getter',
'test_actual_load_registration_rejects_fake_native_producer_or_lambda_validator',
'test_composition_identity_substitution_after_preparation_cannot_activate',
'test_postprepare_cutset_replacement_cannot_hide_actual_field_substitution',
'test_actual_transport_owner_dispatch_substitution_cannot_return_false_ready',
'test_actual_transport_owner_stable_storage_cannot_be_donated',
'test_actual_initial_owner_helper_substitution_never_executes_even_if_it_would_restore_identity',
'test_historical_duplicate_uses_held_helpers_without_source_or_clock_checks',
'test_actual_transport_graph_validate_shadow_never_executes_or_restores_itself',
'test_original_dispatch_metadata_cannot_be_replaced_during_actual_loader_completion',
'test_canonical_prepare_rejects_self_restoring_dispatch_core_before_invocation',
'test_postprepare_owner_core_checker_donor_cannot_execute_during_retirement',
'test_historical_control_uses_original_core_without_invoking_replaced_owner_checker',
'test_canonical_owner_class_field_substitution_is_rejected_before_any_getter',
'test_original_native_finalizer_bypasses_postprepare_setter_and_field_descriptors',
'test_actual_loader_return_cannot_donate_risk_factory_or_internal_helper',
'test_historical_risk_capture_close_duplicate_do_not_call_current_source_factories',
'test_actual_loader_return_risk_origin_enum_dispatch_cannot_donate_metadata',
'_donate_direct_validator_field','_donate_risk_factory_or_helper',
# Additional in-process DATA-tamper subjects of the same canceled fence family.
'test_actual_postprepare_risk_field_change_rejects_before_another_clock_read',
'test_actual_loader_return_ordering_record_mutation_rejects_before_factories',
'_mutate_actual_prepared_risk','_equal_decimal_with_extra_zero',
},
'tests/unit/ctl/test_paper_fee_wiring.py':{
'test_actual_private_fee_original_mutation_cannot_publish',
'test_held_fee_operations_ignore_no_class_or_classmethod_substitution',
'test_actual_retained_fee_model_refuses_premature_mixed_or_invalid_lifecycle',
'test_retained_model_keeps_every_other_actual_native_link_strict',
},
'tests/unit/risk/test_paper_config_source.py':{
'test_direct_risk_registration_rejects_fake_bound_native_producer_before_callback',
},
'tests/unit/ctl/test_native_risk_config_source.py':{
'test_foreign_genuine_source_association_cannot_be_read_as_this_owner',
'test_held_original_getter_refuses_instance_shadow_without_calling_donated_operation',
'test_non_native_raw_model_key_refuses_before_hash_or_equality_callbacks',
'test_original_binding_history_mutation_after_second_real_copy_cannot_escape_recheck',
'test_existing_native_storage_preflight_raises_without_invoking_a_changed_descriptor',
'test_same_pointer_actual_active_operand_mutation_refuses_without_publishing',
'_mutate_actual_selection',
},
'tests/unit/ctl/test_virtual_account_wiring.py':{
'test_native_bootstrap_new_fields_refuse_original_tampering_before_io',
'test_public_factory_has_only_original_inputs_not_donated_accounts_or_observations',
},
}
for name,names in retired.items():
    path=root/name;text=path.read_text(encoding='utf-8');t=ast.parse(text);lines=text.splitlines(keepends=True)
    found={n.name for n in t.body if isinstance(n,ast.FunctionDef)}
    assert names<=found,(name,names-found)
    edits=[]
    for n in t.body:
        if isinstance(n,ast.FunctionDef) and n.name in names:
            edits.append((min([n.lineno,*[d.lineno for d in n.decorator_list]]),n.end_lineno,''))
        if isinstance(n,ast.FunctionDef) and n.name=='test_original_native_finish_retires_actual_source_without_executing_replaced_method':
            new='''def test_native_finish_retires_actual_source_after_preparation_error(
    monkeypatch: pytest.MonkeyPatch, observed_bundles: list[Any],
) -> None:
    args, transport = _args()
    original_prepare = custody._prepare_config_activation
    class PreparationInterruptedError(Exception):
        pass
    failure = PreparationInterruptedError()
    prepared_owners = []
    def prepare(owner: Any) -> Any:
        original_prepare(owner)
        prepared_owners.append(owner)
        raise failure
    monkeypatch.setattr(custody, "_prepare_config_activation", prepare)
    with pytest.raises(PreparationInterruptedError) as caught:
        asyncio.run(native.build_virtual_account_runtime(**args))
    assert caught.value is failure
    assert prepared_owners
    assert not transport.closed
    repository = observed_bundles[0].repository
    assert repository.virtual_account(RiskBook.PAPER).capture() is not None
    owner = repository.paper_configuration(RiskBook.PAPER)
    assert owner is not None and owner._load is not None
    producer = owner._load.producer
    assert producer.alive is False
    assert producer.stage == "ENDED"
    assert owner.capture().activation is None
    assert owner._attempt_token is None
    assert owner._prepared is None
'''
            edits.append((n.lineno,n.end_lineno,new))
    for start,end,new in sorted(edits,reverse=True):lines[start-1:end]=[new.rstrip()+'\n' if new else '']
    text=''.join(lines)
    if name.endswith('test_native_risk_config_source.py'):
        # The read preserves the actual winner and returns the same configured facts when
        # only unrelated Root data moved. A real sticky close still makes them unavailable.
        text=text.replace('''    assert selected is None
    assert len(winners) == 1''','''    if winner == "sticky-close":
        assert selected is None
    else:
        assert selected is not None
        _assert_detached(selected, original)
    assert len(winners) == 1''')
    ast.parse(text);path.write_text(text,encoding='utf-8',newline='\n')
    print(name,'retired',len(names),'functions')
