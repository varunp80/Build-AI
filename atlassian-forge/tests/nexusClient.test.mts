import { test } from "node:test";
import assert from "node:assert/strict";
import { callNexusJson } from "../src/nexusClient.ts";

const url = "https://backend.example/api/v1/jira/recommendation";

test("callNexusJson posts the request and returns parsed JSON", async () => {
  const calls: Array<{ url: string; init: RequestInit }> = [];
  const fetchImpl = (async (input: string | URL | Request, init?: RequestInit) => {
    calls.push({ url: String(input), init: init ?? {} });
    return new Response(JSON.stringify({ ok: true }), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  }) as unknown as typeof fetch;

  const result = await callNexusJson({
    url,
    headers: { Authorization: "Bearer secret" },
    body: JSON.stringify({ jiraSite: "https://example.atlassian.net" }),
    timeoutMs: 1000,
    fetchImpl,
  });

  assert.equal(result.ok, true);
  assert.deepEqual(result.data, { ok: true });
  assert.equal(calls.length, 1);
  assert.equal(calls[0].url, url);
  assert.equal(calls[0].init.method, "POST");
  assert.equal((calls[0].init.headers as Record<string, string>).Authorization, "Bearer secret");
  assert.deepEqual(JSON.parse(String(calls[0].init.body)), {
    jiraSite: "https://example.atlassian.net",
  });
});

test("callNexusJson surfaces non-2xx responses with status", async () => {
  const fetchImpl = (async () =>
    new Response(JSON.stringify({ detail: "unauthorized" }), {
      status: 401,
      headers: { "Content-Type": "application/json" },
    })) as unknown as typeof fetch;

  const result = await callNexusJson({
    url,
    headers: {},
    body: "{}",
    timeoutMs: 1000,
    fetchImpl,
  });

  assert.equal(result.ok, false);
  assert.equal(result.code, "NEXUS_REQUEST_ERROR");
  assert.equal(result.status, 401);
  assert.match(result.message, /401/);
});

test("callNexusJson rejects invalid JSON", async () => {
  const fetchImpl = (async () => new Response("not json", { status: 200 })) as unknown as typeof fetch;

  const result = await callNexusJson({
    url,
    headers: {},
    body: "{}",
    timeoutMs: 1000,
    fetchImpl,
  });

  assert.equal(result.ok, false);
  assert.equal(result.code, "INVALID_RESPONSE");
});

test("callNexusJson maps network failures", async () => {
  const fetchImpl = (async () => {
    throw new TypeError("fetch failed");
  }) as unknown as typeof fetch;

  const result = await callNexusJson({
    url,
    headers: {},
    body: "{}",
    timeoutMs: 1000,
    fetchImpl,
  });

  assert.equal(result.ok, false);
  assert.equal(result.code, "NETWORK_ERROR");
});

test("callNexusJson maps aborts to TIMEOUT_ERROR", async () => {
  const fetchImpl = ((
    _input: string | URL | Request,
    init?: RequestInit,
  ) =>
    new Promise<Response>((_resolve, reject) => {
      init?.signal?.addEventListener("abort", () =>
        reject(new DOMException("The operation was aborted.", "AbortError")),
      );
    })) as unknown as typeof fetch;

  const result = await callNexusJson({
    url,
    headers: {},
    body: "{}",
    timeoutMs: 10,
    fetchImpl,
  });

  assert.equal(result.ok, false);
  assert.equal(result.code, "TIMEOUT_ERROR");
});