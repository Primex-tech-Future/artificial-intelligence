"""Build and decode read-only Soroban contract view simulations."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from stellar_sdk import Account, Address, Network, StrKey, TransactionBuilder, scval
from stellar_sdk.xdr import SCVal

from .errors import StellarClientError
from .events import _as_int, decode_scval, validate_contract_id

#: Public zero-key account StrKey used only as an unsigned simulation source.
SIMULATION_SOURCE_ACCOUNT = "GAAZI4TCR3TY5OJHCTJC2A4QSY6CJWJH5IAJTGKIN2ER7LBNVKOCCWN7"

_FUNCTION_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")

_NETWORK_PASSPHRASES: dict[str, str] = {
    "mainnet": Network.PUBLIC_NETWORK_PASSPHRASE,
    "testnet": Network.TESTNET_NETWORK_PASSPHRASE,
    "futurenet": Network.FUTURENET_NETWORK_PASSPHRASE,
}


def validate_function_name(name: object) -> str:
    """Validate a Soroban contract function symbol."""

    if not isinstance(name, str) or not _FUNCTION_NAME_RE.match(name.strip()):
        raise ValueError(
            "invalid function_name: expected 1-64 ASCII letters, digits, or underscores"
        )
    return name.strip()


def _encode_typed_arg(kind: str, val: Any) -> SCVal:
    kind = kind.strip().lower()
    if kind == "void":
        return scval.to_void()
    if kind == "bool":
        if not isinstance(val, bool):
            raise ValueError("bool argument requires a boolean value")
        return scval.to_bool(val)
    int_encoders = {
        "u32": scval.to_uint32,
        "i32": scval.to_int32,
        "u64": scval.to_uint64,
        "i64": scval.to_int64,
        "u128": scval.to_uint128,
        "i128": scval.to_int128,
    }
    if kind in int_encoders:
        if isinstance(val, bool) or not isinstance(val, int):
            raise ValueError(f"{kind} argument requires an integer value")
        return int_encoders[kind](val)
    if kind == "symbol":
        if not isinstance(val, str):
            raise ValueError("symbol argument requires a string value")
        return scval.to_symbol(val)
    if kind == "string":
        if not isinstance(val, str):
            raise ValueError("string argument requires a string value")
        return scval.to_string(val)
    if kind == "address":
        if not isinstance(val, str):
            raise ValueError("address argument requires a Stellar address string")
        return scval.to_address(Address(val.strip()))
    if kind == "bytes":
        if not isinstance(val, str):
            raise ValueError("bytes argument requires a hex-encoded string")
        return scval.to_bytes(bytes.fromhex(val.strip()))
    if kind == "xdr":
        if not isinstance(val, str) or not val.strip():
            raise ValueError("xdr argument requires a base64 SCVal string")
        return SCVal.from_xdr(val.strip())
    raise ValueError(f"unsupported argument type: {kind!r}")


def encode_view_arg(arg: Any) -> SCVal:
    """Encode a JSON-friendly contract argument into a Soroban ``SCVal``."""

    if isinstance(arg, SCVal):
        return arg
    if arg is None:
        return scval.to_void()
    if isinstance(arg, bool):
        return scval.to_bool(arg)
    if isinstance(arg, int):
        return scval.to_int128(arg)
    if isinstance(arg, str):
        cleaned = arg.strip()
        if StrKey.is_valid_ed25519_public_key(cleaned) or StrKey.is_valid_contract(cleaned):
            return scval.to_address(Address(cleaned))
        return scval.to_string(arg)
    if isinstance(arg, list):
        return scval.to_vec([encode_view_arg(item) for item in arg])
    if isinstance(arg, dict):
        if "type" in arg and set(arg.keys()) <= {"type", "value"}:
            return _encode_typed_arg(str(arg["type"]), arg.get("value"))
        return scval.to_map({encode_view_arg(k): encode_view_arg(v) for k, v in arg.items()})
    raise ValueError(f"unsupported contract view argument: {arg!r}")


def build_view_transaction_xdr(
    contract_id: object,
    function_name: object,
    args: list[Any] | None = None,
    *,
    network: str = "testnet",
    source_account: str = SIMULATION_SOURCE_ACCOUNT,
) -> str:
    """Build an unsigned ``InvokeHostFunction`` transaction envelope XDR."""

    validated_contract = validate_contract_id(contract_id)
    validated_fn = validate_function_name(function_name)
    passphrase = _NETWORK_PASSPHRASES.get((network or "testnet").strip().lower())
    if passphrase is None:
        raise ValueError(f"unknown network: {network!r}")
    if args is not None and not isinstance(args, list):
        raise ValueError("args must be a list")

    encoded_args = [encode_view_arg(item) for item in (args or [])]
    account = Account(source_account, sequence=0)
    tx = (
        TransactionBuilder(account, network_passphrase=passphrase, base_fee=100)
        .append_invoke_contract_function_op(
            contract_id=validated_contract,
            function_name=validated_fn,
            parameters=encoded_args,
        )
        .set_timeout(30)
        .build()
    )
    return tx.to_xdr()


@dataclass(frozen=True)
class ContractViewOutcome:
    contract_id: str
    function_name: str
    network: str
    result: Any
    return_xdr: str | None
    latest_ledger: int | None

    def as_dict(self) -> dict[str, Any]:
        return {
            "contract_id": self.contract_id,
            "function_name": self.function_name,
            "network": self.network,
            "result": self.result,
            "return_xdr": self.return_xdr,
            "latest_ledger": self.latest_ledger,
        }


def parse_simulation_result(
    sim_result: object,
    *,
    contract_id: str,
    function_name: str,
    network: str = "testnet",
) -> ContractViewOutcome:
    """Decode the return ``SCVal`` from a Soroban ``simulateTransaction`` payload."""

    if not isinstance(sim_result, dict):
        raise StellarClientError("simulateTransaction returned an empty or invalid response")
    if sim_result.get("error"):
        raise StellarClientError(f"simulation failed: {sim_result['error']}")

    results = sim_result.get("results")
    return_xdr: str | None = None
    decoded_value: Any = None
    if isinstance(results, list) and results and isinstance(results[0], dict):
        raw_xdr = results[0].get("xdr")
        if isinstance(raw_xdr, str) and raw_xdr.strip():
            return_xdr = raw_xdr.strip()
            try:
                decoded_value = decode_scval(return_xdr)
            except Exception as exc:  # noqa: BLE001
                raise StellarClientError(f"failed to decode simulation return XDR: {exc}") from exc

    return ContractViewOutcome(
        contract_id=contract_id,
        function_name=function_name,
        network=network,
        result=decoded_value,
        return_xdr=return_xdr,
        latest_ledger=_as_int(sim_result.get("latestLedger")),
    )
