"""Decode Soroban event topics and payloads into named fields via ``ContractSpec``."""

from __future__ import annotations

import re
from typing import Any

from stellar_sdk import xdr as stellar_xdr
from stellar_sdk.sep.contract_spec import ContractSpec


def _decode_utf8(raw: bytes | str) -> str:
    if isinstance(raw, str):
        return raw
    return raw.decode("utf-8")


def _norm_name(name: str) -> str:
    """Normalise ``OrderCreated`` / ``order-created`` / ``created`` to snake_case."""

    s1 = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name.strip())
    return re.sub(r"[^a-z0-9]+", "_", s1.lower()).strip("_")


def _is_positional_dict(value: object, expected_len: int) -> bool:
    if not isinstance(value, dict) or len(value) != expected_len:
        return False
    return all(str(index) in value for index in range(expected_len))


def _positional_items(value: object, expected_len: int) -> list[Any] | None:
    if isinstance(value, list) and len(value) == expected_len:
        return value
    if _is_positional_dict(value, expected_len):
        return [value[str(index)] for index in range(expected_len)]
    return None


def _coerce_struct(
    spec: ContractSpec,
    struct: stellar_xdr.SCSpecUDTStructV0,
    value: Any,
) -> Any:
    field_defs = list(struct.fields)
    field_names = [_decode_utf8(field.name) for field in field_defs]
    is_tuple_struct = bool(field_names) and all(name.isdigit() for name in field_names)

    if is_tuple_struct:
        items = _positional_items(value, len(field_defs))
        if items is None:
            return value
        return [
            _coerce_with_spec(spec, item, field.type)
            for item, field in zip(items, field_defs, strict=False)
        ]

    if isinstance(value, dict) and all(name in value for name in field_names):
        return {
            name: _coerce_with_spec(spec, value[name], field.type)
            for name, field in zip(field_names, field_defs, strict=False)
        }

    items = _positional_items(value, len(field_defs))
    if items is not None:
        return {
            name: _coerce_with_spec(spec, item, field.type)
            for name, item, field in zip(field_names, items, field_defs, strict=False)
        }
    return value


def _coerce_udt(spec: ContractSpec, udt_name: str, value: Any) -> Any:
    entry = spec.get_udt(udt_name)
    if entry is None:
        return value
    kind = entry.kind
    if kind == stellar_xdr.SCSpecEntryKind.SC_SPEC_ENTRY_UDT_STRUCT_V0 and entry.udt_struct_v0:
        return _coerce_struct(spec, entry.udt_struct_v0, value)
    if kind == stellar_xdr.SCSpecEntryKind.SC_SPEC_ENTRY_UDT_ENUM_V0 and entry.udt_enum_v0:
        if isinstance(value, int) and not isinstance(value, bool):
            for case in entry.udt_enum_v0.cases:
                if case.value.uint32 == value:
                    return _decode_utf8(case.name)
    return value


def _coerce_with_spec(
    spec: ContractSpec,
    value: Any,
    type_def: stellar_xdr.SCSpecTypeDef,
) -> Any:
    kind = type_def.type
    if kind == stellar_xdr.SCSpecType.SC_SPEC_TYPE_OPTION and type_def.option is not None:
        if value is None:
            return None
        return _coerce_with_spec(spec, value, type_def.option.value_type)
    if kind == stellar_xdr.SCSpecType.SC_SPEC_TYPE_VEC and type_def.vec is not None:
        if isinstance(value, list):
            return [_coerce_with_spec(spec, item, type_def.vec.element_type) for item in value]
        return value
    if kind == stellar_xdr.SCSpecType.SC_SPEC_TYPE_TUPLE and type_def.tuple is not None:
        elems = list(type_def.tuple.value_types)
        items = _positional_items(value, len(elems))
        if items is not None:
            return [
                _coerce_with_spec(spec, item, elem_type)
                for item, elem_type in zip(items, elems, strict=False)
            ]
        return value
    if kind == stellar_xdr.SCSpecType.SC_SPEC_TYPE_MAP and type_def.map is not None:
        if isinstance(value, dict):
            return {
                str(_coerce_with_spec(spec, k, type_def.map.key_type)): _coerce_with_spec(
                    spec, v, type_def.map.value_type
                )
                for k, v in value.items()
            }
        return value
    if kind == stellar_xdr.SCSpecType.SC_SPEC_TYPE_UDT and type_def.udt is not None:
        return _coerce_udt(spec, _decode_utf8(type_def.udt.name), value)
    return value


def _decode_event_data_params(
    spec: ContractSpec,
    data_params: list[stellar_xdr.SCSpecEventParamV0],
    data_format: stellar_xdr.SCSpecEventDataFormat,
    value: Any,
) -> dict[str, Any] | None:
    if not data_params:
        return {}
    if data_format == stellar_xdr.SCSpecEventDataFormat.SC_SPEC_EVENT_DATA_FORMAT_SINGLE_VALUE:
        if len(data_params) != 1:
            return None
        param = data_params[0]
        return {_decode_utf8(param.name): _coerce_with_spec(spec, value, param.type)}

    names = [_decode_utf8(param.name) for param in data_params]
    if isinstance(value, dict) and all(name in value for name in names):
        return {
            name: _coerce_with_spec(spec, value[name], param.type)
            for name, param in zip(names, data_params, strict=False)
        }

    items = _positional_items(value, len(data_params))
    if items is not None:
        return {
            name: _coerce_with_spec(spec, item, param.type)
            for name, item, param in zip(names, items, data_params, strict=False)
        }
    return None


def _match_spec_event(
    spec: ContractSpec,
    ev: stellar_xdr.SCSpecEventV0,
    event_name: str | None,
    topics: list[Any],
    value: Any,
) -> tuple[str | None, dict[str, Any], dict[str, Any]] | None:
    ev_name = _decode_utf8(ev.name)
    prefix = [_decode_utf8(sym.sc_symbol) for sym in ev.prefix_topics]
    loc_topic = stellar_xdr.SCSpecEventParamLocationV0.SC_SPEC_EVENT_PARAM_LOCATION_TOPIC_LIST
    topic_params = [p for p in ev.params if p.location == loc_topic]
    data_params = [p for p in ev.params if p.location != loc_topic]

    if prefix:
        if len(topics) != len(prefix) + len(topic_params) or topics[: len(prefix)] != prefix:
            return None
        raw_topic_args = topics[len(prefix) :]
    elif (
        topics
        and isinstance(topics[0], str)
        and _norm_name(topics[0]) == _norm_name(ev_name)
        and len(topics) == 1 + len(topic_params)
    ):
        raw_topic_args = topics[1:]
    else:
        return None

    named_topics = {
        _decode_utf8(param.name): _coerce_with_spec(spec, raw_arg, param.type)
        for param, raw_arg in zip(topic_params, raw_topic_args, strict=False)
    }
    named_data = _decode_event_data_params(spec, data_params, ev.data_format, value)
    if named_data is None:
        return None

    named_value: dict[str, Any] = {}
    for param in ev.params:
        pname = _decode_utf8(param.name)
        named_value[pname] = (
            named_topics[pname] if param.location == loc_topic else named_data[pname]
        )
    resolved_name = event_name or (prefix[-1] if prefix else ev_name)
    return resolved_name, named_topics, named_value


def _struct_matches_event(struct_name: str, target_norm: str) -> bool:
    snorm = _norm_name(struct_name)
    return snorm in {target_norm, f"{target_norm}_event"} or snorm.endswith(
        (f"_{target_norm}", f"_{target_norm}_event")
    )


def _match_struct_fallback(
    spec: ContractSpec,
    event_name: str | None,
    topics: list[Any],
    value: Any,
) -> tuple[str | None, dict[str, Any], dict[str, Any]] | None:
    if not event_name:
        return None
    target = _norm_name(event_name)
    extra_topics = topics[1:] if topics and topics[0] == event_name else []

    for struct in spec.structs:
        sname = _decode_utf8(struct.name)
        if not _struct_matches_event(sname, target):
            continue
        fields = list(struct.fields)
        names = [_decode_utf8(field.name) for field in fields]
        if not names or all(name.isdigit() for name in names):
            continue

        coerced = _coerce_struct(spec, struct, value)
        if isinstance(coerced, dict) and set(names).issubset(coerced):
            return event_name, {}, coerced

        if extra_topics and len(extra_topics) < len(fields):
            rem = len(fields) - len(extra_topics)
            body_items = _positional_items(value, rem)
            if body_items is not None:
                t_fields = fields[: len(extra_topics)]
                d_fields = fields[len(extra_topics) :]
                named_topics = {
                    _decode_utf8(f.name): _coerce_with_spec(spec, arg, f.type)
                    for f, arg in zip(t_fields, extra_topics, strict=False)
                }
                named_data = {
                    _decode_utf8(f.name): _coerce_with_spec(spec, item, f.type)
                    for f, item in zip(d_fields, body_items, strict=False)
                }
                return event_name, named_topics, {**named_topics, **named_data}
    return None


def apply_spec_to_event(
    spec: ContractSpec | None,
    *,
    event_name: str | None,
    topics: list[Any],
    value: Any,
) -> tuple[str | None, dict[str, Any], dict[str, Any]] | None:
    """Decode event topics and payload into named fields using ``spec``, or ``None``."""

    if spec is None or not spec.entries:
        return None
    for ev in spec.events:
        matched = _match_spec_event(spec, ev, event_name, topics, value)
        if matched is not None:
            return matched
    return _match_struct_fallback(spec, event_name, topics, value)
