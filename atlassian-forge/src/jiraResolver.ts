import {
  normalizeJiraContext,
  type NormalizedJiraContext,
} from "./jiraMapping";

export interface JiraResolverDeps {
  /** Fetch a raw Jira project (GET /rest/api/3/project/{idOrKey}) with managed user auth. */
  fetchJiraProject(projectIdOrKey: string): Promise<unknown>;
  /** Fetch raw Jira issues with bounded token pagination. */
  fetchJiraIssues(
    projectKey: string,
    maxIssues: number,
  ): Promise<{ rawIssues: unknown[]; pages: number; truncated: boolean }>;
  /** Send the normalized Jira context to the Nexus backend (server-side only). */
  callNexus(payload: {
    jiraContext: NormalizedJiraContext;
  }): Promise<unknown>;
  /** Optional legacy health check against the Nexus backend. */
  checkNexusHealth?(): Promise<unknown>;
  /** Return the configured Jira Cloud site (Forge variable). */
  getJiraSite?(): string | undefined;
}

export interface ResolverResult {
  success: boolean;
  status: number;
  data?: unknown;
  error?: { code: string; message: string; raw?: unknown };
}

function fail(
  code: string,
  message: string,
  raw?: unknown,
): ResolverResult {
  return { success: false, status: 0, error: { code, message, raw } };
}

function describeError(error: unknown): { code: string; message: string; raw?: unknown } {
  const anyError = error as { code?: string; message?: string } | null;
  return {
    code: anyError?.code ?? "RESOLVER_ERROR",
    message: anyError?.message ?? "Unknown resolver error",
    raw: error,
  };
}

/**
 * Operation dispatcher for the Forge resolver.
 * Dependency-injected so Jira/Nexus behaviour can be tested without network calls.
 */
export function createNexusResolver(deps: JiraResolverDeps) {
  return {
    async handle(operation: string, payload: any): Promise<ResolverResult> {
      try {
        if (operation === "healthCheck") {
          if (!deps.checkNexusHealth) {
            return fail("NOT_IMPLEMENTED", "healthCheck is not configured");
          }
          return { success: true, status: 200, data: await deps.checkNexusHealth() };
        }

        if (operation === "getProjectContext") {
          const projectIdOrKey = payload?.projectIdOrKey ?? payload?.projectId ?? payload?.projectKey;
          if (typeof projectIdOrKey !== "string" || projectIdOrKey.trim() === "") {
            return fail("VALIDATION_ERROR", "payload.projectIdOrKey is required");
          }
          const raw = await deps.fetchJiraProject(projectIdOrKey.trim());
          const context = normalizeJiraContext(raw, [], {
            retrievedAt: new Date().toISOString(),
            jiraSite: deps.getJiraSite?.() ?? null,
          });
          return {
            success: true,
            status: 200,
            data: {
              jiraSite: context.jiraSite,
              project: context.project,
              issueCount: 0,
              dataQuality: context.dataQuality,
              mapping: context.mapping,
            },
          };
        }

        if (operation === "getIssues") {
          const projectKey =
            payload?.projectKey ?? (payload?.project as { key?: string } | undefined)?.key;
          if (typeof projectKey !== "string" || projectKey.trim() === "") {
            return fail("VALIDATION_ERROR", "payload.projectKey is required");
          }
          const requestedMax = Number(payload?.maxIssues ?? 50);
          const maxIssues = Number.isFinite(requestedMax)
            ? Math.min(50, Math.max(1, Math.floor(requestedMax)))
            : 50;

          const projectRaw =
            payload?.project ??
            (await deps.fetchJiraProject(String(payload?.projectIdOrKey ?? projectKey)));
          const fetched = await deps.fetchJiraIssues(projectKey.trim(), maxIssues);
          const context = normalizeJiraContext(projectRaw, fetched.rawIssues, {
            retrievedAt: new Date().toISOString(),
            jiraSite: deps.getJiraSite?.() ?? null,
          });

          return {
            success: true,
            status: 200,
            data: {
              jiraSite: context.jiraSite,
              project: context.project,
              issueCount: context.issueCount,
              issues: context.issues,
              dataQuality: context.dataQuality,
              mapping: context.mapping,
              pagination: {
                pages: fetched.pages,
                truncated: fetched.truncated,
                maxIssues,
              },
            },
          };
        }

        if (operation === "runRecommendation") {
          const context = payload?.jiraContext;
          if (
            !context ||
            typeof context !== "object" ||
            !context.project ||
            !Array.isArray(context.issues)
          ) {
            return fail(
              "VALIDATION_ERROR",
              "payload.jiraContext.project and payload.jiraContext.issues are required",
            );
          }
          if (!context.jiraSite) {
            return fail(
              "CONFIGURATION_ERROR",
              "Jira site is not configured. Set JIRA_SITE via: forge variables set JIRA_SITE <jira-site>",
            );
          }
          const nexusResponse = await deps.callNexus({
            jiraContext: context as NormalizedJiraContext,
          });
          const recommendation =
            (nexusResponse as any)?.recommendation ?? nexusResponse;
          return {
            success: true,
            status: 200,
            data: {
              jiraContext: context,
              recommendation,
              nexus: nexusResponse,
            },
          };
        }

        return fail("VALIDATION_ERROR", `Unknown operation: ${operation}`);
      } catch (error) {
        const { code, message, raw } = describeError(error);
        return fail(code, message, raw);
      }
    },
  };
}

export type { NormalizedJiraContext };