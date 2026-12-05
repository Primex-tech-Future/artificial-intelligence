# Drips Wave submission readiness — Artificial Intelligence (Stellar intelligence service + SDK)

A Stellar-focused AI service and Python/TypeScript SDKs: it ingests Horizon and
Soroban RPC data, exposes an OpenAI-compatible analysis API, and scores accounts,
assets, transactions and contracts for anomalies.

**Readiness in one line:** ready to submit. Checklist complete, service and both
SDKs run end-to-end with deterministic tests, and a curated set of unassigned
`Stellar Wave` issues is in place.

## Why this fits the Drip / Stellar Wave maintainer program

- **Stellar-native problem set.** Horizon/Soroban ingestion, decode, anomaly
  detection and SEP monitoring are real, scoped tasks.
- **Deterministic core.** An offline `static` provider keeps tests and CI
  hermetic; the `openai` provider is optional.
- **Two SDK languages.** Python and TypeScript give contributors a choice of
  surface without a large blast radius.

## What is already in place

- README, LICENSE, SECURITY, CODE_OF_CONDUCT, CONTRIBUTING, ROADMAP, CHANGELOG,
  CODEOWNERS, `.editorconfig`, `.gitignore`, Dependabot, CI/security workflows.
- Bug/feature issue templates and a PR template.
- Working service, Python SDK, TypeScript SDK, and a test suite in CI.
- `good first issue`, `help wanted`, `complexity:` and `area:` labels.

## Gaps (and how this plan closes them)

- **Wave label** — the `Stellar Wave` label is added and applied to the curated
  issues below.
- **TypeScript SDK install** — the docs no longer claim an npm release; they
  point to a local build and to [#35](https://github.com/Primex-tech-Future/artificial-intelligence/issues/35)
  for publishing.
- **Stellar framing** — README "Why Stellar" section and a "Wave contributors:
  start here" pointer.

## Wave issue plan

Curated issues labelled `Stellar Wave`:

- **Good first issue**
  - [#49](https://github.com/Primex-tech-Future/artificial-intelligence/issues/49)
    — Add a getting-started tutorial (`area: docs`, easy)
  - [#52](https://github.com/Primex-tech-Future/artificial-intelligence/issues/52)
    — Cursor pagination for the contract-events endpoint (`area: api`)
  - [#37](https://github.com/Primex-tech-Future/artificial-intelligence/issues/37)
    — Retries and timeouts for `AiClient` (`area: typescript`, easy)
- **Stellar intelligence**
  - [#53](https://github.com/Primex-tech-Future/artificial-intelligence/issues/53)
    — Detect anomalous contract-event rates and decode failures
  - [#20](https://github.com/Primex-tech-Future/artificial-intelligence/issues/20)
    — Monitor SEP-1 and SEP-10 endpoints
  - [#51](https://github.com/Primex-tech-Future/artificial-intelligence/issues/51)
    — Decode contract events using the contract spec
- **SDK**
  - [#39](https://github.com/Primex-tech-Future/artificial-intelligence/issues/39)
    — Raise TypeScript SDK test coverage

The TypeScript SDK is not yet published to npm; publishing is tracked in
[#35](https://github.com/Primex-tech-Future/artificial-intelligence/issues/35) and
is intentionally kept out of the beginner Wave set.

## Maintainer commitments

- New issues triaged and labelled within **2 business days**.
- Pull requests get a first review within **3 business days**.
- Every Wave issue carries acceptance criteria and a verification command
  (`pytest`/`npm test` target or CI job).
- One issue per pull request; assign yourself before starting.

## Before submitting

- Confirm the `Stellar Wave` label is applied to the issues above.
- Confirm CI is green on `main` for Python and TypeScript.
- Confirm the README no longer implies a published npm package.
