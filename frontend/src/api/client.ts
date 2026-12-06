import type {
  AuthStatusResponse,
  CustomDomainRule,
  DeviceInsightsResponse,
  NetworkDevice,
  OverviewResponse,
  PiHoleSettingsStatus,
  PolicyMatrixResponse,
  QueryRecord,
} from "../types/api";

const TOKEN_STORAGE_KEY = "ncc_session_token";

export class ApiClientError extends Error {
  status: number;
  errorType?: string;

  constructor(message: string, status: number, errorType?: string) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.errorType = errorType;
  }
}

export function setStoredSessionToken(token: string | null): void {
  if (token) {
    sessionStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    sessionStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers || {});
  if (!headers.has("Accept")) {
    headers.set("Accept", "application/json");
  }
  if (init?.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const token = sessionStorage.getItem(TOKEN_STORAGE_KEY);
  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const resp = await fetch(path, {
    ...init,
    headers,
    credentials: "include",
  });

  if (resp.status === 204) {
    return {} as T;
  }

  let data: Record<string, unknown> = {};
  try {
    data = (await resp.json()) as Record<string, unknown>;
  } catch {
    // Non-JSON response
  }

  if (!resp.ok) {
    const detail =
      typeof data.detail === "string"
        ? data.detail
        : `Request failed with HTTP ${resp.status}`;
    const errorType =
      typeof data.error_type === "string" ? data.error_type : undefined;
    if (
      resp.status === 401 &&
      !errorType?.includes("PiHole") &&
      path !== "/api/v1/auth/login"
    ) {
      setStoredSessionToken(null);
    }
    throw new ApiClientError(detail, resp.status, errorType);
  }

  return data as T;
}

export const api = {
  getAuthStatus: async () => {
    const status = await apiFetch<AuthStatusResponse>("/api/v1/auth/status");
    if (!status.authenticated) {
      setStoredSessionToken(null);
    }
    return status;
  },

  completeSetup: async (payload: {
    admin_password: string;
    pihole_base_url: string;
    pihole_password: string;
    demo_mode?: boolean;
  }) => {
    const res = await apiFetch<{
      authenticated: boolean;
      token: string;
      pihole_configured: boolean;
      demo_mode?: boolean;
    }>("/api/v1/auth/setup", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    setStoredSessionToken(res.token);
    return res;
  },

  login: async (admin_password: string) => {
    setStoredSessionToken(null);
    const res = await apiFetch<{
      authenticated: boolean;
      token: string;
      pihole_configured: boolean;
      demo_mode?: boolean;
    }>("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({ admin_password }),
    });
    setStoredSessionToken(res.token);
    return res;
  },

  logout: async () => {
    await apiFetch<{ authenticated: boolean }>("/api/v1/auth/logout", {
      method: "POST",
    });
    setStoredSessionToken(null);
  },

  getOverview: () => apiFetch<OverviewResponse>("/api/v1/overview"),

  setGlobalPiHoleBlocking: (enabled: boolean, timer_seconds?: number | null) =>
    apiFetch<{ blocking: string; timer?: number | null }>(
      "/api/v1/overview/pihole-blocking",
      {
        method: "POST",
        body: JSON.stringify({ enabled, timer_seconds: timer_seconds ?? null }),
      }
    ),

  listDevices: () =>
    apiFetch<{
      devices: NetworkDevice[];
      profile_counts: Record<string, number>;
      global_blocked_services: string[];
    }>("/api/v1/devices"),

  updateDeviceProfile: (
    deviceKey: string,
    payload: {
      display_name: string;
      profile_tag: string;
      device_type: string;
      owner_name: string;
      notes: string;
    }
  ) =>
    apiFetch<{ profile: Record<string, unknown> }>(
      `/api/v1/devices/${encodeURIComponent(deviceKey)}/profile`,
      {
        method: "PUT",
        body: JSON.stringify(payload),
      }
    ),

  getDeviceInsights: (deviceKey: string) =>
    apiFetch<DeviceInsightsResponse>(
      `/api/v1/devices/${encodeURIComponent(deviceKey)}/insights`
    ),

  setDeviceInternet: (
    deviceKey: string,
    payload: {
      blocked: boolean;
      duration_minutes?: number | null;
      until_tomorrow_morning?: boolean;
      reason?: string;
    }
  ) =>
    apiFetch<{
      device_key: string;
      internet_blocked: boolean;
      paused_until: number | null;
    }>(`/api/v1/policies/devices/${encodeURIComponent(deviceKey)}/internet`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  setBulkInternet: (payload: {
    scope: "profile" | "devices" | "all_paused";
    blocked: boolean;
    profile_tag?: string;
    device_keys?: string[];
    duration_minutes?: number | null;
    until_tomorrow_morning?: boolean;
    reason?: string;
  }) =>
    apiFetch<{
      scope: string;
      blocked: boolean;
      updated_devices: string[];
      count: number;
    }>("/api/v1/policies/bulk-internet", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getPolicyMatrix: () =>
    apiFetch<PolicyMatrixResponse>("/api/v1/policies/matrix"),

  setServicePolicy: (payload: {
    service_id: string;
    blocked: boolean;
    scope: "device" | "profile" | "global";
    device_keys?: string[];
    profile_tag?: string;
  }) =>
    apiFetch<{
      service_id: string;
      scope: string;
      blocked: boolean;
      updated_devices: string[];
    }>("/api/v1/policies/services", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  setServicePolicyBatch: (payload: {
    service_ids: string[];
    blocked: boolean;
    scope: "device" | "profile" | "global";
    device_keys?: string[];
    profile_tag?: string;
  }) =>
    apiFetch<{
      service_ids: string[];
      scope: string;
      blocked: boolean;
      updated_devices: string[];
    }>("/api/v1/policies/services/batch", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  addCustomDomain: (payload: {
    domain: string;
    action: "deny" | "allow";
    include_subdomains: boolean;
    scope: "global" | "device" | "profile";
    device_keys?: string[];
    profile_tag?: string;
    comment?: string;
  }) =>
    apiFetch<{ rule: CustomDomainRule }>("/api/v1/policies/domains", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  toggleCustomDomain: (payload: {
    action: "deny" | "allow";
    kind: "exact" | "regex";
    domain: string;
    enabled: boolean;
  }) =>
    apiFetch<{ domain: string; enabled: boolean }>(
      "/api/v1/policies/domains/toggle",
      {
        method: "PATCH",
        body: JSON.stringify(payload),
      }
    ),

  deleteCustomDomain: (params: {
    action: "deny" | "allow";
    kind: "exact" | "regex";
    domain: string;
  }) => {
    const qs = new URLSearchParams({
      action: params.action,
      kind: params.kind,
      domain: params.domain,
    });
    return apiFetch<{ deleted: boolean }>(
      `/api/v1/policies/domains?${qs.toString()}`,
      { method: "DELETE" }
    );
  },

  exploreQueries: (params: {
    client_ip?: string;
    device_key?: string;
    domain?: string;
    category?: string;
    status_filter?: "all" | "allowed" | "blocked";
    limit?: number;
  }) => {
    const qs = new URLSearchParams();
    if (params.client_ip) qs.set("client_ip", params.client_ip);
    if (params.device_key) qs.set("device_key", params.device_key);
    if (params.domain) qs.set("domain", params.domain);
    if (params.category) qs.set("category", params.category);
    if (params.status_filter) qs.set("status_filter", params.status_filter);
    if (params.limit) qs.set("limit", String(params.limit));
    return apiFetch<{
      queries: QueryRecord[];
      count: number;
      stats?: { allowed: number; blocked: number; unique_domains: number };
    }>(`/api/v1/queries?${qs.toString()}`);
  },

  getPiHoleSettings: () =>
    apiFetch<PiHoleSettingsStatus>("/api/v1/settings/pihole"),

  testPiHoleConnection: (base_url: string, password: string) =>
    apiFetch<PiHoleSettingsStatus>("/api/v1/settings/pihole/test", {
      method: "POST",
      body: JSON.stringify({ base_url, password }),
    }),

  updatePiHoleSettings: (base_url: string, password: string) =>
    apiFetch<PiHoleSettingsStatus>("/api/v1/settings/pihole", {
      method: "PUT",
      body: JSON.stringify({ base_url, password }),
    }),

  setDemoMode: (enabled: boolean) =>
    apiFetch<{ demo_mode: boolean; base_url: string }>(
      "/api/v1/settings/demo-mode",
      {
        method: "POST",
        body: JSON.stringify({ enabled }),
      }
    ),

  changeAdminPassword: (current_password: string, new_password: string) =>
    apiFetch<{ updated: boolean }>("/api/v1/settings/admin-password", {
      method: "POST",
      body: JSON.stringify({ current_password, new_password }),
    }),
};
