# Roadmap

The detailed plan lives in [`docs/roadmap.md`](docs/roadmap.md). This file is the
short, top-level view. Each phase lists an outcome, not a date.

## Phase 1 — Framework (done)

A working end-to-end path: FastAPI service, Stellar clients, a pluggable LLM
provider with a deterministic stub, a typed TypeScript SDK, tests, and CI.

- [x] Monorepo layout (Python service + TypeScript SDK)
- [x] FastAPI routes: `/health`, `/ready`, `/api/v1/network/status`,
  `/api/v1/contracts/{id}/events`, `/api/v1/analyze`, `/api/v1/chat`
- [x] Horizon and Soroban RPC clients + XDR event decoding
- [x] Pluggable LLM provider with a deterministic `static` stub
- [x] Python 3.11/3.12 + TypeScript CI with a 90% Python coverage gate

## Phase 2 — Model providers

- [x] OpenAI-compatible HTTP provider (OpenAI and local gateways)
- [ ] Native Anthropic provider ([#2](https://github.com/Primex-tech-Future/artificial-intelligence/issues/2))
- [ ] Streaming responses and provider fallback ([#5](https://github.com/Primex-tech-Future/artificial-intelligence/issues/5), [#6](https://github.com/Primex-tech-Future/artificial-intelligence/issues/6))
- [ ] Prompt templates and token/cost accounting ([#7](https://github.com/Primex-tech-Future/artificial-intelligence/issues/7))

## Phase 3 — Deeper Stellar/Soroban intelligence

- [x] Contract-event decoding and whale-transfer alerts
- [x] Ledger anomaly flags
- [ ] Anomalous contract-event rates and decode-failure detection ([#53](https://github.com/Primex-tech-Future/artificial-intelligence/issues/53))
- [ ] Decode events with the contract spec ([#51](https://github.com/Primex-tech-Future/artificial-intelligence/issues/51))
- [ ] Account/asset activity digests and historical retrieval ([#15](https://github.com/Primex-tech-Future/artificial-intelligence/issues/15), [#24](https://github.com/Primex-tech-Future/artificial-intelligence/issues/24))

## Phase 4 — Product surface

- [x] Bearer-key auth and sliding-window rate limiting
- [ ] Published TypeScript package ([#35](https://github.com/Primex-tech-Future/artificial-intelligence/issues/35))
- [ ] React hooks and streaming chat in the SDK ([#38](https://github.com/Primex-tech-Future/artificial-intelligence/issues/38), [#36](https://github.com/Primex-tech-Future/artificial-intelligence/issues/36))
- [ ] Web dashboard

## How to get involved

1. Read [`CONTRIBUTING.md`](CONTRIBUTING.md) and [`docs/roadmap.md`](docs/roadmap.md).
2. Browse issues labelled [`good first issue`](https://github.com/Primex-tech-Future/artificial-intelligence/labels/good%20first%20issue) or `Stellar Wave`.
3. Comment on the issue you want and wait to be assigned before opening a PR.
