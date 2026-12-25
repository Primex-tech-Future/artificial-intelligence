import { describe, expect, it, vi } from "vitest";

import { AiClient, AiClientError } from "../src/index.js";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function clientWith(fetchImpl: typeof fetch): AiClient {
  return new AiClient("http://localhost:8000/", { fetch: fetchImpl });
}

describe("AiClient", () => {
  it("strips trailing slashes from the base URL", () => {
    const client = clientWith(vi.fn() as unknown as typeof fetch);
    expect(client.baseUrl).toBe("http://localhost:8000");
  });

  it("GETs /health", async () => {
    const fetchMock = vi.fn(async (_url: string, _init?: RequestInit) =>
      jsonResponse({ status: "ok", app: "stellar-ai", provider: "static" }),
    );
    const client = clientWith(fetchMock as unknown as typeof fetch);

    const health = await client.health();

    expect(health.status).toBe("ok");
    expect(fetchMock.mock.calls[0]?.[0]).toBe("http://localhost:8000/health");
  });

  it("builds the network query string", async () => {
    const fetchMock = vi.fn(async (_url: string, _init?: RequestInit) =>
      jsonResponse({ network: "testnet", healthy: true }),
    );
    const client = clientWith(fetchMock as unknown as typeof fetch);

    const status = await client.networkStatus("testnet");

    expect(status.network).toBe("testnet");
    expect(fetchMock.mock.calls[0]?.[0]).toBe(
      "http://localhost:8000/api/v1/network/status?network=testnet",
    );
  });

  it("POSTs chat requests as JSON", async () => {
    const fetchMock = vi.fn(async (_url: string, _init?: RequestInit) =>
      jsonResponse({
        answer: "yes",
        metrics: { network: "testnet", healthy: true },
        provider: "static",
      }),
    );
    const client = clientWith(fetchMock as unknown as typeof fetch);

    const reply = await client.chat({ message: "hello", network: "testnet" });

    expect(reply.answer).toBe("yes");
    const call = fetchMock.mock.calls[0];
    expect(call?.[0]).toBe("http://localhost:8000/api/v1/chat");
    expect(call?.[1]?.method).toBe("POST");
    expect(JSON.parse(String(call?.[1]?.body))).toEqual({
      message: "hello",
      network: "testnet",
    });
  });

  it("throws AiClientError on a non-2xx response", async () => {
    const fetchMock = vi.fn(async (_url: string, _init?: RequestInit) =>
      jsonResponse({ detail: "rpc unreachable" }, 502),
    );
    const client = clientWith(fetchMock as unknown as typeof fetch);

    await expect(client.networkStatus("testnet")).rejects.toBeInstanceOf(AiClientError);
  });

  it("sends a bearer token when an apiKey is configured", async () => {
    const fetchMock = vi.fn(async (_url: string, _init?: RequestInit) =>
      jsonResponse({ status: "ok", app: "stellar-ai", provider: "static" }),
    );
    const client = new AiClient("http://localhost:8000", {
      fetch: fetchMock as unknown as typeof fetch,
      apiKey: "secret-key",
    });

    await client.health();

    const headers = fetchMock.mock.calls[0]?.[1]?.headers as Headers;
    expect(headers.get("authorization")).toBe("Bearer secret-key");
  });

  it("surfaces non-JSON error bodies instead of throwing SyntaxError", async () => {
    const fetchMock = vi.fn(
      async (_url: string, _init?: RequestInit) =>
        new Response("upstream unavailable", { status: 503 }),
    );
    const client = clientWith(fetchMock as unknown as typeof fetch);

    await expect(client.health()).rejects.toMatchObject({
      name: "AiClientError",
      status: 503,
      body: "upstream unavailable",
    });
  });

  it("POSTs analyze requests", async () => {
    const fetchMock = vi.fn(async (_url: string, _init?: RequestInit) =>
      jsonResponse({
        summary: "testnet is healthy",
        metrics: { network: "testnet", healthy: true },
        provider: "static",
      }),
    );
    const client = clientWith(fetchMock as unknown as typeof fetch);

    const analysis = await client.analyze({ network: "testnet" });

    expect(analysis.summary).toContain("healthy");
    expect(fetchMock.mock.calls[0]?.[0]).toBe("http://localhost:8000/api/v1/analyze");
  });

  it("passes whale options and returns payment alerts", async () => {
    const fetchMock = vi.fn(async (_url: string, _init?: RequestInit) =>
      jsonResponse({
        summary: "testnet is healthy. Detected 1 whale transfer.",
        metrics: { network: "testnet", healthy: true },
        provider: "static",
        payments: {
          network: "testnet",
          asset: "XLM",
          threshold: 100,
          limit: 10,
          payments_scanned: 10,
          matching_payments: 4,
          whale_count: 1,
          total_volume: 500,
          alerts: [{ amount: 250, asset: "XLM", transaction_hash: "tx" }],
        },
        alerts: [{ amount: 250, asset: "XLM", transaction_hash: "tx" }],
      }),
    );
    const client = clientWith(fetchMock as unknown as typeof fetch);

    const request = {
      network: "testnet",
      asset: "XLM",
      whale_threshold: 100,
      payment_limit: 10,
    };
    const analysis = await client.analyze(request);

    expect(analysis.payments?.whale_count).toBe(1);
    expect(analysis.alerts?.[0]?.amount).toBe(250);
    const call = fetchMock.mock.calls[0];
    expect(JSON.parse(String(call?.[1]?.body))).toEqual(request);
  });

  it("POSTs readContractView requests and decodes results", async () => {
    const contractId = "CDLZFC3SYJYDZT7K67VZ75HPJVIEUVNIXF47ZG2FB2RMQQVU2HHGCYSC";
    const fetchMock = vi.fn(async (_url: string, _init?: RequestInit) =>
      jsonResponse({
        contract_id: contractId,
        function_name: "balance",
        network: "testnet",
        result: 4200,
        latest_ledger: 120,
      }),
    );
    const client = clientWith(fetchMock as unknown as typeof fetch);
    const res = await client.readContractView(contractId, {
      function_name: "balance",
      args: ["GAAZI4TCR3TY5OJHCTJC2A4QSY6CJWJH5IAJTGKIN2ER7LBNVKOCCWN7"],
    });
    expect(res.result).toBe(4200);
    expect(fetchMock.mock.calls[0]?.[0]).toBe(
      `http://localhost:8000/api/v1/contracts/${contractId}/view`,
    );
  });
});
