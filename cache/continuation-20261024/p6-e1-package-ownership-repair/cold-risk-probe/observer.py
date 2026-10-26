"""Diagnostic-only passthrough at the original synchronous Stage A callsite.

This file is a cache observer, never product source or a gate oracle. No result,
clock, policy, mapping, typed record or exception is repaired/replaced here.
"""
from __future__ import annotations

import hashlib
import inspect
import json
import os
import time
import traceback
from pathlib import Path


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def install(output, plan):
    # risk_support has already imported the actual public wiring in the same order
    # as the original cold command, before this observer is loaded.
    from trader.admin.ctl import market_source
    from trader.risk.inputs import NativeStageA, OwnedInstruments

    target = Path('/work/src/trader/admin/ctl/market_source.py')
    assert Path(market_source.__file__).resolve() == target
    assert digest(target) == plan['source_files']['src/trader/admin/ctl/market_source.py']
    original = market_source.collect_native_stage_a
    original_method = market_source.BinanceMarketSource.collect_stage_a
    private_original = market_source._collect_native_stage_a
    signature = inspect.signature(original)
    parameters = list(signature.parameters.values())
    assert [p.name for p in parameters] == ['source', 'intent']
    assert all(p.kind is inspect.Parameter.POSITIONAL_OR_KEYWORD for p in parameters)
    assert all(p.default is inspect.Parameter.empty for p in parameters)
    assert not inspect.iscoroutinefunction(original)
    assert original.__globals__ is original_method.__globals__ is vars(market_source)
    assert original.__code__.co_firstlineno == plan['original_function_first_line']
    assert original_method.__globals__['collect_native_stage_a'] is original
    path = Path(output) / 'hook.jsonl'
    # Exclusive evidence path; no run can silently reuse an earlier hook log.
    path.open('x', encoding='utf-8').close()
    calls = 0
    logging_errors = []

    def emit(value):
        try:
            with path.open('a', encoding='utf-8') as handle:
                handle.write(json.dumps(value, sort_keys=True) + '\n')
                handle.flush()
        except BaseException as error:
            # Logging must not change the original producer's result/exception.
            logging_errors.append(type(error).__name__)

    def key(value):
        return {'segment': value.segment.value, 'symbol': value.symbol}

    def public_intent(intent):
        return {
            'key': key(intent.instrument_key), 'book': intent.book.value,
            'timeframe': intent.timeframe, 'reference_symbol': intent.reference_symbol,
            'created_utc_ns': intent.created_utc_ns,
        }

    def public_spec(source, intent):
        # A fresh *observation* of the actual owned source after the original call;
        # never donated to the engine and never claimed to be the packet's read.
        spec = OwnedInstruments(source._bundle.repository.market_source()).instrument(
            intent.instrument_key
        )
        result = {'present': spec is not None, 'kind': type(spec).__name__}
        if spec is not None:
            for name in ('symbol', 'as_of_utc_ns'):
                result[name] = getattr(spec, name)
            for name in ('venue', 'family'):
                value = getattr(spec, name, None)
                result[name] = getattr(value, 'value', None)
        return result

    def exception_data(error):
        text = str(error)
        encoded = text.encode('utf-8')
        # The isolated command has only synthetic/captured public inputs and no
        # credential files. Still do not serialize frame locals or object reprs.
        return {
            'class': type(error).__name__, 'module': type(error).__module__,
            'reason': text[:8192], 'reason_truncated': len(text) > 8192,
            'reason_utf8_bytes': len(encoded), 'reason_sha256': hashlib.sha256(encoded).hexdigest(),
            'exception_object_id': id(error),
            'frames': [
                {'file': row.filename, 'line': row.lineno, 'function': row.name}
                for row in traceback.extract_tb(error.__traceback__, limit=64)
            ],
        }

    def observer(source, intent):
        nonlocal calls
        calls += 1
        ordinal = calls
        try:
            entered = {'wall_utc_ns': time.time_ns(), 'monotonic_ns': time.monotonic_ns()}
            emit({'event': 'enter', 'ordinal': ordinal, 'original_call_count': 0,
                  'clock_observation': entered, 'source_object_id': id(source),
                  'intent_object_id': id(intent), 'intent': public_intent(intent)})
        except BaseException as observation_error:
            logging_errors.append(type(observation_error).__name__)
        try:
            packet = original(source, intent)
        except BaseException as error:
            try:
                row = {'event': 'original_exception', 'ordinal': ordinal,
                       'original_call_count': 1, 'exception': exception_data(error),
                       'exit_wall_utc_ns': time.time_ns(), 'exit_monotonic_ns': time.monotonic_ns()}
                try:
                    row['owned_spec_after_call'] = public_spec(source, intent)
                except BaseException as observation_error:
                    row['spec_observation_error_class'] = type(observation_error).__name__
                emit(row)
            except BaseException as observation_error:
                logging_errors.append(type(observation_error).__name__)
            # SAME exception, with no replacement, normalization or return default.
            raise
        else:
            try:
                row = {
                    'event': 'original_return', 'ordinal': ordinal, 'original_call_count': 1,
                    'return_object_id': id(packet), 'return_kind': type(packet).__name__,
                    'exact_native_packet': type(packet) is NativeStageA,
                    'now_utc_ns': packet.now_utc_ns,
                    'series_count': len(packet.series), 'decision_bars_count': len(packet.decision_bars),
                    'mappings': [
                        {'venue': m.venue.value, 'symbol': m.symbol, 'match': m.match.value,
                         'coin': m.coin, 'multiplier': str(m.multiplier),
                         'reference_symbol': m.reference_symbol, 'as_of_ms': m.as_of_ms,
                         'age_at_packet_ns': packet.now_utc_ns - m.as_of_ms * 1000000}
                        for m in packet.mappings
                    ],
                    'instrument_references': [
                        {'instrument': key(a), 'reference': key(b)}
                        for a, b in packet.instrument_references
                    ],
                    'exit_wall_utc_ns': time.time_ns(), 'exit_monotonic_ns': time.monotonic_ns(),
                }
                try:
                    row['owned_spec_after_call'] = public_spec(source, intent)
                except BaseException as observation_error:
                    row['spec_observation_error_class'] = type(observation_error).__name__
                emit(row)
            except BaseException as observation_error:
                logging_errors.append(type(observation_error).__name__)
            # Original packet identity is preserved; no model_copy or new DTO.
            return packet

    emit({'event': 'install', 'hook_origin': str(Path(__file__)),
          'hook_sha256': digest(__file__), 'target_module': market_source.__name__,
          'target_origin': str(target), 'target_source_sha256': digest(target),
          'original_module': original.__module__, 'original_name': original.__qualname__,
          'signature': str(signature), 'synchronous': True,
          'original_first_line': original.__code__.co_firstlineno,
          'actual_callsite_method_first_line': original_method.__code__.co_firstlineno,
          'actual_callsite_globals_identical': True, 'uid': os.geteuid(), 'gid': os.getegid()})
    # Exactly one global callsite alias is temporarily replaced. Original class,
    # public method, private producer, sources, clocks and typed inputs are held.
    market_source.collect_native_stage_a = observer

    def restore():
        held = market_source.collect_native_stage_a is observer
        if held:
            market_source.collect_native_stage_a = original
        try:
            unchanged = digest(target) == plan['source_files']['src/trader/admin/ctl/market_source.py']
        except BaseException as observation_error:
            logging_errors.append(type(observation_error).__name__)
            unchanged = False
        emit({'event': 'restore', 'calls': calls, 'hook_held_until_restore': held,
              'original_alias_restored': market_source.collect_native_stage_a is original,
              'original_public_method_identity': market_source.BinanceMarketSource.collect_stage_a is original_method,
              'original_private_producer_identity': market_source._collect_native_stage_a is private_original,
              'logging_error_classes': logging_errors,
              'source_file_unchanged': unchanged})
    return restore
