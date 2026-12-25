"""Tests for Soroban read-only contract view function simulation (#18)."""

from __future__ import annotations

import pytest
from conftest import FakeProvider, fake_horizon_factory
from fastapi.testclient import TestClient
from stellar_sdk import scval

from stellar_ai.app import create_app
from stellar_ai.config import Settings
from stellar_ai.stellar import SorobanRpcClient, StellarClientError, contract_view

VALID_CONTRACT = "CDLZFC3SYJYDZT7K67VZ75HPJVIEUVNIXF47ZG2FB2RMQQVU2HHGCYSC"
VALID_ACCOUNT = "GAAZI4TCR3TY5OJHCTJC2A4QSY6CJWJH5IAJTGKIN2ER7LBNVKOCCWN7"


def _sim_rpc_factory(
    *,
    return_scval=None,
    sim_error: str | None = None,
    raw_sim_result="default",
    captured: dict | None = None,
):
    xdr_out = return_scval.to_xdr() if return_scval is not None else scval.to_uint128(4200).to_xdr()

    def factory(url: str) -> SorobanRpcClient:
        def rpc_call(method: str, params: dict | None):
            if captured is not None:
                captured[method] = params
            if method == "getHealth":
                return {"status": "healthy", "protocolVersion": 21}
            if method == "getEvents":
                return {"events": [], "latestLedger": 120}
            if method == "simulateTransaction":
                if raw_sim_result != "default":
                    return raw_sim_result
                if sim_error:
                    return {"error": sim_error, "latestLedger": 120}
                return {"results": [{"xdr": xdr_out, "auth": []}], "latestLedger": 120}
            return {"sequence": 120}

        return SorobanRpcClient(url, rpc_call=rpc_call)

    return factory


def test_simulate_transaction_rpc_method():
    captured = {}
    client = _sim_rpc_factory(captured=captured)("https://rpc.example")
    res = client.simulate_transaction("AAAA")
    assert captured["simulateTransaction"] == {"transaction": "AAAA"}
    assert res["latestLedger"] == 120

    with pytest.raises(ValueError, match="transaction_xdr"):
        client.simulate_transaction("   ")


def test_encode_view_arg_variants_and_errors():
    assert contract_view.encode_view_arg(None) == scval.to_void()
    assert contract_view.encode_view_arg(True) == scval.to_bool(True)
    assert contract_view.encode_view_arg(99) == scval.to_int128(99)
    assert contract_view.encode_view_arg("hello") == scval.to_string("hello")
    assert contract_view.encode_view_arg(VALID_ACCOUNT).type.name == "SCV_ADDRESS"
    assert contract_view.encode_view_arg([1, "two"]).type.name == "SCV_VEC"
    assert contract_view.encode_view_arg({"k": "v"}).type.name == "SCV_MAP"
    assert contract_view.encode_view_arg(scval.to_uint32(7)) == scval.to_uint32(7)

    assert contract_view.encode_view_arg({"type": "void"}) == scval.to_void()
    assert contract_view.encode_view_arg({"type": "bool", "value": False}) == scval.to_bool(False)
    assert contract_view.encode_view_arg({"type": "u32", "value": 5}) == scval.to_uint32(5)
    assert contract_view.encode_view_arg({"type": "symbol", "value": "balance"}) == scval.to_symbol(
        "balance"
    )
    assert contract_view.encode_view_arg({"type": "string", "value": "USDC"}) == scval.to_string(
        "USDC"
    )
    assert (
        contract_view.encode_view_arg({"type": "address", "value": VALID_CONTRACT}).type.name
        == "SCV_ADDRESS"
    )
    assert contract_view.encode_view_arg({"type": "bytes", "value": "deadbeef"}) == scval.to_bytes(
        b"\xde\xad\xbe\xef"
    )
    sample_xdr = scval.to_uint64(11).to_xdr()
    assert contract_view.encode_view_arg({"type": "xdr", "value": sample_xdr}) == scval.to_uint64(
        11
    )

    for bad in [
        {"type": "bool", "value": "no"},
        {"type": "u32", "value": True},
        {"type": "symbol", "value": 1},
        {"type": "string", "value": 1},
        {"type": "address", "value": 1},
        {"type": "bytes", "value": 1},
        {"type": "xdr", "value": ""},
        {"type": "unknown", "value": 1},
        1.25,
    ]:
        with pytest.raises(ValueError):
            contract_view.encode_view_arg(bad)


def test_build_and_parse_errors():
    with pytest.raises(ValueError, match="invalid contract id"):
        contract_view.build_view_transaction_xdr("NOT_A_CONTRACT", "balance")
    with pytest.raises(ValueError, match="invalid function_name"):
        contract_view.build_view_transaction_xdr(VALID_CONTRACT, "123-bad")
    with pytest.raises(ValueError, match="unknown network"):
        contract_view.build_view_transaction_xdr(VALID_CONTRACT, "balance", network="devnet")
    with pytest.raises(ValueError, match="args must be a list"):
        contract_view.build_view_transaction_xdr(VALID_CONTRACT, "balance", args="bad")  # type: ignore[arg-type]

    with pytest.raises(StellarClientError, match="empty or invalid"):
        contract_view.parse_simulation_result(None, contract_id=VALID_CONTRACT, function_name="f")
    with pytest.raises(StellarClientError, match="failed to decode"):
        contract_view.parse_simulation_result(
            {"results": [{"xdr": "not-valid-xdr"}]},
            contract_id=VALID_CONTRACT,
            function_name="f",
        )


def test_contract_view_endpoint_and_chat_grounding():
    provider = FakeProvider(answer="balance is 4200")
    captured: dict = {}
    app = create_app(
        Settings(default_network="testnet"),
        horizon_factory=fake_horizon_factory(),
        rpc_factory=_sim_rpc_factory(
            return_scval=scval.to_uint128(4200),
            captured=captured,
        ),
        provider=provider,
    )
    http = TestClient(app)

    ok = http.post(
        f"/api/v1/contracts/{VALID_CONTRACT}/view",
        json={"function_name": "balance", "args": [VALID_ACCOUNT], "network": "testnet"},
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["contract_id"] == VALID_CONTRACT
    assert body["function_name"] == "balance"
    assert body["result"] == 4200
    assert body["latest_ledger"] == 120
    assert isinstance(captured["simulateTransaction"]["transaction"], str)

    bad_id = http.post(
        "/api/v1/contracts/NOT_A_CONTRACT/view",
        json={"function_name": "balance"},
    )
    assert bad_id.status_code == 400
    assert "invalid contract id" in bad_id.json()["error"]["message"]

    bad_fn = http.post(
        f"/api/v1/contracts/{VALID_CONTRACT}/view",
        json={"function_name": "999_invalid"},
    )
    assert bad_fn.status_code == 400

    chat_ok = http.post(
        "/api/v1/chat",
        json={
            "message": "What is the balance?",
            "contract_id": VALID_CONTRACT,
            "view_function": "balance",
            "view_args": [VALID_ACCOUNT],
        },
    )
    assert chat_ok.status_code == 200
    assert "View balance(): 4200" in provider.prompts[-1]

    chat_bad_fn = http.post(
        "/api/v1/chat",
        json={
            "message": "What is the balance?",
            "contract_id": VALID_CONTRACT,
            "view_function": "bad-fn!",
        },
    )
    assert chat_bad_fn.status_code == 400


def test_contract_view_simulation_error_returns_502():
    app = create_app(
        Settings(default_network="testnet"),
        horizon_factory=fake_horizon_factory(),
        rpc_factory=_sim_rpc_factory(sim_error="HostError: trapped"),
        provider=FakeProvider(),
    )
    http = TestClient(app)
    res = http.post(
        f"/api/v1/contracts/{VALID_CONTRACT}/view",
        json={"function_name": "failing_view"},
    )
    assert res.status_code == 502
    assert "HostError" in res.json()["error"]["message"]
