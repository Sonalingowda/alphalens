import "server-only";

import type {
  DashboardBundle,
  DashboardDataResult,
  DashboardSnapshot,
  HealthResponse,
  MetricsResponse,
  ModelResponse,
  ResourceResponse,
  ApiEnvelope,
  ApiResult,
  LiveMarketSnapshot,
  MvpHealth,
  OpportunityDetail,
  AssessmentDetailResponse,
  OpportunityFilters,
  OpportunityPage,
  OpportunityView,
  LocalRuntimeStatus,
  ReadinessResponse,
} from "@/lib/types";

const DEFAULT_API_BASE_URL = "http://127.0.0.1:8000";

class ApiHttpError extends Error {
  constructor(
    public readonly status: number,
    public readonly errorCode: string | null,
  ) {
    super(`API request failed with status ${status}.`);
    this.name = "ApiHttpError";
  }
}

export function apiBaseUrl(): string {
  return (
    process.env.ALPHALENS_API_BASE_URL ?? DEFAULT_API_BASE_URL
  ).replace(/\/$/, "");
}

async function request<T>(path: string): Promise<T> {
  const response = await fetch(`${apiBaseUrl()}${path}`, {
    cache: "no-store",
    headers: {
      Accept: "application/json",
    },
    signal: AbortSignal.timeout(5_000),
  });
  if (!response.ok) {
    let errorCode: string | null = null;
    try {
      const payload = (await response.json()) as { error?: { code?: unknown } };
      if (typeof payload.error?.code === "string") {
        errorCode = payload.error.code;
      }
    } catch {
      // The status remains sufficient for transport failures without JSON.
    }
    throw new ApiHttpError(response.status, errorCode);
  }
  return (await response.json()) as T;
}

function isApiEnvelope<T>(value: unknown): value is ApiEnvelope<T> {
  return (
    typeof value === "object" &&
    value !== null &&
    "contract_version" in value &&
    "data" in value &&
    "response_hash" in value
  );
}

async function requestEnvelope<T>(path: string): Promise<ApiResult<T>> {
  try {
    const envelope = await request<unknown>(path);
    if (isApiEnvelope<T>(envelope)) {
      return {
        ok: true,
        data: envelope.data,
        responseHash: envelope.response_hash,
      };
    }

    return {
      ok: true,
      data: envelope as T,
      responseHash: "",
    };
  } catch (error) {
    return {
      ok: false,
      error:
        error instanceof Error ? error.message : "AlphaLens API is unavailable.",
      status: error instanceof ApiHttpError ? error.status : undefined,
      errorCode: error instanceof ApiHttpError ? error.errorCode : null,
    };
  }
}

function queryString(values: Record<string, string | undefined>): string {
  const parameters = new URLSearchParams();
  Object.entries(values).forEach(([key, value]) => {
    if (value) parameters.set(key, value);
  });
  return parameters.toString();
}

export function getMvpHealth(): Promise<ApiResult<MvpHealth>> {
  return requestEnvelope<MvpHealth>("/health");
}

export function getReadiness(): Promise<ApiResult<ReadinessResponse>> {
  return requestEnvelope<ReadinessResponse>("/health/readiness");
}

export function getLocalRuntimeStatus(): Promise<ApiResult<LocalRuntimeStatus>> {
  return requestEnvelope<LocalRuntimeStatus>("/api/v1/local-runtime/status");
}

export function getResearchStatus(): Promise<ApiResult<ResearchStatus>> {
  return requestEnvelope<ResearchStatus>("/api/v1/research/status");
}

export function getLiveMarket(
  instrument = "BTCUSDT",
  timeframe = "5m",
): Promise<ApiResult<LiveMarketSnapshot>> {
  const query = queryString({ instrument, timeframe });
  return requestEnvelope<LiveMarketSnapshot>(`/markets/live?${query}`);
}

export function getOpportunities(
  filters: OpportunityFilters,
  asOf: string = new Date().toISOString(),
  view: OpportunityView = "active",
): Promise<ApiResult<OpportunityPage>> {
  const query = queryString({
    as_of: asOf,
    instrument: filters.instrument,
    timeframe: filters.timeframe,
    stance: filters.stance,
    search: filters.search,
    view,
  });
  return requestEnvelope<OpportunityPage>(`/api/v1/opportunities?${query}`);
}

export function getOpportunityDetail(
  opportunityId: string,
  asOf: string = new Date().toISOString(),
): Promise<ApiResult<OpportunityDetail>> {
  const query = `?${queryString({ as_of: asOf })}`;
  return requestEnvelope<OpportunityDetail>(
    `/api/v1/opportunities/${encodeURIComponent(opportunityId)}${query}`,
  );
}

export function getAssessmentDetail(
  opportunityId: string,
  asOf?: string,
): Promise<ApiResult<AssessmentDetailResponse>> {
  const query = queryString({ as_of: asOf });
  return requestEnvelope<AssessmentDetailResponse>(
    `/api/v1/opportunities/assessments/${encodeURIComponent(opportunityId)}${query ? `?${query}` : ""}`,
  );
}

export async function getDashboardBundle(): Promise<DashboardDataResult> {
  try {
    const [dashboard, health, model, metrics, resources] = await Promise.all([
      request<DashboardSnapshot>("/api/v1/dashboard"),
      request<HealthResponse>("/api/v1/health"),
      request<ModelResponse>("/api/v1/model"),
      request<MetricsResponse>("/api/v1/metrics"),
      request<ResourceResponse>("/api/v1/resources"),
    ]);
    const data: DashboardBundle = {
      dashboard,
      health,
      model,
      metrics,
      resources,
    };
    return { ok: true, data };
  } catch (error) {
    return {
      ok: false,
      error:
        error instanceof Error
          ? error.message
          : "Live Prediction API is unavailable.",
    };
  }
}
