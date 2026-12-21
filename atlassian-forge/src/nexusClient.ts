export interface NexusJsonOptions {
  url: string;
  headers: Record<string, string>;
  body: string;
  timeoutMs?: number;
  fetchImpl?: typeof fetch;
}

export type NexusJsonResult =
  | { ok: true; data: unknown }
  | { ok: false; code: string; message: string; status?: number };

/**
 * Server-to-server Nexus JSON call with a hard timeout and explicit handling for
 * unavailable backends, non-2xx responses, timeouts, and invalid JSON.
 */
export async function callNexusJson(
  options: NexusJsonOptions,
): Promise<NexusJsonResult> {
  const { url, headers, body, timeoutMs = 60_000, fetchImpl = fetch } = options;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  try {
    const response = await fetchImpl(url, {
      method: "POST",
      headers,
      body,
      signal: controller.signal,
    });

    if (!response.ok) {
      const detail = await response.text().catch(() => "");
      return {
        ok: false,
        code: "NEXUS_REQUEST_ERROR",
        message: `Nexus backend request failed (${response.status})${detail ? `: ${detail}` : ""}`,
        status: response.status,
      };
    }

    try {
      return { ok: true, data: await response.json() };
    } catch {
      return {
        ok: false,
        code: "INVALID_RESPONSE",
        message: "Nexus backend returned invalid JSON.",
      };
    }
  } catch (error) {
    const anyError = error as { name?: string; message?: string };
    if (anyError.name === "AbortError") {
      return {
        ok: false,
        code: "TIMEOUT_ERROR",
        message: "Nexus backend request timed out.",
      };
    }
    return {
      ok: false,
      code: "NETWORK_ERROR",
      message: "Nexus backend is unavailable.",
    };
  } finally {
    clearTimeout(timer);
  }
}