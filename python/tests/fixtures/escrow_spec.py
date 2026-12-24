"""Offline recorded escrow SEP-48 spec, Wasm, ledger entries and event XDR fixtures."""

from __future__ import annotations

import base64
import hashlib

from stellar_sdk import Address, StrKey, scval
from stellar_sdk import xdr as sx
from stellar_sdk.sep.contract_spec import ContractSpec

from .soroban_events import ACCOUNT_ID, CONTRACT_ID, OTHER_CONTRACT_ID

SELLER_ID = StrKey.encode_ed25519_public_key(b"\x07" * 32)
TOKEN_CONTRACT_ID = OTHER_CONTRACT_ID


def _leb128_u32(value: int) -> bytes:
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)


def build_wasm_with_spec(spec: ContractSpec) -> bytes:
    """Wrap SEP-48 spec XDR bytes in a minimal valid Wasm v1 module."""

    name = b"contractspecv0"
    payload = _leb128_u32(len(name)) + name + spec.to_xdr_bytes()
    return b"\x00asm\x01\x00\x00\x00\x00" + _leb128_u32(len(payload)) + payload


def _t(kind: sx.SCSpecType, **kwargs) -> sx.SCSpecTypeDef:
    return sx.SCSpecTypeDef(kind, **kwargs)


ESCROW_STATUS_ENUM = sx.SCSpecEntry(
    kind=sx.SCSpecEntryKind.SC_SPEC_ENTRY_UDT_ENUM_V0,
    udt_enum_v0=sx.SCSpecUDTEnumV0(
        doc=b"",
        lib=b"",
        name=b"OrderStatus",
        cases=[
            sx.SCSpecUDTEnumCaseV0(doc=b"", name=b"Created", value=sx.Uint32(0)),
            sx.SCSpecUDTEnumCaseV0(doc=b"", name=b"Funded", value=sx.Uint32(1)),
            sx.SCSpecUDTEnumCaseV0(doc=b"", name=b"Released", value=sx.Uint32(2)),
        ],
    ),
)

LOC_TOPIC = sx.SCSpecEventParamLocationV0.SC_SPEC_EVENT_PARAM_LOCATION_TOPIC_LIST
LOC_DATA = sx.SCSpecEventParamLocationV0.SC_SPEC_EVENT_PARAM_LOCATION_DATA

ESCROW_CREATED_SPEC = sx.SCSpecEntry(
    kind=sx.SCSpecEntryKind.SC_SPEC_ENTRY_EVENT_V0,
    event_v0=sx.SCSpecEventV0(
        doc=b"Emitted when an escrow order is created.",
        lib=b"",
        name=b"OrderCreated",
        prefix_topics=[sx.SCSymbol(b"created")],
        params=[
            sx.SCSpecEventParamV0(b"", b"order_id", _t(sx.SCSpecType.SC_SPEC_TYPE_U64), LOC_TOPIC),
            sx.SCSpecEventParamV0(b"", b"buyer", _t(sx.SCSpecType.SC_SPEC_TYPE_ADDRESS), LOC_DATA),
            sx.SCSpecEventParamV0(b"", b"seller", _t(sx.SCSpecType.SC_SPEC_TYPE_ADDRESS), LOC_DATA),
            sx.SCSpecEventParamV0(b"", b"token", _t(sx.SCSpecType.SC_SPEC_TYPE_ADDRESS), LOC_DATA),
            sx.SCSpecEventParamV0(b"", b"amount", _t(sx.SCSpecType.SC_SPEC_TYPE_I128), LOC_DATA),
        ],
        data_format=sx.SCSpecEventDataFormat.SC_SPEC_EVENT_DATA_FORMAT_VEC,
    ),
)

ESCROW_FUNDED_SPEC = sx.SCSpecEntry(
    kind=sx.SCSpecEntryKind.SC_SPEC_ENTRY_EVENT_V0,
    event_v0=sx.SCSpecEventV0(
        doc=b"",
        lib=b"",
        name=b"OrderFunded",
        prefix_topics=[sx.SCSymbol(b"funded")],
        params=[
            sx.SCSpecEventParamV0(b"", b"order_id", _t(sx.SCSpecType.SC_SPEC_TYPE_U64), LOC_TOPIC),
            sx.SCSpecEventParamV0(b"", b"amount", _t(sx.SCSpecType.SC_SPEC_TYPE_I128), LOC_DATA),
            sx.SCSpecEventParamV0(
                b"",
                b"status",
                _t(
                    sx.SCSpecType.SC_SPEC_TYPE_UDT,
                    udt=sx.SCSpecTypeUDT(name=b"OrderStatus"),
                ),
                LOC_DATA,
            ),
        ],
        data_format=sx.SCSpecEventDataFormat.SC_SPEC_EVENT_DATA_FORMAT_VEC,
    ),
)

ESCROW_RELEASED_STRUCT = sx.SCSpecEntry(
    kind=sx.SCSpecEntryKind.SC_SPEC_ENTRY_UDT_STRUCT_V0,
    udt_struct_v0=sx.SCSpecUDTStructV0(
        doc=b"",
        lib=b"",
        name=b"EscrowReleasedEvent",
        fields=[
            sx.SCSpecUDTStructFieldV0(b"", b"order_id", _t(sx.SCSpecType.SC_SPEC_TYPE_U64)),
            sx.SCSpecUDTStructFieldV0(b"", b"seller", _t(sx.SCSpecType.SC_SPEC_TYPE_ADDRESS)),
            sx.SCSpecUDTStructFieldV0(b"", b"amount", _t(sx.SCSpecType.SC_SPEC_TYPE_I128)),
        ],
    ),
)

ESCROW_SPEC = ContractSpec(
    (ESCROW_STATUS_ENUM, ESCROW_CREATED_SPEC, ESCROW_FUNDED_SPEC, ESCROW_RELEASED_STRUCT)
)
ESCROW_SPEC_XDR = ESCROW_SPEC.to_xdr_bytes()
ESCROW_SPEC_XDR_B64 = base64.b64encode(ESCROW_SPEC_XDR).decode("ascii")
ESCROW_WASM = build_wasm_with_spec(ESCROW_SPEC)
ESCROW_WASM_B64 = base64.b64encode(ESCROW_WASM).decode("ascii")
ESCROW_WASM_HASH = hashlib.sha256(ESCROW_WASM).digest()

ESCROW_INSTANCE_ENTRY_XDR = sx.LedgerEntryData(
    type=sx.LedgerEntryType.CONTRACT_DATA,
    contract_data=sx.ContractDataEntry(
        ext=sx.ExtensionPoint(0),
        contract=Address(CONTRACT_ID).to_xdr_sc_address(),
        key=sx.SCVal(sx.SCValType.SCV_LEDGER_KEY_CONTRACT_INSTANCE),
        durability=sx.ContractDataDurability.PERSISTENT,
        val=sx.SCVal(
            sx.SCValType.SCV_CONTRACT_INSTANCE,
            instance=sx.SCContractInstance(
                executable=sx.ContractExecutable(
                    type=sx.ContractExecutableType.CONTRACT_EXECUTABLE_WASM,
                    wasm_hash=sx.Hash(ESCROW_WASM_HASH),
                ),
                storage=None,
            ),
        ),
    ),
).to_xdr()

ESCROW_CODE_ENTRY_XDR = sx.LedgerEntryData(
    type=sx.LedgerEntryType.CONTRACT_CODE,
    contract_code=sx.ContractCodeEntry(
        ext=sx.ContractCodeEntryExt(0),
        hash=sx.Hash(ESCROW_WASM_HASH),
        code=ESCROW_WASM,
    ),
).to_xdr()

SAC_INSTANCE_ENTRY_XDR = sx.LedgerEntryData(
    type=sx.LedgerEntryType.CONTRACT_DATA,
    contract_data=sx.ContractDataEntry(
        ext=sx.ExtensionPoint(0),
        contract=Address(CONTRACT_ID).to_xdr_sc_address(),
        key=sx.SCVal(sx.SCValType.SCV_LEDGER_KEY_CONTRACT_INSTANCE),
        durability=sx.ContractDataDurability.PERSISTENT,
        val=sx.SCVal(
            sx.SCValType.SCV_CONTRACT_INSTANCE,
            instance=sx.SCContractInstance(
                executable=sx.ContractExecutable(
                    type=sx.ContractExecutableType.CONTRACT_EXECUTABLE_STELLAR_ASSET
                ),
                storage=None,
            ),
        ),
    ),
).to_xdr()


def _raw_event(
    topics: list[sx.SCVal], value: sx.SCVal, *, ledger: int = 110, tx: str = "e"
) -> dict:
    return {
        "type": "contract",
        "ledger": ledger,
        "contractId": CONTRACT_ID,
        "txHash": tx * 64,
        "topic": [t.to_xdr() for t in topics],
        "value": value.to_xdr(),
    }


ESCROW_CREATED_EVENT = _raw_event(
    topics=[scval.to_symbol("created"), scval.to_uint64(42)],
    value=scval.to_vec(
        [
            scval.to_address(ACCOUNT_ID),
            scval.to_address(SELLER_ID),
            scval.to_address(TOKEN_CONTRACT_ID),
            scval.to_int128(2_500_000),
        ]
    ),
    ledger=110,
    tx="1",
)

ESCROW_FUNDED_EVENT = _raw_event(
    topics=[scval.to_symbol("funded"), scval.to_uint64(42)],
    value=scval.to_vec([scval.to_int128(2_500_000), scval.to_uint32(1)]),
    ledger=111,
    tx="2",
)

ESCROW_RELEASED_EVENT = _raw_event(
    topics=[scval.to_symbol("released"), scval.to_uint64(42)],
    value=scval.to_vec([scval.to_address(SELLER_ID), scval.to_int128(2_500_000)]),
    ledger=112,
    tx="3",
)

ESCROW_POSITIONAL_MAP_EVENT = _raw_event(
    topics=[scval.to_symbol("created"), scval.to_uint64(99)],
    value=scval.to_map(
        {
            scval.to_uint32(0): scval.to_address(ACCOUNT_ID),
            scval.to_uint32(1): scval.to_address(SELLER_ID),
            scval.to_uint32(2): scval.to_address(TOKEN_CONTRACT_ID),
            scval.to_uint32(3): scval.to_int128(7_750_000),
        }
    ),
    ledger=113,
    tx="4",
)

ESCROW_EVENTS = [ESCROW_CREATED_EVENT, ESCROW_FUNDED_EVENT, ESCROW_RELEASED_EVENT]
ESCROW_EVENTS_RESULT = {"events": ESCROW_EVENTS, "latestLedger": 120}
