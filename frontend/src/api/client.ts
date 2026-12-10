export interface ProblemDetails {
  type: string;
  title: string;
  status: number;
  detail: string;
  request_id?: string | null;
}

export class ApiError extends Error {
  public readonly status: number;
  public readonly problem?: ProblemDetails;

  constructor(message: string, status: number, problem?: ProblemDetails) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.problem = problem;
  }
}

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL as string | undefined;

export function getApiBaseUrl(): string {
  if (!API_BASE_URL && import.meta.env.PROD) {
    throw new Error("Missing required environment variable: VITE_API_BASE_URL");
  }
  return (API_BASE_URL ?? "").replace(/\/$/, "");
}

const DEFAULT_TIMEOUT_MS = 8_000;
const MAX_RETRIES = 2;

export async function apiFetch<T>(
  path: string,
  options: RequestInit & { timeoutMs?: number } = {}
): Promise<T> {
  const url = `${getApiBaseUrl()}${path}`;
  const timeoutMs = options.timeoutMs ?? DEFAULT_TIMEOUT_MS;

  for (let attempt = 0; attempt <= MAX_RETRIES; attempt++) {
    const controller = new AbortController();
    const timer = window.setTimeout(() => controller.abort(), timeoutMs);

    try {
      const response = await fetch(url, {
        ...options,
        signal: controller.signal,
        headers: {
          Accept: "application/json",
          ...options.headers,
        },
      });

      if (!response.ok) {
        let problem: ProblemDetails | undefined;
        try {
          problem = (await response.json()) as ProblemDetails;
        } catch {
          // Upstream returned non-JSON error body
        }
        throw new ApiError(
          problem?.detail ?? `HTTP ${response.status}`,
          response.status,
          problem
        );
      }

      return (await response.json()) as T;
    } catch (err) {
      const isLastAttempt = attempt === MAX_RETRIES;
      const isNonRetryable =
        err instanceof ApiError &&
        err.status >= 400 &&
        err.status < 500 &&
        err.status !== 429;

      if (isLastAttempt || isNonRetryable) {
        throw err;
      }

      const backoffMs = 300 * 2 ** attempt;
      await new Promise((resolve) => window.setTimeout(resolve, backoffMs));
    } finally {
      window.clearTimeout(timer);
    }
  }

  throw new ApiError("Request failed after retries", 503);
}