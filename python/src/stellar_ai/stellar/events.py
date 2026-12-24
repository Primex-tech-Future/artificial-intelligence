"""Decode Soroban contract events returned by the ``getEvents`` RPC method.

The RPC returns topics and values as base64-encoded ``SCVal`` XDR strings. This
module turns them into native Python values with the official ``stellar-sdk``
helpers and never raises while decoding a single event: malformed data is
preserved as a raw fallback so the HTTP endpoint keeps working.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from stellar_sdk import Address, StrKey, scval
from stellar_sdk.sep.contract_spec import ContractSpec
from stellar_sdk.xdr import SCVal

from .spec import coerce_contract_spec
from .spec_decoder import apply_spec_to_event


def is_valid_contract_id(value: object) -> bool:
    """Return ``True`` for a valid Soroban contract address (``C...``)."""

    if not isinstance(value, str):
        return False
    return StrKey.is_valid_contract(value.strip())


def validate_contract_id(value: object) -> str:
    """Normalise a contract id or raise ``ValueError`` for invalid input."""

    if not isinstance(value, str) or not is_valid_contract_id(value):
        raise ValueError("invalid contract id: expected a Soroban contract address (C...)")
    return value.strip()


def validate_contract_ids(values: object) -> list[str]:
    """Normalise one contract id or an iterable of contract ids."""

    if values is None:
        return []
    if isinstance(values, str):
        values = [values]
    return [validate_contract_id(value) for value in values]


def _as_int(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError:
            return None
    return None


def _jsonable(value: Any) -> Any:
    """Convert stellar-sdk native values into JSON-serialisable values."""

    if isinstance(value, Address):
        return value.address
    if isinstance(value, (bytes, bytearray)):
        return bytes(value).hex()
    if isinstance(value, SCVal):
        return value.to_json_dict()
    if isinstance(value, dict):
        return {str(_jsonable(key)): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def decode_scval(value: object) -> Any:
    """Decode a base64 ``SCVal`` XDR string into a native Python value."""

    if not isinstance(value, str):
        raise ValueError("expected a base64-encoded SCVal string")
    return _jsonable(scval.to_native(value))


def latest_ledger_from_result(result: object) -> int | None:
    """Read ``latestLedger`` from a ``getEvents`` result, if present."""

    if not isinstance(result, dict):
        return None
    return _as_int(result.get("latestLedger"))


def extract_events(result: object) -> list[dict]:
    """Return the raw event dictionaries from a ``getEvents`` result."""

    if not isinstance(result, dict):
        return []
    events = result.get("events")
    if not isinstance(events, list):
        return []
    return [event for event in events if isinstance(event, dict)]


@dataclass(frozen=True)
class DecodedEvent:
    """Typed, JSON-friendly summary of a single contract event."""

    event_name: str | None = None
    contract_id: str | None = None
    ledger: int | None = None
    tx_hash: str | None = None
    topics: list[Any] = field(default_factory=list)
    value: Any = None
    named_topics: dict[str, Any] | None = None
    named_value: dict[str, Any] | None = None
    spec_decoded: bool = False
    decode_error: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def decoded(self) -> bool:
        return self.decode_error is None

    def as_dict(self) -> dict:
        return {
            "event_name": self.event_name,
            "contract_id": self.contract_id,
            "ledger": self.ledger,
            "tx_hash": self.tx_hash,
            "topics": self.topics,
            "value": self.value,
            "named_topics": self.named_topics,
            "named_value": self.named_value,
            "spec_decoded": self.spec_decoded,
            "decoded": self.decoded,
            "decode_error": self.decode_error,
            "raw": self.raw,
        }


def _safe_coerce_spec(
    spec: ContractSpec | bytes | bytearray | str | None,
) -> ContractSpec | None:
    if spec is None:
        return None
    try:
        return coerce_contract_spec(spec)
    except (ValueError, TypeError):
        return None


def decode_event(
    event: dict,
    *,
    spec: ContractSpec | bytes | bytearray | str | None = None,
) -> DecodedEvent:
    """Decode one RPC event, falling back to raw values on XDR errors."""

    raw_topics = event.get("topic")
    if not isinstance(raw_topics, list):
        raw_topics = [] if raw_topics is None else [raw_topics]

    topics: list[Any] = []
    errors: list[str] = []
    event_name: str | None = None

    for index, raw_topic in enumerate(raw_topics):
        try:
            topic = decode_scval(raw_topic)
        except Exception as exc:  # noqa: BLE001 - malformed XDR must not crash
            topics.append(raw_topic)
            errors.append(f"topic[{index}]: {exc}")
            continue
        topics.append(topic)
        if index == 0 and isinstance(topic, str):
            event_name = topic

    raw_value = event.get("value")
    if raw_value is None:
        value: Any = None
    else:
        try:
            value = decode_scval(raw_value)
        except Exception as exc:  # noqa: BLE001 - malformed XDR must not crash
            value = raw_value
            errors.append(f"value: {exc}")

    named_topics: dict[str, Any] | None = None
    named_value: dict[str, Any] | None = None
    spec_decoded = False
    parsed_spec = _safe_coerce_spec(spec)
    if not errors and parsed_spec is not None:
        matched = apply_spec_to_event(
            parsed_spec,
            event_name=event_name,
            topics=topics,
            value=value,
        )
        if matched is not None:
            event_name, named_topics, named_value = matched
            spec_decoded = True

    return DecodedEvent(
        event_name=event_name,
        contract_id=event.get("contractId") or event.get("contract_id"),
        ledger=_as_int(event.get("ledger")),
        tx_hash=event.get("txHash") or event.get("tx_hash"),
        topics=topics,
        value=value,
        named_topics=named_topics,
        named_value=named_value,
        spec_decoded=spec_decoded,
        decode_error="; ".join(errors) if errors else None,
        raw=event,
    )


def decode_events(
    result: object,
    contract_ids: object = None,
    *,
    spec: ContractSpec | bytes | bytearray | str | None = None,
    specs: dict[str, ContractSpec | bytes | bytearray | str | None] | None = None,
) -> list[DecodedEvent]:
    """Decode all events in an RPC result, optionally filtering by contract."""

    wanted = set(validate_contract_ids(contract_ids))
    default_spec = _safe_coerce_spec(spec)
    spec_map = {cid: _safe_coerce_spec(raw) for cid, raw in (specs or {}).items()}
    decoded: list[DecodedEvent] = []
    for raw_event in extract_events(result):
        cid = raw_event.get("contractId") or raw_event.get("contract_id")
        if wanted and cid is not None and cid not in wanted:
            continue
        event_spec = spec_map.get(cid, default_spec) if cid in spec_map else default_spec
        decoded.append(decode_event(raw_event, spec=event_spec))
    return decoded
