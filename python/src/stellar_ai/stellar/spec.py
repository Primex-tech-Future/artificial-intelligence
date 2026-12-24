"""SEP-48 contract specification loading, override coercion and TTL caching."""

from __future__ import annotations

import base64
import binascii
import time
from collections.abc import Callable

from stellar_sdk import Address, StrKey
from stellar_sdk import xdr as stellar_xdr
from stellar_sdk.sep.contract_spec import ContractSpec
from stellar_sdk.sep.exceptions import InvalidWasmError

from .errors import StellarClientError
from .soroban import SorobanRpcClient

DEFAULT_SPEC_CACHE_TTL = 300.0
DEFAULT_SPEC_CACHE_MAX_ENTRIES = 128
WASM_MAGIC = b"\x00asm"


def coerce_contract_spec(source: ContractSpec | bytes | bytearray | str) -> ContractSpec:
    """Turn a ``ContractSpec``, raw Wasm/XDR bytes, or base64 string into a spec."""

    if isinstance(source, ContractSpec):
        return source
    if isinstance(source, str):
        text = source.strip()
        if not text:
            raise ValueError("contract spec override cannot be empty")
        try:
            raw = base64.b64decode(text, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError(f"invalid base64 contract spec override: {exc}") from exc
    elif isinstance(source, (bytes, bytearray)):
        raw = bytes(source)
    else:
        raise ValueError("unsupported contract spec override type")

    if not raw:
        raise ValueError("contract spec override cannot be empty")
    try:
        if raw.startswith(WASM_MAGIC):
            return ContractSpec.from_wasm(raw)
        return ContractSpec.from_xdr_bytes(raw)
    except (InvalidWasmError, ValueError, TypeError) as exc:
        raise ValueError(f"unparseable contract spec: {exc}") from exc


def build_contract_instance_key_xdr(contract_id: str) -> str:
    """Build the base64 ``LedgerKey`` XDR for a contract's persistent instance."""

    cleaned = contract_id.strip() if isinstance(contract_id, str) else ""
    if not cleaned or not StrKey.is_valid_contract(cleaned):
        raise ValueError("invalid contract id: expected a Soroban contract address (C...)")
    key = stellar_xdr.LedgerKey(
        stellar_xdr.LedgerEntryType.CONTRACT_DATA,
        contract_data=stellar_xdr.LedgerKeyContractData(
            contract=Address(cleaned).to_xdr_sc_address(),
            key=stellar_xdr.SCVal(stellar_xdr.SCValType.SCV_LEDGER_KEY_CONTRACT_INSTANCE),
            durability=stellar_xdr.ContractDataDurability.PERSISTENT,
        ),
    )
    return key.to_xdr()


def build_contract_code_key_xdr(wasm_hash: bytes) -> str:
    """Build the base64 ``LedgerKey`` XDR for a 32-byte contract Wasm hash."""

    if not isinstance(wasm_hash, (bytes, bytearray)) or len(wasm_hash) != 32:
        raise ValueError("wasm_hash must be 32 bytes")
    key = stellar_xdr.LedgerKey(
        stellar_xdr.LedgerEntryType.CONTRACT_CODE,
        contract_code=stellar_xdr.LedgerKeyContractCode(
            hash=stellar_xdr.Hash(bytes(wasm_hash)),
        ),
    )
    return key.to_xdr()


def _extract_first_entry_xdr(result: object) -> str:
    if not isinstance(result, dict):
        raise StellarClientError("getLedgerEntries returned an empty response")
    entries = result.get("entries")
    if not isinstance(entries, list) or not entries:
        raise StellarClientError("ledger entry not found")
    first = entries[0]
    xdr_text = first.get("xdr") if isinstance(first, dict) else None
    if not isinstance(xdr_text, str) or not xdr_text.strip():
        raise StellarClientError("ledger entry response is missing XDR data")
    return xdr_text.strip()


def fetch_contract_wasm(rpc: SorobanRpcClient, contract_id: str) -> bytes:
    """Resolve ``contract instance -> wasm hash -> raw Wasm`` via Soroban RPC."""

    instance_result = rpc.get_ledger_entries([build_contract_instance_key_xdr(contract_id)])
    try:
        instance_data = stellar_xdr.LedgerEntryData.from_xdr(
            _extract_first_entry_xdr(instance_result)
        )
    except (ValueError, TypeError) as exc:
        raise StellarClientError(f"invalid contract instance XDR: {exc}") from exc

    contract_data = instance_data.contract_data
    val = contract_data.val if contract_data is not None else None
    instance = val.instance if val is not None else None
    if val is None or val.type != stellar_xdr.SCValType.SCV_CONTRACT_INSTANCE or instance is None:
        raise StellarClientError(f"ledger entry for {contract_id} is not a contract instance")

    executable = instance.executable
    if (
        executable.type != stellar_xdr.ContractExecutableType.CONTRACT_EXECUTABLE_WASM
        or executable.wasm_hash is None
    ):
        raise StellarClientError(f"contract {contract_id} has no Wasm executable")

    code_result = rpc.get_ledger_entries([build_contract_code_key_xdr(executable.wasm_hash.hash)])
    try:
        code_data = stellar_xdr.LedgerEntryData.from_xdr(_extract_first_entry_xdr(code_result))
    except (ValueError, TypeError) as exc:
        raise StellarClientError(f"invalid contract code XDR: {exc}") from exc

    if code_data.contract_code is None or not code_data.contract_code.code:
        raise StellarClientError(f"contract code entry for {contract_id} is empty")
    return bytes(code_data.contract_code.code)


def fetch_contract_spec(rpc: SorobanRpcClient, contract_id: str) -> ContractSpec:
    """Fetch and parse a deployed contract's SEP-48 ``ContractSpec``."""

    wasm = fetch_contract_wasm(rpc, contract_id)
    return coerce_contract_spec(wasm)


class ContractSpecCache:
    """Bounded in-memory TTL cache of parsed :class:`ContractSpec` objects."""

    def __init__(
        self,
        ttl_seconds: float = DEFAULT_SPEC_CACHE_TTL,
        max_entries: int = DEFAULT_SPEC_CACHE_MAX_ENTRIES,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.ttl_seconds = float(ttl_seconds)
        self.max_entries = max(1, int(max_entries))
        self._clock = clock
        self._entries: dict[tuple[str, str], tuple[float, ContractSpec]] = {}

    def _prune_expired(self, now: float) -> None:
        expired = [key for key, (exp, _) in self._entries.items() if now >= exp]
        for key in expired:
            self._entries.pop(key, None)

    def get(self, contract_id: str, *, namespace: str = "") -> ContractSpec | None:
        if self.ttl_seconds <= 0:
            return None
        key = (namespace, contract_id.strip())
        record = self._entries.get(key)
        if record is None:
            return None
        expires_at, spec = record
        if self._clock() >= expires_at:
            self._entries.pop(key, None)
            return None
        return spec

    def set(self, contract_id: str, spec: ContractSpec, *, namespace: str = "") -> None:
        if self.ttl_seconds <= 0:
            return
        now = self._clock()
        self._prune_expired(now)
        key = (namespace, contract_id.strip())
        if key not in self._entries and len(self._entries) >= self.max_entries:
            oldest_key = min(self._entries, key=lambda k: self._entries[k][0])
            self._entries.pop(oldest_key, None)
        self._entries[key] = (now + self.ttl_seconds, spec)

    def invalidate(self, contract_id: str | None = None, *, namespace: str | None = None) -> int:
        """Evict cached specs matching ``contract_id`` and/or ``namespace``."""

        if contract_id is None and namespace is None:
            count = len(self._entries)
            self._entries.clear()
            return count
        target_id = contract_id.strip() if contract_id is not None else None
        keys = [
            key
            for key in self._entries
            if (namespace is None or key[0] == namespace)
            and (target_id is None or key[1] == target_id)
        ]
        for key in keys:
            self._entries.pop(key, None)
        return len(keys)

    def __len__(self) -> int:
        self._prune_expired(self._clock())
        return len(self._entries)


def resolve_contract_spec(
    rpc: SorobanRpcClient | None,
    contract_id: str,
    *,
    spec: ContractSpec | bytes | bytearray | str | None = None,
    cache: ContractSpecCache | None = None,
    namespace: str = "",
) -> ContractSpec | None:
    """Resolve an override, cached, or RPC-fetched ``ContractSpec``; return ``None`` on error."""

    try:
        if spec is not None:
            return coerce_contract_spec(spec)
        if not contract_id or not StrKey.is_valid_contract(contract_id.strip()):
            return None
        cleaned = contract_id.strip()
        ns = namespace or (rpc.url if rpc is not None else "")
        if cache is not None:
            cached = cache.get(cleaned, namespace=ns)
            if cached is not None:
                return cached
        if rpc is None:
            return None
        loaded = fetch_contract_spec(rpc, cleaned)
        if cache is not None:
            cache.set(cleaned, loaded, namespace=ns)
        return loaded
    except (StellarClientError, InvalidWasmError, ValueError, TypeError, KeyError):
        return None
