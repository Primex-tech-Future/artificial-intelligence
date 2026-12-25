# stellar-ai (Python)

FastAPI service and agent core for the [Artificial Intelligence](../README.md)
monorepo. Reads Stellar Horizon and Soroban RPC data and produces LLM-powered
analysis.

## Install

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

## Run

```bash
uvicorn stellar_ai.app:app --reload   # http://127.0.0.1:8000/docs
```

## Contract events

`GET /api/v1/contracts/{contract_id}/events?start_ledger=100&limit=50` fetches
Soroban `getEvents` data and decodes it with `stellar-sdk`. The official
`stellar-sdk` package is a runtime dependency used for local XDR decoding; the
service talks to RPC through its own client, and tests inject fake RPC responses
without touching the network.

For cursor pagination, pass either `start_ledger` or `cursor` (not both; both
return `400`). Responses include `next_cursor`; request the next page with
`?cursor=<next_cursor>&limit=...` and repeat until `events` is empty.

## Test / lint

```bash
pytest
ruff check . && ruff format --check .
```

## Configuration

Environment variables use the `STELLAR_AI_` prefix:

| Variable | Default | Purpose |
| --- | --- | --- |
| `STELLAR_AI_DEFAULT_NETWORK` | `testnet` | Network used when none is given. |
| `STELLAR_AI_LLM_PROVIDER` | `static` | LLM provider (`static` ships built in). |
| `STELLAR_AI_HORIZON_URL` | per-network | Override the Horizon endpoint. |
| `STELLAR_AI_SOROBAN_RPC_URL` | per-network | Override the Soroban RPC endpoint. |
| `STELLAR_AI_REQUEST_TIMEOUT` | `10` | Outbound request timeout (seconds). |
| `STELLAR_AI_WHALE_ASSET` | `XLM` | Asset scanned by `/api/v1/analyze` (`XLM` or `CODE:ISSUER`). |
| `STELLAR_AI_WHALE_THRESHOLD` | `100000` | Amount at or above which a transfer is a whale alert. |
| `STELLAR_AI_PAYMENT_LIMIT` | `50` | Recent payments scanned per analysis (1-200). |
