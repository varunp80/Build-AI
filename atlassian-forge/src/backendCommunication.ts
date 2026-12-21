// Nexus Cycle AI Forge Backend Communication
// Handles secure HTTP communication between Forge app and Nexus Cycle AI backend.
//
// Important: This module runs within the Forge runtime. The backend URL
// is configured per environment viaforge deploy --env BACKEND_EGRESS_URL
// or Forge KVS. Forge environment variables are NOT directly accessible
// to Custom UI frontend code - configuration is managed at deployment time.
//
// All outbound HTTP requests must have corresponding egress permissions
// declared in manifest.yml (permissions.external).

// Backend URL configured per environment:
// - forge deploy --env BACKEND_EGRESS_URL=<backend-url>
// - forge kvs set backend_url <backend-url>
// The URL is read from process.env.BACKEND_EGRESS_URL at module load time.
// If not configured, BACKEND_BASE_URL will be empty and the integration
// will show "Configuration required" status.

// Base backend URL - read from environment variable set during Forge deployment
// See: .env.example and manifest.yml permissions.external section
const BACKEND_BASE_URL = process.env.BACKEND_EGRESS_URL || "";

if (!BACKEND_BASE_URL) {
  console.warn(
    "Nexus Cycle AI: Backend URL not configured. " +
    "Set BACKEND_EGRESS_URL during Forge app installation via:" +
    " \n  forge deploy --env BACKEND_EGRESS_URL=<backend-url>" +
    "\nOr via Forge KVS: forge kvs set backend_url <backend-url>"
  );
}

/**
 * Options for backend API calls.
 */
export interface BackendCallOptions {
  /** Timeout in milliseconds (default: 30000) */
  timeoutMs?: number;
  /** Additional headers to include */
  headers?: Record<string, string>;
  /** Whether to throw on non-2xx responses (default: true) */
  throwOnError?: boolean;
  /** Custom error message prefix */
  errorPrefix?: string;
}

/**
 * Result of a backend API call.
 */
export interface BackendCallResult<T> {
  /** Whether the call was successful */
  success: boolean;
  /** Parsed response data, if successful */
  data?: T;
  /** HTTP status code */
  status: number;
  /** Error information, if unsuccessful */
  error?: {
    code: string;
    message: string;
    /** Raw response body */
    raw?: unknown;
  };
}

/**
 * Make a secured API call to the Nexus Cycle AI backend.
 *
 * This function enforces:
 * - Timeout handling via AbortController
 * - Response validation (expects JSON with specific schema)
 * - Error handling with appropriate error codes
 * - Authentication boundaries (no credentials in request)
 * - Egress permission compliance (Forge runtime)
 *
 * @param endpoint The API endpoint relative to the base URL
 * @param options Call options
 * @returns Promise with BackendCallResult
 */
export async function callBackendApi<T>(
  endpoint: string,
  options: BackendCallOptions = {}
): Promise<BackendCallResult<T>> {
  const timeoutMs = options.timeoutMs ?? 30000;
  const throwOnError = options.throwOnError ?? true;
  const errorPrefix = options.errorPrefix ?? "Backend API call";

  if (!BACKEND_BASE_URL) {
    return {
      success: false,
      status: 0,
      error: {
        code: "CONFIGURATION_ERROR",
        message: "Backend base URL not configured. " +
          "Configure BACKEND_EGRESS_URL during Forge app installation." +
          " \n  forge deploy --env BACKEND_EGRESS_URL=<backend-url>" +
          "\nOr via Forge KVS: forge kvs set backend_url <backend-url>",
      },
    };
  }

  const url = new URL(endpoint, BACKEND_BASE_URL).toString();

  try {
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), timeoutMs);

    const response = await fetch(url, {
      method: "GET", // POST/PUT/DELETE as needed per endpoint
      headers: {
        "Accept": "application/json",
        ...(options.headers ?? {}),
      },
      // NOTE: No credentials included - Forge manages authentication
      // The backend should authenticate using the Forge runtime context
      // (asUser()/asApp()) or OAuth 2.1 token exchange
      signal: controller.signal,
    });

    clearTimeout(timeoutId);

    // Response validation
    const status = response.status;

    if (!response.ok) {
      let rawBody: unknown = null;

      try {
        rawBody = await response.clone().text();
      } catch {
        rawBody = "Unknown error response";
      }

      const errorResult: BackendCallResult<T> = {
        success: false,
        status,
        error: {
          code: `HTTP_${status}`,
          message: `${errorPrefix} failed with status ${status}`,
          raw: rawBody instanceof Error ? rawBody.message : rawBody,
        },
      };

      if (throwOnError) {
        throw errorResult;
      }

      return errorResult;
    }

    // Successful response - attempt to parse JSON
    let data: T;
    try {
      data = (await response.json()) as T;
    } catch (parseError) {
      return {
        success: false,
        status,
        error: {
          code: "JSON_PARSE_ERROR",
          message: `${errorPrefix} failed to parse JSON response`,
          raw: parseError,
        },
      };
    }

    return {
      success: true,
      data,
      status,
    };

  } catch (error) {
    // Handle abort (timeout) and other fetch errors
    if (error instanceof Error && error.name === "AbortError") {
      return {
        success: false,
        status: 0,
        error: {
          code: "TIMEOUT_ERROR",
          message: `${errorPrefix} request timed out after ${timeoutMs}ms`,
          raw: error,
        },
      };
    }

    // Handle fetch failures (network errors, etc.)
    console.error("Nexus Forge backend communication error:", error);

    return {
      success: false,
      status: 0,
      error: {
        code: "NETWORK_ERROR",
        message: `${errorPrefix} request failed`,
        raw: error,
      },
    };
  }
}

/**
 * Check if the backend is healthy by hitting the /health endpoint.
 *
 * @param customTimeoutMs Optional custom timeout in milliseconds
 * @returns Promise with whether the backend is healthy and the response data
 */
export async function checkBackendHealth(
  customTimeoutMs?: number
): Promise<{
    healthy: boolean;
    status: number;
    data?: unknown;
    error?: {
      code: string;
      message: string;
    }
  }> {
  return callBackendApi<unknown>("/api/v1/health", {
    timeoutMs: customTimeoutMs ?? 10000,
    throwOnError: false,
  }).then((result) => {
    if (result.success && result.data) {
      return {
        healthy: true,
        status: result.status,
        data: result.data,
      };
    }
    return {
      healthy: false,
      status: result.status,
      error: result.error,
    };
  });
}

/**
 * Get the current backend configuration status.
 *
 * @returns Object with backend URL status and configuration notes
 */
export function getBackendStatus(): {
  configured: boolean;
  url: string;
  note: string;
} {
  if (!BACKEND_BASE_URL) {
    return {
      configured: false,
      url: "",
      note: "Backend URL not configured. Set BACKEND_EGRESS_URL during Forge app installation." +
        " \n  forge deploy --env BACKEND_EGRESS_URL=<backend-url>" +
        "\nOr via Forge KVS: forge kvs set backend_url <backend-url>",
    };
  }
  return {
    configured: true,
    url: BACKEND_BASE_URL,
    note: "Backend URL is configured. Verify connectivity to the Nexus Cycle AI backend.",
  };
}

/**
 * Nexus Cycle AI API endpoint constants.
 *
 * These are relative endpoints appended to the BASE_BACKEND_URL.
 * All endpoints expect JSON responses and use GET method unless otherwise noted.
 */
export enum NexusApiEndpoint {
  HEALTH = "/api/v1/health",
  WORKFLOW_RUN = "/api/v1/workflows/run",
  RECOMMENDATION = "/api/v1/recommendations",
  PROJECT = "/api/v1/projects",
  WISE = "/api/v1/workspace/bootstrap",
  SEARCH = "/api/v1/evidence",
}

/**
 * Pre-built API call for common operations.
 */

/** Health check - shortcut */
export async function healthCheck(
  timeoutMs: number = 10000
): Promise<BackendCallResult<unknown>> {
  return callBackendApi<unknown>(NexusApiEndpoint.HEALTH, { timeoutMs });
}

// Export for use in custom UI and other modules
// Note: NexusApiEndpoint, checkBackendHealth and getBackendStatus are already
// exported via their declaration; only BACKEND_BASE_URL needs re-export.
export { BACKEND_BASE_URL };