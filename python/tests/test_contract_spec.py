"""Tests for SEP-48 contract-spec fetching, TTL caching and spec-aware event decoding."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from fixtures.escrow_spec import (
    ACCOUNT_ID,
    CONTRACT_ID,
    ESCROW_CODE_ENTRY_XDR,
    ESCROW_EVENTS_RESULT,
    ESCROW_INSTANCE_ENTRY_XDR,
    ESCROW_POSITIONAL_MAP_EVENT,
    ESCROW_SPEC,
    ESCROW_SPEC_XDR,
    ESCROW_SPEC_XDR_B64,
    ESCROW_WASM,
    ESCROW_WASM_B64,
    ESCROW_WASM_HASH,
    SAC_INSTANCE_ENTRY_XDR,
    SELLER_ID,
    TOKEN_CONTRACT_ID,
)
from fixtures.soroban_events import MALFORMED_EVENT, OTHER_CONTRACT_ID

from stellar_ai.app import create_app
from stellar_ai.config import Settings
from stellar_ai.stellar import (
    ContractSpecCache,
    SorobanRpcClient,
    StellarClientError,
    coerce_contract_spec,
    events,
    fetch_contract_spec,
    resolve_contract_spec,
)
from stellar_ai.stellar.spec import build_contract_code_key_xdr, build_contract_instance_key_xdr


def make_escrow_rpc(*, ledger_entries: dict[str, str] | None = None):
    entries_map = (
        {
            build_contract_instance_key_xdr(CONTRACT_ID): ESCROW_INSTANCE_ENTRY_XDR,
            build_contract_code_key_xdr(ESCROW_WASM_HASH): ESCROW_CODE_ENTRY_XDR,
        }
        if ledger_entries is None
        else ledger_entries
    )
    calls: list[tuple[str, dict | None]] = []

    def rpc_call(method: str, params: dict | None):
        calls.append((method, params))
        if method == "getEvents":
            return dict(ESCROW_EVENTS_RESULT)
        if method == "getLedgerEntries":
            keys = (params or {}).get("keys") or []
            found = [{"xdr": entries_map[k]} for k in keys if k in entries_map]
            return {"entries": found, "latestLedger": 120}
        if method == "getHealth":
            return {"status": "healthy", "protocolVersion": 21}
        return {"sequence": 120}

    return SorobanRpcClient("https://rpc.example", rpc_call=rpc_call), calls


def test_fetch_and_decode_escrow_events_with_named_fields():
    rpc, calls = make_escrow_rpc()
    spec = fetch_contract_spec(rpc, CONTRACT_ID)
    assert len(spec.events) == 2
    assert [m for m, _ in calls] == ["getLedgerEntries", "getLedgerEntries"]

    decoded = events.decode_events(ESCROW_EVENTS_RESULT, contract_ids=[CONTRACT_ID], spec=spec)
    created, funded, released = decoded

    assert created.spec_decoded is True
    assert created.named_topics == {"order_id": 42}
    assert created.named_value == {
        "order_id": 42,
        "buyer": ACCOUNT_ID,
        "seller": SELLER_ID,
        "token": TOKEN_CONTRACT_ID,
        "amount": 2_500_000,
    }
    # Generic value/topics remain intact for backwards compatibility.
    assert created.topics == ["created", 42]
    assert created.value == [ACCOUNT_ID, SELLER_ID, TOKEN_CONTRACT_ID, 2_500_000]

    assert funded.spec_decoded is True
    assert funded.named_value == {"order_id": 42, "amount": 2_500_000, "status": "Funded"}

    # Fallback UDT struct matching decodes split topic + positional body fields.
    assert released.spec_decoded is True
    assert released.named_topics == {"order_id": 42}
    assert released.named_value == {"order_id": 42, "seller": SELLER_ID, "amount": 2_500_000}


def test_positional_map_and_override_formats():
    for override in (
        ESCROW_SPEC,
        ESCROW_WASM,
        ESCROW_SPEC_XDR,
        ESCROW_WASM_B64,
        ESCROW_SPEC_XDR_B64,
    ):
        coerced = coerce_contract_spec(override)
        assert len(coerced.entries) == len(ESCROW_SPEC.entries)
        decoded = events.decode_event(ESCROW_POSITIONAL_MAP_EVENT, spec=override)
        assert decoded.spec_decoded is True
        assert decoded.named_value == {
            "order_id": 99,
            "buyer": ACCOUNT_ID,
            "seller": SELLER_ID,
            "token": TOKEN_CONTRACT_ID,
            "amount": 7_750_000,
        }


def test_missing_or_unparseable_specs_fall_back_to_generic():
    empty_rpc, _ = make_escrow_rpc(ledger_entries={})
    assert resolve_contract_spec(empty_rpc, CONTRACT_ID) is None

    sac_rpc, _ = make_escrow_rpc(
        ledger_entries={build_contract_instance_key_xdr(CONTRACT_ID): SAC_INSTANCE_ENTRY_XDR}
    )
    assert resolve_contract_spec(sac_rpc, CONTRACT_ID) is None
    assert resolve_contract_spec(empty_rpc, "not-a-contract") is None
    assert resolve_contract_spec(empty_rpc, CONTRACT_ID, spec="!!!bad-base64!!!") is None
    assert resolve_contract_spec(empty_rpc, CONTRACT_ID, spec=b"\x00asm-corrupt") is None

    fallback = events.decode_event(ESCROW_POSITIONAL_MAP_EVENT, spec="!!!bad-base64!!!")
    assert fallback.decoded is True
    assert fallback.spec_decoded is False
    assert fallback.named_value is None
    assert fallback.value["3"] == 7_750_000

    malformed = events.decode_event(MALFORMED_EVENT, spec=ESCROW_SPEC)
    assert malformed.decoded is False
    assert malformed.spec_decoded is False
    assert malformed.named_value is None


def test_spec_cache_ttl_invalidation_and_eviction():
    now = [100.0]
    cache = ContractSpecCache(ttl_seconds=60.0, max_entries=1, clock=lambda: now[0])
    rpc, calls = make_escrow_rpc()

    spec1 = resolve_contract_spec(rpc, CONTRACT_ID, cache=cache, namespace="testnet")
    spec2 = resolve_contract_spec(rpc, CONTRACT_ID, cache=cache, namespace="testnet")
    assert spec1 == spec2
    assert len(cache) == 1
    assert [m for m, _ in calls].count("getLedgerEntries") == 2

    # Advance past TTL -> entry expires and is reloaded.
    now[0] = 165.0
    assert len(cache) == 0
    resolve_contract_spec(rpc, CONTRACT_ID, cache=cache, namespace="testnet")
    assert [m for m, _ in calls].count("getLedgerEntries") == 4

    # max_entries=1 evicts oldest when inserting another contract.
    cache.set(OTHER_CONTRACT_ID, ESCROW_SPEC, namespace="testnet")
    assert cache.get(CONTRACT_ID, namespace="testnet") is None
    assert cache.get(OTHER_CONTRACT_ID, namespace="testnet") is not None

    assert cache.invalidate(OTHER_CONTRACT_ID, namespace="testnet") == 1
    assert len(cache) == 0
    cache.set(CONTRACT_ID, ESCROW_SPEC, namespace="testnet")
    assert cache.invalidate() == 1

    disabled = ContractSpecCache(ttl_seconds=0)
    disabled.set(CONTRACT_ID, ESCROW_SPEC)
    assert disabled.get(CONTRACT_ID) is None

    with pytest.raises(ValueError):
        rpc.get_ledger_entries([])
    with pytest.raises(ValueError):
        build_contract_code_key_xdr(b"short")
    with pytest.raises(StellarClientError):
        fetch_contract_spec(make_escrow_rpc(ledger_entries={})[0], CONTRACT_ID)


def test_http_events_and_chat_spec_aware_decoding(fake_horizon=None, provider=None):
    from conftest import FakeProvider, fake_horizon_factory

    rpc, calls = make_escrow_rpc()
    fake_llm = FakeProvider()
    app = create_app(
        Settings(default_network="testnet"),
        horizon_factory=fake_horizon_factory(),
        rpc_factory=lambda _url: rpc,
        provider=fake_llm,
    )
    client = TestClient(app)

    resp = client.get(
        f"/api/v1/contracts/{CONTRACT_ID}/events",
        params={"start_ledger": 100, "use_spec": "true"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["spec_used"] is True
    assert body["events"][0]["spec_decoded"] is True
    assert body["events"][0]["named_value"] == {
        "order_id": 42,
        "buyer": ACCOUNT_ID,
        "seller": SELLER_ID,
        "token": TOKEN_CONTRACT_ID,
        "amount": 2_500_000,
    }
    assert "Named fields: created(order_id, buyer, seller, token, amount)" in body["summary"]

    # Repeat call uses the cached spec (no extra getLedgerEntries RPC calls).
    ledger_calls_before = [m for m, _ in calls].count("getLedgerEntries")
    resp2 = client.get(
        f"/api/v1/contracts/{CONTRACT_ID}/events",
        params={"start_ledger": 100, "use_spec": "true"},
    )
    assert resp2.status_code == 200
    assert [m for m, _ in calls].count("getLedgerEntries") == ledger_calls_before

    # Unknown contract with use_spec=true falls back gracefully without failing.
    unknown_rpc, _ = make_escrow_rpc(ledger_entries={})
    unknown_app = create_app(
        Settings(default_network="testnet"),
        horizon_factory=fake_horizon_factory(),
        rpc_factory=lambda _url: unknown_rpc,
        provider=fake_llm,
    )
    unknown_client = TestClient(unknown_app)
    resp_fallback = unknown_client.get(
        f"/api/v1/contracts/{CONTRACT_ID}/events",
        params={"start_ledger": 100, "use_spec": "true"},
    )
    assert resp_fallback.status_code == 200
    assert resp_fallback.json()["spec_used"] is False
    assert resp_fallback.json()["events"][0]["spec_decoded"] is False

    # Base64 spec override works even when contract ledger entries are absent.
    resp_override = unknown_client.get(
        f"/api/v1/contracts/{CONTRACT_ID}/events",
        params={"start_ledger": 100, "spec": ESCROW_SPEC_XDR_B64},
    )
    assert resp_override.status_code == 200
    assert resp_override.json()["spec_used"] is True
    assert resp_override.json()["events"][0]["named_value"]["order_id"] == 42

    # Chat endpoint forwards named fields into the grounded LLM prompt.
    chat_resp = client.post(
        "/api/v1/chat",
        json={
            "message": "Summarise the escrow orders.",
            "contract_id": CONTRACT_ID,
            "start_ledger": 100,
            "use_spec": True,
        },
    )
    assert chat_resp.status_code == 200
    assert "created(order_id, buyer, seller, token, amount)" in fake_llm.prompts[-1]
    assert "Summarise the escrow orders." in fake_llm.prompts[-1]


def test_spec_decoder_single_value_map_and_container_types():
    from stellar_sdk import scval
    from stellar_sdk import xdr as sx
    from stellar_sdk.sep.contract_spec import ContractSpec

    loc_data = sx.SCSpecEventParamLocationV0.SC_SPEC_EVENT_PARAM_LOCATION_DATA
    tuple_struct = sx.SCSpecEntry(
        kind=sx.SCSpecEntryKind.SC_SPEC_ENTRY_UDT_STRUCT_V0,
        udt_struct_v0=sx.SCSpecUDTStructV0(
            doc=b"",
            lib=b"",
            name=b"AmountPair",
            fields=[
                sx.SCSpecUDTStructFieldV0(
                    b"", b"0", sx.SCSpecTypeDef(sx.SCSpecType.SC_SPEC_TYPE_I128)
                ),
                sx.SCSpecUDTStructFieldV0(
                    b"", b"1", sx.SCSpecTypeDef(sx.SCSpecType.SC_SPEC_TYPE_I128)
                ),
            ],
        ),
    )
    single_ev = sx.SCSpecEntry(
        kind=sx.SCSpecEntryKind.SC_SPEC_ENTRY_EVENT_V0,
        event_v0=sx.SCSpecEventV0(
            doc=b"",
            lib=b"",
            name=b"FeeUpdated",
            prefix_topics=[],
            params=[
                sx.SCSpecEventParamV0(
                    b"",
                    b"fees",
                    sx.SCSpecTypeDef(
                        sx.SCSpecType.SC_SPEC_TYPE_OPTION,
                        option=sx.SCSpecTypeOption(
                            value_type=sx.SCSpecTypeDef(
                                sx.SCSpecType.SC_SPEC_TYPE_UDT,
                                udt=sx.SCSpecTypeUDT(name=b"AmountPair"),
                            )
                        ),
                    ),
                    loc_data,
                )
            ],
            data_format=sx.SCSpecEventDataFormat.SC_SPEC_EVENT_DATA_FORMAT_SINGLE_VALUE,
        ),
    )
    map_ev = sx.SCSpecEntry(
        kind=sx.SCSpecEntryKind.SC_SPEC_ENTRY_EVENT_V0,
        event_v0=sx.SCSpecEventV0(
            doc=b"",
            lib=b"",
            name=b"MetaLogged",
            prefix_topics=[sx.SCSymbol(b"meta")],
            params=[
                sx.SCSpecEventParamV0(
                    b"",
                    b"tags",
                    sx.SCSpecTypeDef(
                        sx.SCSpecType.SC_SPEC_TYPE_VEC,
                        vec=sx.SCSpecTypeVec(
                            element_type=sx.SCSpecTypeDef(sx.SCSpecType.SC_SPEC_TYPE_SYMBOL)
                        ),
                    ),
                    loc_data,
                ),
                sx.SCSpecEventParamV0(
                    b"",
                    b"pair",
                    sx.SCSpecTypeDef(
                        sx.SCSpecType.SC_SPEC_TYPE_TUPLE,
                        tuple=sx.SCSpecTypeTuple(
                            value_types=[
                                sx.SCSpecTypeDef(sx.SCSpecType.SC_SPEC_TYPE_U32),
                                sx.SCSpecTypeDef(sx.SCSpecType.SC_SPEC_TYPE_U32),
                            ]
                        ),
                    ),
                    loc_data,
                ),
            ],
            data_format=sx.SCSpecEventDataFormat.SC_SPEC_EVENT_DATA_FORMAT_MAP,
        ),
    )
    spec = ContractSpec((tuple_struct, single_ev, map_ev))

    ev1 = events.decode_event(
        {
            "topic": [scval.to_symbol("fee_updated").to_xdr()],
            "value": scval.to_vec([scval.to_int128(10), scval.to_int128(20)]).to_xdr(),
        },
        spec=spec,
    )
    assert ev1.spec_decoded is True
    assert ev1.named_value == {"fees": [10, 20]}

    ev2 = events.decode_event(
        {
            "topic": [scval.to_symbol("meta").to_xdr()],
            "value": scval.to_map(
                {
                    scval.to_symbol("tags"): scval.to_vec([scval.to_symbol("escrow")]),
                    scval.to_symbol("pair"): scval.to_vec([scval.to_uint32(1), scval.to_uint32(2)]),
                }
            ).to_xdr(),
        },
        spec=spec,
    )
    assert ev2.spec_decoded is True
    assert ev2.named_value == {"tags": ["escrow"], "pair": [1, 2]}
