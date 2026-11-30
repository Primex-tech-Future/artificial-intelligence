# Drips Wave submission readiness

## Repository

- **Repository:** `Primex-tech-Future/artificial-intelligence`
- **Default branch:** `main`
- **License:** MIT
- **Program:** Stellar Wave (Drips)

## What this project is (scope)

A toolkit for adding AI features on top of **Stellar / Soroban** data. It is a
monorepo with two parts:

- **`python/`** — `stellar-ai`, a FastAPI service and agent core. It reads
  Stellar Horizon and Soroban RPC data and produces LLM-powered analysis:
  network health, contract-event decoding, whale-transfer alerts, ledger anomaly
  flags, and natural-language Q&A.
- **`typescript/`** — `@primex-tech-future/ai-client`, a typed client/SDK for the
  service.

LLM access is pluggable. Two providers ship today: a deterministic offline
`static` stub (used by tests and CI) and an `openai` provider that talks to any
OpenAI-compatible `/chat/completions` endpoint.

### In scope for a Wave

- Python service: analyzers, agent loop, providers, rate limiting, error
  envelope, and observability.
- Stellar/Soroban data: Horizon and Soroban RPC clients, XDR/event decoding, and
  anomaly detection.
- TypeScript SDK: typed client surface, retries/timeouts, streaming, and tests.
- Documentation, examples, and CI improvements that are genuinely Wave-sized.

### Out of scope (non-goals)

- A hosted SaaS or billing.
- Training foundation models.
- Trading, signing, or custody of funds — the service is read-only against
  Stellar and never holds keys.

## Maintenance evidence

- **CI** (`.github/workflows/ci.yml`): Python 3.11/3.12 matrix with `ruff`
  lint + format, `pytest` with a **90% coverage gate**, a TypeScript typecheck /
  build / test job, a security job (`pip-audit`, `bandit`, secret scan), and a
  Docker build.
- **Security** (`.github/workflows/security.yml`): secret scan, dependency
  review on PRs, and CodeQL for Python and TypeScript.
- **Community files:** `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md`,
  issue templates, pull request template, `CODEOWNERS`, Dependabot, and
  `.editorconfig`.
- **Documentation:** `docs/architecture.md`, `docs/errors.md`, `docs/roadmap.md`,
  plus `RELEASING.md`.
- **Living backlog:** GitHub issues labelled `area:` and `complexity:` with a
  curated set of `good first issue` entry points.

## Wave issue plan

Issues are written with motivation, scope, acceptance criteria, and a
verification command. Complexity is labelled `complexity: easy`,
`complexity: medium`, or `complexity: hard`.

- `good first issue` marks genuine entry points (ADRs, a getting-started
  tutorial, SDK retries/timeouts, SDK test coverage, pagination).
- `area:` labels route work: `area: providers`, `area: agents`,
  `area: intelligence`, `area: data`, `area: api`, `area: typescript`,
  `area: docs`, `area: security`.
- Assignment is required before starting; one issue per pull request.

## Before submitting

- Link this file in the Drips Wave application.
- Keep CI green on `main` (the 90% coverage gate is real — do not merge red).
- Keep the `good first issue` set accurate; close or relabel anything already
  implemented.
- Decide the npm scope before publishing `typescript/` (see issue
  [#35](https://github.com/Primex-tech-Future/artificial-intelligence/issues/35)).
